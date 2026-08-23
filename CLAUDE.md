# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

mitral.ai / "Brainstorm Stage": you give it a topic, and a cast of LLM-written
personalities pitch ideas, stress-test the strongest one, and pick a winner.
A React (Vite) frontend talks to a FastAPI gateway, which is the only thing that
ever sees the Claude API key.

## Commands

Backend:

```bash
source .venv/bin/activate && uvicorn main:app --reload --port 8000
```

Frontend (second terminal): `npm run dev` (Vite, port 5173) · `npm run build` · `npm run preview`

**Dev mode is off by default.** With `DEV_MODE=1` in `.env` (restart uvicorn), every
endpoint serves the prewritten panel in `mitral/fixture.py` instead of calling Claude —
instant, free, same response shape, and the topic chip in the UI reads
`dev fixture · no API calls` so you can see it. Always the same eight panellists talking
about a night cafe regardless of the topic you type.

Check the key is wired: `curl http://localhost:8000/api/health` — `llm_configured: false`
means `ANTHROPIC_API_KEY` isn't in the root `.env`. Without it the meeting endpoints
return 503; they never quietly fall back to the offline mock.

Drive the engine without the web app (fastest way to iterate on prompts):

```bash
python -m mitral.personality "a coffee shop that's only open at night" -n 5 --pitch
```

`--traits-only` prints the sampled traits with **no API calls** — use it whenever the
change is to the sampler rather than the prompts. `--seed N` makes a cast reproducible,
`--mode wild|grounded`, `--json` for raw output.

Tests are stdlib `unittest`, no linter configured:

```bash
python -m unittest tests.test_meeting tests.test_personality tests.test_politics tests.test_brief
```

They run with **no API calls** — every one injects its own `turn_fn`/`vote_fn`. There is
no `vite.config.js` — Vite runs on defaults with `@vitejs/plugin-react` auto-detected.

## Architecture

Three layers, each one file deep:

- `mitral/llm.py` — the *only* place that touches the Anthropic SDK. `complete_json()`
  asks for JSON in the system prompt (Claude has no JSON mode to switch on), leaves 429
  backoff to the SDK's own retries, and unwraps the single-key envelopes / stray arrays
  the model sometimes returns. Swapping providers is meant to be a one-file change. Two
  models — `MODEL` for deliberation, `FAST_MODEL` for persona writing — both Haiku by
  default, so the split only matters if you point one at something bigger.
- `mitral/personality.py` — all the generation logic and prompts, plus a CLI. No HTTP.
- `mitral/brief.py` — the *only* place that touches PDF bytes. Everything downstream
  sees a `Brief` (text plus provenance) or a pre-rendered string, so the orchestrator
  never learns what a page is. See "The uploaded brief" below.
- `main.py` — FastAPI. Validation, CORS, error mapping, and the "stage furniture"
  (glyph/colour/id per agent) that the model doesn't produce.
- `src/` — React. `api.js` is the only module that fetches; `App.jsx` holds all state
  and replays the returned session as timed beats.

### The anti-convergence design (read before touching personality.py)

The whole point is panellists who don't collapse into the same three ideas. Three
mechanisms enforce that, and they're easy to break accidentally:

1. **Traits are dealt without replacement** on orthogonal axes — `COGNITION` (how they
   generate ideas), a lens, and a voice. No two agents can share one. Pool size caps
   panel size; exhausting a pool raises `ValueError`, surfaced as HTTP 409.
2. **Voice/temperament is independent of cognition on purpose.** The funny one is funny
   in delivery and still reasons rigorously. Prompts say this explicitly; don't let a
   "voice" become a proxy for intelligence.
3. **Generation is sequential, not parallel.** Each persona sees the bios already
   written and is told not to reuse a career; each pitch sees prior *mechanisms* and
   must move a different lever. `_collides()` catches the model plagiarising an earlier
   bio verbatim and re-rolls (up to 3 attempts, dropping the seed).

Three modes share the same machinery, differing only in which voice pool they deal
from and which system prompt they use: `grounded` (TEMPERAMENT — ordinary colleagues,
the default, for real work), `wild` (VOICE — eccentric outsiders), and `politics`
(FACTIONAL — colleagues with history). `MODES` maps mode → voice pool.

### Politics mode lives in one file

`mitral/politics.py` is the whole of it: the voice pool, the persona prompt, the
rivalry/ally/agenda dealt to each panellist, and a stiffer `MeetingRules` (a
two-thirds margin, no adoption before round 3, a cooling-off after a defeat) so
decisions have to be built rather than called for. It is deliberately not
unanimity: panellists already told to make you pay for a yes will not hand one
over on merit, so a single refusal sinking every motion means no motion is worth
calling and the turn cap picks the winner instead of the room.
`_wrap_vote` puts the same history on the ballot: the motion text names the
author, so a voter can tell whose win they are signing and votes accordingly.
The note tells them to make the author pay for a yes, and `amend` is what makes
that payable — an author rewrites their own proposal to meet the price. Without
it a holdout's terms have nowhere to land and the room talks past a motion
nobody ever calls.
It reaches the rest of the code through exactly three seams — `MODES` in `personality.py`, `_system()` next to it, and
`politics_tune()` in `main._run_args`, which is the only place a mode changes how a
meeting behaves. Everything else takes the same path it always did; `MeetingRules()`
defaults are today's ordinary meeting exactly. The gossip is not flavour text: agents
only see events from rooms they were in, so a working room really is a back room.

