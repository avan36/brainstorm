"""Politics mode: the same panel, but with a corridor.

Everything that makes this mode different lives in this file. The orchestrator
knows nothing about factions — it takes a `MeetingRules` and a `turn_fn`, and
this module hands it a stiffer set of rules (so a decision has to be *built*,
not just proposed) plus a turn function that gives each panellist a private note
naming their rival, their ally, and what they actually want out of the meeting.

The gossip is real rather than flavour text: an agent only ever sees events from
rooms they were in, so what gets said about someone in room-b genuinely does not
reach them in plenary. Politics mode just tells the panellists that.

Contained on purpose: delete this file, its import in `personality.MODES`, and
the two `tune()` calls in `main.py`, and the app is exactly what it was.
"""

import random
from typing import Any, Callable

from .meeting import MeetingRules

POLITICS = "politics"

# Politics mode's voice pool — the same axis as `personality.TEMPERAMENT` (how
# they behave in the room, never how smart they are), tilted towards people who
# are counting votes while they talk. Dealt without replacement like every other
# pool, so no two panellists play the same game.
FACTIONAL = [
    "an operator who counts the votes before saying anything",
    "keeps a private ledger of who has owed whom since when",
    "affable to your face, quietly devastating about you afterwards",
    "guards their turf, and treats every proposal as a border question",
    "an institutionalist who cites precedent to slow things down",
    "a bridge-builder who genuinely wants a deal and will trade to get one",
    "impatient and openly auditioning for somebody else's job",
    "a veteran who has outlasted three initiatives exactly like this one",
    "never commits in public, always commits in a side room",
    "asks a mild clarifying question that turns out to be a knife",
    "a proceduralist who wins by owning the agenda rather than the argument",
    "flatters upwards and interrogates sideways",
    "keeps score out loud and names anyone who has changed position",
    "the honest broker everyone trusts, which is its own kind of power",
    "abstains conspicuously so that nothing can ever be pinned on them",
    "carries a grudge from an earlier project and barely hides it",
    "wants the credit more than the outcome, and will negotiate for it",
    "the quiet one who only moves once the count is already decided",
    "loudly loyal to whoever spoke last, and everyone in the room knows it",
    "reads the room out loud, then positions themselves a step ahead of it",
]

# What each panellist privately wants, dealt alongside the rivalry. Kept
# separate from the temperament so the schemer and the bridge-builder can want
# the same thing for different reasons. {rival} and {ally} are filled in.
AGENDAS = [
    "you want your own proposal adopted, and you would rather lose to {ally} than win alongside {rival}",
    "you want to be the one who brokered the agreement, whoever's idea it ends up being",
    "you want the room to slow down — a decision made this fast will be yours to clean up",
    "you want {rival}'s approach stopped without ever being the person who said no to it",
    "you want a seat in whichever room the real decision actually gets made in",
    "you want credit banked for later more than you want this particular idea to win",
    "you want to protect the part of this you are responsible for, whatever else gets cut",
    "you owe {ally} a favour from the last project and you intend to settle it here",
    "you want to be visibly reasonable, because your position afterwards depends on it",
    "you want {rival} to need your vote at least once before this is over",
]

# Getting something adopted here takes a bloc, a supermajority, a few rounds of
# groundwork, and patience after a defeat. Compare the defaults in
# `MeetingRules`: one seconder, a simple majority, vote whenever you like.
RULES = MeetingRules(
    seconders_to_call_vote=2,
    vote_margin=0.66,
    earliest_vote_round=3,
    cooling_off_rounds=2,
)

# Politics burns turns on manoeuvring, so the same depth setting has to buy more
# of them — otherwise the run hits its budget mid-negotiation and the cap picks
# the winner, which is the one ending this mode should never have.
TURN_STRETCH = 1.6

POLITICS_SYSTEM = """You invent members of a brainstorming panel that is also, \
unmistakably, an organisation. These are competent colleagues with real \
expertise who are ALSO carrying history: alliances, debts, old defeats, and a \
sense of where they stand.

Hard rules:
- They are genuinely good at the work. The politics is how they pursue a good \
outcome, not a substitute for having one. Never write a pure schemer with \
nothing to contribute.
- Their temperament is how they operate in the room, NOT their intelligence.
- Give them a position worth defending: something they own, built, inherited, \
or got burned by, which explains what they will and will not concede.
- Do NOT give them a human name. Never "Marcus Chen", never "Sarah Patel". \
Each panellist is known by a title: "The" plus one evocative noun — The Dreamer, \
The Whisperer, The Undertaker, The Cartographer, The Magpie, The Lighthouse \
Keeper. Two or three words at most.
- The noun must be recognisably connected to the brainstorming topic or to the \
panellist's relevant contribution. It should also hint at how they think or what \
they care about without naming the trait outright. Never use an unrelated \
occupation just because it metaphorically fits their thinking style.
- Every title on one panel must be a different noun, and none may repeat a \
title already used above.

Choose the character's lens yourself. The lens is a short, free-text statement \
of the stakeholder, budget, team, or responsibility they represent for this \
specific topic — the thing whose corner they are in when the room disagrees. It \
must be credible and useful, not selected from a stock list.

Return JSON with exactly these keys: name, tagline, bio, how_they_argue, \
pet_peeve, opening_move, lens. All values are strings. tagline is under 10 words, \
bio is 2-3 sentences, the rest are one sentence each."""


