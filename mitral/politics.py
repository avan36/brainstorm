"""Politics mode: the same panel, but with a corridor.

Everything that makes this mode different lives in this file. The orchestrator
knows nothing about factions — it takes a `MeetingRules`, a `turn_fn` and a
`vote_fn`, and this module hands it a stiffer set of rules (so a decision has to
be *built*, not just proposed) plus wrapped turn and vote functions that give
each panellist a private note naming their rival, their ally, and what they
actually want out of the meeting. Both are wrapped: an agent who spent five
rounds refusing to back a rival and then votes for it on merit is the whole mode
undone at the last step. The vote wrapper goes further and overrules the answer
it was given — a third of the motions here are sunk by somebody who was down as
a yes, because a room where every count delivers is a room that was never
political.

The gossip is real rather than flavour text: an agent only ever sees events from
rooms they were in, so what gets said about someone in room-b genuinely does not
reach them in plenary. Politics mode just tells the panellists that.

Contained on purpose: delete this file, its import in `personality.MODES`, and
the two `tune()` calls in `main.py`, and the app is exactly what it was.
"""

import random
import re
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
    "you want the version that gets adopted to be one you rewrote, even if the name on it is not yours",
    "you were overruled on exactly this last time and you are not going to be overruled twice",
    "you want it on record that you warned them, so you are in no hurry to be persuaded",
    "you want {rival} to have to ask you for something in front of everyone",
    "you think the room is about to make an expensive mistake and you intend to make it expensive to make",
]

# Getting something adopted here takes a bloc, the whole room, a few rounds of
# groundwork, and patience after a defeat. Compare the defaults in
# `MeetingRules`: one seconder, a simple majority, vote whenever you like.
# Unanimity is the point of this mode: nobody can be steamrollered, so the one
# person who hates the idea has to be bought off or answered before it carries.
RULES = MeetingRules(
    seconders_to_call_vote=2,
    vote_margin=1.0,
    earliest_vote_round=3,
    cooling_off_rounds=2,
)

# Politics burns turns on manoeuvring, so the same depth setting has to buy more
# of them — otherwise the run hits its budget mid-negotiation and the cap picks
# the winner, which is the one ending this mode should never have. Panellists who
# make you pay for an upvote need longer to assemble a bloc than ones who hand
# them out, so this buys more headroom than the rules alone would suggest. Under
# unanimity a bloc is not enough — the last holdout has to be bought too, and in
# offline runs that is worth roughly another half-again of budget: below ~2.5 the
# cap, not the room, picks the winner in most sessions.
TURN_STRETCH = 2.6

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
        f"You and {rel['rival']} have been on opposite sides of something before, and it was "
        f"not settled. You are civil. You do not upvote them, you do not let one of their "
        f"lines go unanswered, and when you engage with their idea you engage with its "
        f"weakest part.",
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
        # The base turn prompt is written for a cooperative panel and pulls hard
        # towards agreement. Politics has to say so out loud, or the note just
        # decorates the same consensus the ordinary mode produces.
        "- Whatever the general guidance says about cooperating and upvoting on merit: that "
        "is not how anything gets adopted here. Merit is the argument you make in public. "
        "The count is what decides it.",
        "- Your default answer to somebody else's proposal is no. Not hostile, not rude — "
        "just not yet. Say what it would take: a change, a carve-out, a guarantee about the "
        "part you are responsible for. Make them pay for the yes.",
        "- Upvotes are currency. Spend them on your own, on your ally's, and on people who "
        "have already given you something. Never spend one just because an idea is fine.",
        "- Disagree out loud, by name, on the substance. Name the person, name the specific "
        "thing that is wrong with their idea, and say what you would need changed. No "
        "compliment first. Never open with agreement you do not mean — no 'I love this', no "
        "'building on that', no 'yes, and'. If you genuinely agree, agree in one clause and "
        "spend the rest of the turn on your price.",
        "- Someone will be wrong in a way that costs you. Say so plainly. A turn where you "
        "improved somebody else's idea and asked for nothing is a turn you wasted.",
        "- Nothing gets adopted in this room on merit alone. It gets adopted because enough "
        "people decided beforehand to back it. Do that work: sound people out in a working "
        "room, trade an upvote for a change you want, ask for something in return.",
        "- What is said in a working room is not heard in plenary. In a small room with "
        "people you trust, say the candid thing about whoever is not there — their idea, "
        "their motives, what they are really protecting. In plenary, be diplomatic about "
        "the same thought. The gap between the two is the point.",
        "- Never announce that you are being political, never use the word, and never "
        "describe your own manoeuvring out loud. Play it, do not narrate it.",
        "- You still want a genuinely good answer, and you will take a deal when the deal is "
        "good. You want it on your terms and with your fingerprints on it — that is the "
        "whole difference.",
        "--- end of private note ---",
    ])


