"""HTTP gateway for Brainstorm Stage.

The browser never sees the Claude key: every call goes through here and out via
`mitral.llm`. Generating a panel is a sequence of a dozen-odd model calls, so the
session endpoint is slow by design — the UI shows a loading state rather than
pretending with canned dialogue. The exception is DEV_MODE (off by default), which
serves the prewritten panel in `mitral.fixture` so the UI can be built instantly.
"""
import json
import os
import queue
import random
import threading
import uuid
from typing import Literal

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from mitral import brief as briefs
from mitral.fixture import canned_deliberation, canned_extra, canned_reply, canned_session
from mitral.llm import FAST_MODEL, MODEL, PROVIDER, configured
from mitral.meeting import Meeting, llm_turn, llm_vote
from mitral.mock import MockDriver, mock_cast
from mitral.personality import (
    MODES,
    Persona,
    Pitch,
    add_panellist,
    deliberate,
    first_takes,
    generate_cast,
    generate_cast_iter,
    one_take,
    reply,
)
from mitral.politics import tune as politics_tune

# Stage furniture. The model names the panellists; these just keep each one
# visually distinct on the stage.
GLYPHS = ["✦", "◆", "■", "♥", "※", "✺", "●", "▲"]
COLORS = ["#7c5ce8", "#e09a2f", "#4c9be0", "#e86a8a", "#2fb8a6", "#c05ce8", "#64748b", "#d8632f"]


class SessionRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=500)
    panellists: int = Field(default=5, ge=2, le=8)
    mode: str = Field(default="grounded")
    seed: int | None = None


class AddRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=500)
    mode: str = Field(default="grounded")
    cast: list[dict]
    pitches: list[dict] = Field(default_factory=list)


class ReplyRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=500)
    message: str = Field(min_length=1, max_length=2_000)
    persona: dict
    brief: dict | None = None


class StopRequest(BaseModel):
    id: str = Field(min_length=1, max_length=64)


class MeetingRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=500)
    panellists: int = Field(default=4, ge=2, le=8)
    # Cast flavour, and — for politics — how the room itself behaves.
    mode: str = Field(default="grounded")  # grounded | wild | politics
    seed: int | None = None
    # auto and llm both mean Claude. mock is the offline demo and you only get
    # it by asking for it — a missing key is an error, never a silent downgrade.
    engine: Literal["auto", "mock", "llm"] = "auto"
    plenary_only: bool = False
    # fast = small model, short turn budget. deep = large model, longer budget.
    depth: Literal["fast", "deep"] = "deep"
    cast: list[dict] | None = None
    # A document the panel reviews, as returned by /api/brief. It round-trips
    # through the browser the same way `cast` does rather than living in a
    # server-side cache that would need a lifetime nobody asked for.
    brief: dict | None = None


# Model + turn-budget knobs per depth. Votes always use FAST_MODEL regardless
# (see mitral.meeting.llm_vote) — a yes/no doesn't get slower or better on the
# big model, so depth only changes how agents *talk*, not how they vote.
DEPTH_SETTINGS: dict[str, dict[str, object]] = {
    "fast": {"turn_model": FAST_MODEL, "total_turn_cap": 30, "room_turn_cap": 10},
    "deep": {"turn_model": MODEL, "total_turn_cap": 90, "room_turn_cap": 20},
}


# Vite prints the localhost URL but the browser will happily be pointed at
# 127.0.0.1 instead, and to CORS those are two different origins — allow both so
# whichever one you paste in works. FRONTEND_ORIGIN overrides, comma-separated.
DEFAULT_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5174",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
]

# Dev mode serves the prewritten panel in mitral.fixture instead of calling
# Claude: instant, free, and the same response shape. Off by default — set
# DEV_MODE=1 to work on the UI without spending a minute (and money) per run.
DEV_MODE = os.getenv("DEV_MODE", "0").lower() not in ("0", "false", "no", "")

# Live streams, so the browser can actually call a halt: stream id -> flag that
# the casting loop and the meeting thread both poll. Without it, hanging up only
# stops the *playback* — the panel keeps talking to Claude on our bill until it
# hits its turn cap.
_stops: dict[str, threading.Event] = {}

app = FastAPI(title="Brainstorm Stage API", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.getenv("FRONTEND_ORIGIN", "").split(",") if o.strip()]
    or DEFAULT_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/api/health")