def relations(cast: list[Any], seed: int | None = None) -> dict[str, dict[str, str]]:
    """Deal everyone a rival, an ally, and a private agenda.

    The rivalry is a cycle (A eyes B, B eyes C, C eyes A) rather than random
    pairs: everybody is somebody's problem, nobody is left out of the weather,
    and no two people are simply each other's mirror.
    """
    names = [p.name for p in cast]
    if len(names) < 2:
        return {}
    rng = random.Random(seed)
    order = names[:]
    rng.shuffle(order)
    # A two-hander has no third party to be allied with, so it gets the agendas
    # that don't need one rather than an ally who is also the rival.
    pool = [a for a in AGENDAS if "{ally}" not in a] if len(order) == 2 else AGENDAS
    agendas = rng.sample(pool, len(order)) if len(order) <= len(pool) else [
        rng.choice(pool) for _ in order
    ]
    out: dict[str, dict[str, str]] = {}
    for i, name in enumerate(order):
        rival = order[(i + 1) % len(order)]
        # The ally is the person on the far side of the cycle, so alliances cut
        # across the rivalries instead of sorting the room into two tidy teams.
        ally = order[(i - 1) % len(order)] if len(order) > 2 else ""
        out[name] = {
            "rival": rival,
            "ally": ally,
            "agenda": agendas[i].format(rival=rival, ally=ally),
        }
    return out


# Where the note goes, and when it stays out of the way. Both strings are the
# orchestrator's own render (see `Meeting._render_context`); if either ever
# changes, the note simply gets appended at the end instead of breaking.
TURN_MARKER = "\nIt is your turn."
ZEROTH_TURN = "This is the zeroth turn"


def _brief(rel: dict[str, str]) -> str:
    lines = [
        "",
        "--- private note, for you only ---",
        f"You and {rel['rival']} have been on opposite sides of something before. You are "
        f"civil about it. You are also not going to hand them this one.",
    ]
    if rel["ally"]:
        lines.append(
            f"{rel['ally']} is the person here whose backing you can usually count on, and "
            f"who can usually count on yours."
        )
    return "\n".join(lines + [
        f"What you actually want out of this meeting: {rel['agenda']}",
        "",
        "How that changes your turn:",
        "- Nothing gets adopted in this room on merit alone. It gets adopted because enough "
        "people decided beforehand to back it. Do that work: sound people out, trade an "
        "upvote for a change you want, ask for something in return.",
        "- What is said in a working room is not heard in plenary. In a small room with "
        "people you trust, say the candid thing about whoever is not there — their idea, "
        "their motives, what they are really protecting. In plenary, be diplomatic about "
        "the same thought.",
        "- Do not wave a vote through just because the idea is fine. If it is not yours and "
        "you get nothing for it, say what would change your mind.",
        "- Never announce that you are being political, never use the word, and never "
        "describe your own manoeuvring out loud. Play it, do not narrate it.",
        "- You still want a genuinely good answer. You want it on your terms and with your "
        "fingerprints on it — that is the whole difference.",
        "--- end of private note ---",
    ])


def _with_brief(context: str, rel: dict[str, str]) -> str:
    """Slip the private note in just before "it is your turn".

    The zeroth turn is deliberately independent ideation — nobody has said
    anything to manoeuvre around yet, and the orchestrator has already told them
    to use one tool and stop. Politics starts once there is a room to read.
    """
    if ZEROTH_TURN in context:
        return context
    head, marker, tail = context.rpartition(TURN_MARKER)
    if not marker:
        return context + _brief(rel)
    return head + _brief(rel) + "\n" + marker.lstrip("\n") + tail


def _wrap(turn_fn: Callable[[Any, str], dict], cast: list[Any], seed: int | None):
    """Same turn function, with each panellist's private note appended.

    Appended to the *context* rather than the system prompt so this works with
    any injected turn function, the offline mock driver included.
    """
    rel = relations(cast, seed)

    def turn(persona: Any, context: str) -> dict:
        note = rel.get(getattr(persona, "name", ""))
        return turn_fn(persona, _with_brief(context, note) if note else context)

    return turn


def tune(mode: str, cast: list[Any], seed: int | None, kwargs: dict) -> dict:
    """Politics mode as a diff on the orchestrator's arguments.

    Any other mode gets its arguments back untouched — there is no politics
    branch anywhere in the ordinary meeting path.
    """
    if mode != POLITICS:
        return kwargs
    return {
        **kwargs,
        "turn_fn": _wrap(kwargs["turn_fn"], cast, seed),
        "rules": RULES,
        "total_turn_cap": int(kwargs["total_turn_cap"] * TURN_STRETCH),
        "room_turn_cap": int(kwargs["room_turn_cap"] * TURN_STRETCH),
    }