The private note is appended to the *context*, not to a system prompt, so the offline
driver in `mitral/mock.py` reads it too: demo runs argue, refuse, and trade upvotes the
same way, and with `politics.py` deleted the pattern simply never matches.

Exactly one panellist per run gets high `dominance`, otherwise the forceful archetype
monologues.

### The uploaded brief

`POST /api/brief` takes a PDF, `mitral/brief.py` extracts the text, and the panel spends
the meeting arguing over it. Nothing is stored server-side: the extracted text goes back
to the browser and rides along with each later request, the same way `cast` already
does — a cache would need a lifetime and an id nobody asked for. `MAX_CHARS` is therefore
enforced both when reading and on the `Brief` model, so a hand-rolled POST can't push an
unbounded prompt through.

It reaches the panel by three routes, and the sizes differ on purpose:

- **Casting** gets `excerpt()` (1.5k chars) — eight sequential calls that only need to
  know what the document is about. Without it you get a panel assembled for the one-line
  topic and nobody in the room is credible on what they're reviewing.
- **Every turn** gets `render()` in full, in the agent's context. Not just the first
  turn: context is rebuilt from scratch each time and the log window is only the last 30
  events, so a document mentioned once scrolls out of the room's memory. This is what
  the feature costs — the brief is multiplied by the turn cap on the invoice, which is
  what `MAX_CHARS` is really sizing.
- **`/api/reply`** gets `render()` too. Half of what a human interrupts to ask is what
  the document actually says.

Votes deliberately don't get it. A yes/no motion fires once per occupant per motion on
`FAST_MODEL`, and the proposal text is the thing being decided.

The instruction to argue with the document lives inside `render()`, not in
`TURN_SYSTEM`, so a run without a brief carries no trace of the feature in its prompts —
`Meeting` takes a plain string it never interprets, and `_brief_block()` returns nothing.

A scanned PDF is refused rather than silently producing an empty brief; every rejection
is a `ValueError` carrying a sentence the user can act on, which `main.py` maps to 422.

### Session flow

`POST /api/session` is ~a dozen *sequential* Claude calls and takes roughly a minute:
`generate_cast` → `first_takes` (one pitch per panellist, each aware of prior pitches)
→ `deliberate` (one call producing the plan beat, the stress-test beat, and the
winner). That slowness is by design — there is no canned dialogue anywhere. The UI
shows a casting screen; fewer panellists is faster.

The frontend receives the *entire* session up front and animates it locally, so
Pause/Resume and the idea board are pure client state. Only `/api/panellist` (add a
voice mid-session, sending the existing cast so the newcomer stays orthogonal) and
`/api/reply` (one panellist answers the human) hit the network afterwards. `App.jsx`
keeps the authoritative session in a `useRef` and mutates it when a panellist is added
so quorum and @mentions stay in step.

Pause only freezes playback; the panel keeps talking to Claude server-side. **Stop**
is the real halt: `/api/meeting/stop` sets the `threading.Event` registered for that
stream id (handed to the client in the `meta` frame), which `Meeting.run` polls
between turns via `should_stop` and the casting loop checks per persona. The stream
generator's `finally` sets the same flag, so a client that merely hangs up also stops
the spend. Stopping leaves the transcript on screen but hides Pause, Skip, and the
interjection box — every one of those can start another model call.

The model returns speaker *names*, not ids; `_match()` in `main.py` maps them back and
falls back to the first agent rather than 500ing.

## Conventions

- Comments explain *why*, especially where the code is defending against a specific
  model failure (`_as_object`, `_collides`, `_match`, the CORS origin list). Keep that
  tone; don't strip them as noise.
- Prompts live as module-level `SYSTEM` constants next to the function that sends them.
  Their "Hard rules" sections are load-bearing — edit deliberately.
- Persona/Pitch/Deliberation are Pydantic models; the API passes `persona.model_dump()`
  round-trips through the browser, so changing those shapes breaks in-flight sessions.
- `docs/conversation-flow.md` describes a room-based multi-agent orchestrator that is
  **designed but not implemented**. Don't read it as a description of current code.
  `docs/traits.md`, `sample-panels.md`, `example-run.md` document the current system.
- `prototype/brainstorm-stage.html` is the original single-file mockup, superseded by
  `src/`.

## Repo

`main` is protected. Branch, PR, one review before merging. Never commit `.env`.