def health() -> dict[str, object]:
    return {
        "status": "ok",
        "llm_configured": configured(),
        "provider": PROVIDER,
        "dev_mode": DEV_MODE,
        "model": _model(),
    }


@app.post("/api/brief")
async def upload_brief(file: UploadFile = File(...)) -> dict[str, object]:
    """Read an uploaded PDF into the brief the panel will argue over.

    Nothing is stored: the extracted text goes straight back to the browser,
    which sends it with each meeting request. Every rejection is a 422 with a
    sentence the user can act on — a PDF that won't parse is an ordinary thing
    someone does, not a server fault.
    """
    name = os.path.basename(file.filename or "brief.pdf")
    if not name.lower().endswith(".pdf"):
        raise HTTPException(status_code=422, detail="that needs to be a PDF")
    # Read with one byte of headroom so an oversized file is caught here rather
    # than after we have pulled the whole thing into memory.
    data = await file.read(briefs.MAX_BYTES + 1)
    try:
        doc = briefs.read_pdf(data, name)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # pypdf raises plenty that isn't ValueError
        raise HTTPException(status_code=422, detail=f"couldn't read that PDF ({str(exc)[:160]})") from exc
    return doc.model_dump()


@app.post("/api/meeting")
def meeting(body: MeetingRequest) -> dict[str, object]:
    """Run one orchestrated meeting to completion and return its event log.

    The frontend plays the log back at its own pace, so this stays a plain
    request/response — no streaming needed until turns get LLM-slow.
    """
    if body.mode not in MODES:
        raise HTTPException(status_code=422, detail=f"mode must be one of {sorted(MODES)}")
    settings = DEPTH_SETTINGS[body.depth]
    # DEV_MODE outranks the engine flag: the whole point is not to spend a minute
    # of sequential Claude calls (or any credits) every time you reload the UI.
    live = _live(body)
    doc = _brief(body.brief)
    seed = body.seed if body.seed is not None else random.randrange(1 << 30)
    try:
        if live:
            cast = generate_cast(
                body.topic, body.panellists, seed, body.mode,
                briefs.excerpt(doc) if doc else None,
            )
            turn_model = settings["turn_model"]
            turn_fn = lambda persona, context: llm_turn(persona, context, model=turn_model)
            vote_fn = llm_vote
        else:
            cast = mock_cast(body.topic, body.panellists, seed, body.mode)
            driver = MockDriver(body.topic, cast, seed)
            turn_fn, vote_fn = driver.turn, driver.vote
        result = Meeting(body.topic, cast, **_run_args(body, cast, seed, settings, turn_fn, vote_fn, doc)).run()
    except HTTPException:
        raise
    except Exception as exc:
        raise _upstream(exc) from exc
    return {
        "topic": body.topic,
        "engine": "llm" if live else "mock",
        "model": settings["turn_model"] if live else "mock",
        "depth": body.depth,
        "seed": seed,
        "agents": _agents(cast),
        "events": [e.model_dump() for e in result.events],
        "proposals": [p.model_dump() for p in result.proposals],
        "answer": result.answer.model_dump() if result.answer else None,
        "rounds": result.rounds,
        "turns": result.turns,
    }