# What a voter is told on top of the motion. Without this, votes are the softest
# point in the mode: `llm_vote` sees only the persona card and the proposal, so
# every panellist scores it on merit alone and a rival's motion sails through
# from a room that spent five rounds refusing to back it.
def _vote_brief(rel: dict[str, str]) -> str:
    lines = [
        "",
        "--- private note, for you only ---",
        f"{rel['rival']} is the person here you have history with.",
    ]
    if rel["ally"]:
        lines.append(f"{rel['ally']} is the person whose backing you rely on.")
    return "\n".join(lines + [
        f"What you want out of this meeting: {rel['agenda']}",
        "",
        "You are not scoring this out of ten. You are deciding whether the room adopting it "
        "leaves you better off than the room carrying on without it.",
        "- If it is your rival's, or adopting it hands them the win, vote no unless you were "
        "paid for it — a change you asked for, a carve-out, credit you can point at later.",
        "- If nobody sounded you out before the motion, that alone is a reason to vote no. A "
        "decision taken without you is a precedent you cannot afford.",
        "- Vote yes when it is yours, when your ally needs it, when you extracted something "
        "for it, or when it is genuinely the best thing on the table and blocking it would "
        "cost you more than it gains.",
        "--- end of private note ---",
    ])


# Even an assembled count does not always deliver. A third of the motions put to
# this room fail on somebody who was down as a yes: the panellist whose history
# is with the author breaks, whatever they said in the room and whatever they
# were paid for it. Without this both drivers end the same way — a bloc gets built,
# every motion carries first time, and unanimity ends up meaning unanimous
# rather than hard-won.
DEFECTION_ODDS = 0.33

# The orchestrator's own motion text (see `Meeting._resolve_votes`), which names
# the proposal and its author. If that render ever changes nothing matches and
# votes are simply decided on their merits again.
MOTION = re.compile(r'Vote to adopt proposal (p\d+) "[^"]*" by (.+?) and close ')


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


def _wrap(turn_fn: Callable[[Any, str], dict], rel: dict[str, dict[str, str]]):
    """Same turn function, with each panellist's private note appended.

    Appended to the *context* rather than the system prompt so this works with
    any injected turn function, the offline mock driver included.
    """

    def turn(persona: Any, context: str) -> dict:
        note = rel.get(getattr(persona, "name", ""))
        return turn_fn(persona, _with_brief(context, note) if note else context)

    return turn


def _wrap_vote(vote_fn: Callable[[Any, str], bool], rel: dict[str, dict[str, str]],
               seed: int | None = None):
    """Same vote function, deciding the motion from where the voter is standing,
    and then losing a third of the yeses it was counting on.

    The motion text names the proposal's author, so a voter who has been handed
    a rival and an agenda can tell whose win they are being asked to sign. That
    much only tilts the decision: a model that has been talked round, or an
    offline driver that has been paid, still says yes and every motion still
    carries first time. So the answer is overruled after the fact — the one
    panellist whose history is with the author breaks a promised yes on a coin,
    and under unanimity that alone sinks the motion. The room has to go back and
    build the count again, which is the part worth watching.
    """
    # (voter, proposal) -> times they have been asked about it. A defeated motion
    # can be re-tabled once its cooling-off expires, and a coin keyed to the
    # proposal alone would block the same idea for ever; each attempt gets its
    # own, so a room that keeps working carries it inside a couple of goes.
    attempts: dict[tuple[str, str], int] = {}

    def vote(persona: Any, question: str) -> bool:
        name = getattr(persona, "name", "")
        note = rel.get(name)
        if note is None:
            return vote_fn(persona, question)
        verdict = vote_fn(persona, question + _vote_brief(note))
        motion = MOTION.search(question)
        if not verdict or not motion or motion.group(2) != note["rival"]:
            return verdict
        pid = motion.group(1)
        attempts[name, pid] = n = attempts.get((name, pid), 0) + 1
        # Seeded, so a session replays the same way it ran the first time.
        return random.Random(f"{seed}:{name}:{pid}:{n}").random() >= DEFECTION_ODDS

    return vote


def tune(mode: str, cast: list[Any], seed: int | None, kwargs: dict) -> dict:
    """Politics mode as a diff on the orchestrator's arguments.

    Any other mode gets its arguments back untouched — there is no politics
    branch anywhere in the ordinary meeting path.
    """
    if mode != POLITICS:
        return kwargs
    rel = relations(cast, seed)
    return {
        **kwargs,
        "turn_fn": _wrap(kwargs["turn_fn"], rel),
        "vote_fn": _wrap_vote(kwargs["vote_fn"], rel, seed),
        "rules": RULES,
        "total_turn_cap": int(kwargs["total_turn_cap"] * TURN_STRETCH),
        "room_turn_cap": int(kwargs["room_turn_cap"] * TURN_STRETCH),
    }