@app.post("/api/meeting/stream")
def meeting_stream(body: MeetingRequest) -> StreamingResponse:
    """Stream casting and meeting events as newline-delimited JSON."""
    if body.mode not in MODES:
        raise HTTPException(status_code=422, detail=f"mode must be one of {sorted(MODES)}")
    settings = DEPTH_SETTINGS[body.depth]
    live = _live(body)
    doc = _brief(body.brief)
    seed = body.seed if body.seed is not None else random.randrange(1 << 30)
    stream_id = uuid.uuid4().hex
    stop = threading.Event()
    _stops[stream_id] = stop

    def encode(kind: str, **data) -> str:
        return json.dumps({"type": kind, **data}) + "\n"

    def stream():
        cast: list[Persona] = []
        try:
            yield encode("meta", id=stream_id, topic=body.topic, engine="llm" if live else "mock",
                         provider=PROVIDER if live else "mock", model=settings["turn_model"] if live else "mock",
                         depth=body.depth, seed=seed,
                         brief={"filename": doc.filename, "pages": doc.pages} if doc else None)
            if body.cast:
                try:
                    source = iter(Persona(**person) for person in body.cast)
                except Exception as exc:
                    raise HTTPException(status_code=422, detail="that isn't a valid panel") from exc
            else:
                source = generate_cast_iter(
                    body.topic, body.panellists, seed, body.mode,
                    briefs.excerpt(doc) if doc else None,
                ) if live else iter(mock_cast(body.topic, body.panellists, seed, body.mode))
            for person in source:
                if stop.is_set():
                    return  # stopped mid-casting; each persona is its own model call
                cast.append(person)
                yield encode("agent", agent=_agent(person, len(cast) - 1))
            if stop.is_set():
                return

            if live:
                turn_model = settings["turn_model"]
                turn_fn = lambda persona, context: llm_turn(persona, context, model=turn_model)
                vote_fn = llm_vote
            else:
                driver = MockDriver(body.topic, cast, seed)
                turn_fn, vote_fn = driver.turn, driver.vote

            updates: queue.Queue = queue.Queue()
            run_args = _run_args(body, cast, seed, settings, turn_fn, vote_fn, doc)

            def run_meeting() -> None:
                try:
                    result = Meeting(
                        body.topic,
                        cast,
                        **run_args,
                        on_event=lambda event: updates.put(("event", event.model_dump())),
                        should_stop=stop.is_set,
                    ).run()
                    updates.put(("result", result))
                except Exception as exc:
                    updates.put(("error", exc))

            threading.Thread(target=run_meeting, daemon=True).start()
            while True:
                kind, value = updates.get()
                if kind == "event":
                    yield encode("event", event=value)
                elif kind == "result":
                    yield encode(
                        "result",
                        agents=_agents(cast),
                        proposals=[p.model_dump() for p in value.proposals],
                        answer=value.answer.model_dump() if value.answer else None,
                        rounds=value.rounds,
                        turns=value.turns,
                    )
                    break
                else:
                    raise value
        except Exception as exc:
            yield encode("error", message=_upstream(exc).detail)
        finally:
            # Covers the client simply hanging up as well as the explicit button:
            # closing the generator lands here and the meeting thread sees the flag.
            stop.set()
            _stops.pop(stream_id, None)

    return StreamingResponse(
        stream(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/meeting/stop")
def meeting_stop(body: StopRequest) -> dict[str, bool]:
    """Halt a running meeting so it stops spending. Idempotent, and unknown ids
    are fine — the run may have finished on its own a moment earlier."""
    stop = _stops.get(body.id)
    if stop:
        stop.set()
    return {"stopped": stop is not None}


@app.post("/api/session")
def session(body: SessionRequest) -> dict[str, object]:
    """Generate a whole panel: who's in the room, what they pitch, what wins."""
    if body.mode not in MODES:
        raise HTTPException(status_code=422, detail=f"mode must be one of {sorted(MODES)}")
    seed = body.seed if body.seed is not None else random.randrange(1 << 30)
    if DEV_MODE:
        cast, pitches = canned_session(body.panellists, body.mode, seed)
        verdict = canned_deliberation(cast)
    else:
        _require_key()
        try:
            cast = generate_cast(body.topic, body.panellists, seed, body.mode)
            pitches = first_takes(cast, body.topic, seed)
            verdict = deliberate(cast, body.topic, pitches, seed)
        except Exception as exc:
            raise _upstream(exc) from exc

    agents = _agents(cast)
    return {
        "topic": body.topic,
        "model": _model(),
        "seed": seed,
        "agents": agents,
        "pitches": [
            {"agent": agents[i]["id"], **q.model_dump()} for i, q in enumerate(pitches)
        ],
        "deliberation": {
            "plan": {"agent": _match(agents, verdict.plan_speaker), "text": verdict.plan_text},
            "test": {"agent": _match(agents, verdict.test_speaker), "text": verdict.test_text},
            "winner": {"agent": _match(agents, verdict.winner_speaker), "why": verdict.why},
        },
    }


@app.post("/api/panellist")
def panellist(body: AddRequest) -> dict[str, object]:
    """One more voice for a panel that's already on stage."""
    if body.mode not in MODES:
        raise HTTPException(status_code=422, detail=f"mode must be one of {sorted(MODES)}")
    try:
        cast = [Persona(**p) for p in body.cast]
        said = [(cast[i], Pitch(**q)) for i, q in enumerate(body.pitches) if i < len(cast)]
    except Exception as exc:
        raise HTTPException(status_code=422, detail="that isn't a valid panel") from exc
    if DEV_MODE:
        try:
            person, pitch = canned_extra(cast, body.mode)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
    else:
        _require_key()
        try:
            person = add_panellist(body.topic, cast, mode=body.mode)
            pitch = one_take(person, body.topic, said)
        except ValueError as exc:  # trait pools exhausted — a real answer, not a crash
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except Exception as exc:
            raise _upstream(exc) from exc

    agent = _agent(person, len(cast))
    return {"agent": agent, "pitch": {"agent": agent["id"], **pitch.model_dump()}}


@app.post("/api/reply")
def respond(body: ReplyRequest) -> dict[str, str]:
    """One panellist's answer to something the human said in the room."""
    try:
        persona = Persona(**body.persona)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="persona is not a valid panellist") from exc
    if DEV_MODE:
        return {"text": canned_reply(persona, body.message)}
    _require_key()
    doc = _brief(body.brief)
    try:
        return {"text": reply(persona, body.topic, body.message,
                              brief=briefs.render(doc) if doc else None)}
    except Exception as exc:
        raise _upstream(exc) from exc


def _run_args(
    body: MeetingRequest, cast: list[Persona], seed: int, settings: dict, turn_fn, vote_fn,
    doc: briefs.Brief | None = None,
) -> dict:
    """Everything the orchestrator needs for one run, after the mode has had its say.

    `politics_tune` is the only place a mode changes how the meeting itself
    behaves; every other mode gets these arguments back untouched.
    """
    return politics_tune(body.mode, cast, seed, {
        "turn_fn": turn_fn,
        "vote_fn": vote_fn,
        "seed": seed,
        # Rendered here rather than in the orchestrator: `Meeting` takes a plain
        # string and never learns that PDFs exist.
        "brief": briefs.render(doc) if doc else None,
        "working_rooms": not body.plenary_only,
        "total_turn_cap": settings["total_turn_cap"],
        "room_turn_cap": settings["room_turn_cap"],
    })


def _brief(payload: dict | None) -> briefs.Brief | None:
    """The document the browser sent back, validated. A bad shape is the user's
    problem to see, the same as a bad cast."""
    try:
        return briefs.parse(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _agents(cast: list[Persona]) -> list[dict]:
    return [_agent(p, i) for i, p in enumerate(cast)]


def _agent(p: Persona, i: int) -> dict[str, object]:
    """Persona plus the stage furniture that keeps them visually distinct."""
    return {
        "id": f"{_slug(p.name)}-{i}",
        "name": p.name,
        "role": p.tagline,
        "bio": p.bio,
        "cognition": p.traits.cognition,
        "glyph": GLYPHS[i % len(GLYPHS)],
        "color": COLORS[i % len(COLORS)],
        "index": i,
        "persona": p.model_dump(),
    }


def _model() -> str:
    """What the UI shows in the topic chip — and how you spot dev mode is on."""
    return "dev fixture · no API calls" if DEV_MODE else MODEL


def _live(body: MeetingRequest) -> bool:
    """Is this run going to Claude?

    Only an explicit `engine: "mock"` (or DEV_MODE) buys the offline demo. A
    missing key used to quietly deal the canned panel instead, which looks like
    a working session until you notice every run says the same things.
    """
    if DEV_MODE or body.engine == "mock":
        return False
    _require_key()
    return True


def _require_key() -> None:
    if not configured():
        raise HTTPException(
            status_code=503,
            detail="ANTHROPIC_API_KEY is not set in .env",
        )


def _upstream(exc: Exception) -> HTTPException:
    status = getattr(exc, "status_code", None)
    if status == 429:
        return HTTPException(status_code=429, detail="Claude rate limit hit — give it a moment and retry")
    if status == 529:
        return HTTPException(status_code=503, detail="Claude is overloaded — give it a moment and retry")
    if status == 401:
        return HTTPException(status_code=502, detail="Claude rejected the API key")
    return HTTPException(status_code=502, detail=f"Claude call failed: {str(exc)[:300]}")


def _slug(name: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-") or "agent"


def _match(agents: list[dict], name: str) -> str:
    """Map a name the model returned back onto an agent id.

    The model is asked for a name off the panel list but occasionally returns it
    with a title attached, or picks nobody at all. Fall back rather than 500.
    """
    wanted = name.strip().lower()
    for agent in agents:
        if agent["name"].lower() == wanted:
            return agent["id"]
    for agent in agents:
        if agent["name"].lower() in wanted or wanted in agent["name"].lower():
            return agent["id"]
    return agents[0]["id"]
