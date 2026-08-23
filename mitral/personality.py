"""Generate a cast of brainstorming personalities.

The hard part is not writing personalities, it's writing personalities that
don't collapse into the same three ideas. Two things make that work:

1.  Core traits are sampled on *orthogonal axes* and dealt without replacement,
    while each agent writes its own topic-specific lens.
2.  `voice` is deliberately independent of `cognition`. The funny one is funny
    in delivery while still reasoning rigorously — humour is a costume, not a
    brain. That's what stops the comic relief from being useless.
"""

import argparse
import json
import random
import re

from pydantic import BaseModel, Field

from .llm import FAST_MODEL, complete_json
from .politics import FACTIONAL, POLITICS, POLITICS_SYSTEM

# How the agent actually generates ideas. Dealt without replacement. Keep the
# pool evenly split between analytical and imaginative/intuitive approaches so
# a panel does not default to five variations of critique and optimisation.
COGNITION = [
    # Analytical approaches (10)
    ("first-principles", "strips the problem to physics and money and rebuilds from there"),
    ("analogical", "solves it by finding a solved problem in a distant field"),
    ("empirical", "wants the cheapest experiment that would kill the idea today"),
    ("constraint-driven", "invents a brutal limitation and designs inside it"),
    ("systemic", "hunts the feedback loop that keeps regenerating the problem"),
    ("probabilistic", "thinks in odds and expected value, not in outcomes"),
    ("economic", "follows the incentives and asks who profits from each version"),
    ("ethnographic", "watches what people actually do instead of what they say"),
    ("temporal", "asks what changes if this happens in a week versus in a year"),
    ("simulation", "plays the idea forward three moves and reports the board"),

    # Imaginative and intuitive approaches (10)
    ("intuitive", "notices the idea with the strongest pull, then works backwards to explain why"),
    ("visual-spatial", "turns the problem into shapes, spaces, paths, and arrangements people can feel"),
    ("associative", "follows surprising connections between images, memories, and half-formed ideas"),
    ("empathic", "feels for the unspoken emotional need beneath what people say they want"),
    ("sensory", "imagines what the solution should look, sound, feel, smell, or taste like"),
    ("playful", "treats the problem like a toy, bends its rules, and follows whatever becomes delightful"),
    ("mythic", "finds the archetype, ritual, or transformation story hiding inside the problem"),
    ("aesthetic", "searches for the most elegant, resonant, and emotionally coherent form"),
    ("improvisational", "builds on the last idea with yes-and energy and discovers the destination en route"),
    ("dreamlike", "suspends practicality long enough to picture an impossible version worth stealing from"),
]

# Delivery style only — orthogonal to cognition on purpose. Dealt without replacement.
VOICE = [
    "deadpan stand-up comic", "over-caffeinated hype man", "weary night-shift sysadmin",
    "hushed nature documentarian", "conspiracy-corkboard obsessive", "noir detective",
    "kindergarten teacher", "sports commentator", "disappointed Victorian naturalist",
    "true-crime podcast host", "airline pilot on the intercom", "medieval town crier",
    "livestock auctioneer", "late-night infomercial host", "shipping forecast announcer",
    "grumpy taxi driver", "wine sommelier", "military drill instructor",
    "1950s newsreel announcer", "gossip columnist",
]

# The grounded equivalents. Same axes, no costume: these are colleagues in a
# meeting, not characters at a fancy-dress party. Use these when the topic is
# real work ("how should we architect this service") and a beekeeper would just
# be noise.

# Grounded voice: temperament, still orthogonal to cognition.
TEMPERAMENT = [
    "upbeat and encouraging, builds on other people's ideas out loud",
    "dry and funny, undercuts tension with a one-liner then makes the point",
    "serious and analytical, speaks in numbers and tradeoffs",
    "cautious, always names the failure mode first",
    "blunt and skeptical, says the unpopular thing without softening it",
    "warm facilitator, keeps pulling the quiet people back in",
    "impatient, wants a decision and visibly hates circling",
    "curious, answers with a question that reframes the problem",
    "quiet and sparing, but what they say lands hard",
    "diplomatic, restates each disagreement until both sides recognise it",
    "stubbornly literal, won't move on until the terms are actually defined",
    "playful, tests an idea by exaggerating it until it breaks",
    "a magpie, keeps dragging in something they read this week",
    "earnest and sincere, with no irony whatsoever",
    "self-deprecating, floats ideas as if they're probably stupid",
    "competitive, treats the whiteboard like a scoreboard",
    "a long-winded storyteller who does eventually land somewhere useful",
    "anxious, wants everything written down before agreeing to it",
    "unflappable, same tone in a crisis as over coffee",
    "a wry veteran who has sat through this exact meeting before",
]

SKEPTICAL_TEMPERAMENT = "blunt and skeptical, says the unpopular thing without softening it"
POSITIVE_TEMPERAMENTS = [
    TEMPERAMENT[i] for i in (0, 1, 5, 7, 11, 13, 14)
]
NEUTRAL_TEMPERAMENTS = [
    voice for voice in TEMPERAMENT
    if voice not in POSITIVE_TEMPERAMENTS and voice != SKEPTICAL_TEMPERAMENT
]

# mode -> the voice pool it deals from. Politics keeps its pool, its persona
# prompt, and its meeting rules together in mitral/politics.py; from here it is
# just a third mode.
MODES = {"wild": VOICE, "grounded": TEMPERAMENT, POLITICS: FACTIONAL}


class Traits(BaseModel):
    mode: str
    cognition: str
    cognition_desc: str
    lens: str = ""  # Filled by the persona-writing model, not the trait sampler.
    voice: str
    risk: int = Field(ge=1, le=5)        # 1 = safe and shippable, 5 = moonshot
    abstraction: int = Field(ge=1, le=5)  # 1 = tactical detail, 5 = systemic
    dominance: int = Field(ge=1, le=5)    # how hard they push their own idea


class Persona(BaseModel):
    name: str
    tagline: str
    bio: str
    how_they_argue: str
    pet_peeve: str
    opening_move: str
    traits: Traits


def sample_traits(
    n: int, rng: random.Random, mode: str = "grounded", used: list[Traits] | None = None
) -> list[Traits]:
    """Deal n orthogonal trait sets.

    Dominance is the one axis we don't leave to chance: exactly one agent gets
    to be forceful. Otherwise the serious high-dominance archetype turns every
    meeting into a monologue.
    """
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}, expected one of {sorted(MODES)}")
    voice_pool = MODES[mode]
    if used:
        # Adding to a live panel: the traits already in the room are spent, so
        # the newcomer stays orthogonal to everyone rather than to nobody.
        spent_cog = {t.cognition for t in used}
        cognition_pool = [c for c in COGNITION if c[0] not in spent_cog]
        voice_pool = [v for v in voice_pool if v not in {t.voice for t in used}]
    else:
        cognition_pool = COGNITION
    if n > min(len(cognition_pool), len(voice_pool)):
        raise ValueError("the trait pools are exhausted — that's as big as a panel gets")

    cognitions = rng.sample(cognition_pool, n)
    if mode == "grounded" and not used:
        # Keep one person whose job is to challenge the room, then fill the
        # other seats with an even mix of constructive and neutral voices.
        voices = [SKEPTICAL_TEMPERAMENT]
        remaining = n - 1
        positive_count = min((remaining + 1) // 2, len(POSITIVE_TEMPERAMENTS))
        neutral_count = remaining - positive_count
        voices += rng.sample(POSITIVE_TEMPERAMENTS, positive_count)
        voices += rng.sample(NEUTRAL_TEMPERAMENTS, neutral_count)
        rng.shuffle(voices)
    else:
        voices = rng.sample(voice_pool, n)

    dominance = [rng.randint(1, 3) for _ in range(n)]
    dominance[rng.randrange(n)] = rng.choice([4, 5])

    return [
        Traits(
            mode=mode,
            cognition=cog,
            cognition_desc=desc,
            voice=voice,
            risk=rng.randint(1, 5),
            abstraction=rng.randint(1, 5),
            dominance=dom,
        )
        for (cog, desc), voice, dom in zip(cognitions, voices, dominance)
    ]


SYSTEM = """You invent members of a brainstorming panel. Each one is a real \
character with a real way of thinking, not a job title with an adjective.

Hard rules:
- The voice is a delivery style, NOT their intelligence. A character with a \
comic voice must still produce genuinely sharp, useful ideas — they just phrase \
them funny. Never write a character whose contribution is only jokes.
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
- Give them a specific past, not a vague one. "Ran logistics for a touring \
circus" beats "has experience in operations".

Choose the character's lens yourself. The lens is a short, free-text statement \
of the perspective they instinctively bring to this specific topic. Make it \
surprising but useful; do not select from a stock list.

Return JSON with exactly these keys: name, tagline, bio, how_they_argue, \
pet_peeve, opening_move, lens. All values are strings. tagline is under 10 words, \
bio is 2-3 sentences, the rest are one sentence each."""

GROUNDED_SYSTEM = """You invent members of a brainstorming panel. These are \
ordinary competent colleagues in a real meeting — no costumes, no gimmicks, no \
quirky hobbies standing in for a personality.

Hard rules:
- Their temperament is how they behave in the room, NOT their intelligence. The \
funny one is still sharp; the cautious one still ships things.
- They are credible on the topic at hand. Give them plausible relevant \
experience, not an exotic backstory.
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
- What makes them distinct is what they push for and what they refuse to let \
slide, not an accent or a catchphrase.

Choose the character's lens yourself. The lens is a short, free-text statement \
of the stakeholder, responsibility, or perspective they represent for this \
specific topic. It must be credible and useful, not selected from a stock list.

Return JSON with exactly these keys: name, tagline, bio, how_they_argue, \
pet_peeve, opening_move, lens. All values are strings. tagline is under 10 words, \
bio is 2-3 sentences, the rest are one sentence each."""


def _system(mode: str) -> str:
    if mode == "wild":
        return SYSTEM
    return POLITICS_SYSTEM if mode == POLITICS else GROUNDED_SYSTEM


def _prompt(t: Traits, topic: str, existing: list[Persona], brief: str | None = None) -> str:
    lines = [f"The panel is brainstorming: {topic}"]
    if brief:
        # Cast for the document, not just the sentence above it. Without this a
        # PDF about hospital rostering gets a panel assembled for the one-line
        # topic, and nobody in the room is credible on what they're reviewing.
        lines += [
            "",
            brief,
            "",
            "This panellist has to be worth having in the room for that document: "
            "credible on its subject matter, and bringing a perspective it needs.",
        ]
    lines += [
        "",
        "Build a panellist with these traits:",
        f"- Thinks by being {t.cognition}: {t.cognition_desc}",
    ]
    if t.mode == "wild":
        lines += [
            f"- Talks like a {t.voice}",
        ]
    else:
        lines += [
            f"- In the room they are {t.voice}",
        ]
    lines += [
        f"- Risk appetite {t.risk}/5, abstraction {t.abstraction}/5, forcefulness {t.dominance}/5",
    ]
    if existing:
        lines += [
            "",
            "Already on the panel. Read these properly — the new panellist must not "
            "share a career, an industry, a former employer type, or a seniority "
            "story with any of them:",
        ]
        for p in existing:
            lines.append(f"- {p.name} ({p.tagline}; lens: {p.traits.lens}): {p.bio}")
        lines += [
            "",
            "If the people above are all ex-startup operators, this one is not. Draw "
            "their background from somewhere else entirely: public sector, trades, "
            "academia, the military, a family business, a regulated industry, a job "
            "they left. Range across ages and career stages too.",
        ]
    return "\n".join(lines)


# "Okay, hear me out —" is the opener the model reaches for whatever the prompt
# says, and eight panellists all clearing their throats the same way reads as
# one voice. Cut it after the fact: the line should start at the idea.
_PREAMBLE = re.compile(
    r"^\W*(?:ok(?:ay)?|alright|right|so|now|look|listen)?[\s,]*hear me out[\s,.:;!?\u2014-]*",
    re.IGNORECASE,
)


def no_preamble(text: str) -> str:
    """Drop a throat-clearing opener, keeping the sentence that follows it."""
    cut = _PREAMBLE.sub("", text.strip(), count=1)
    if not cut:
        return text
    return cut[0].upper() + cut[1:]


def _normalise(text: str) -> str:
    return " ".join("".join(c for c in text.lower() if c.isalnum() or c.isspace()).split())


def _collides(p: Persona, cast: list[Persona]) -> str | None:
    """Whether this persona is a copy of one we already have.

    Showing the model previous bios stops backgrounds converging, but it also
    hands it something to plagiarise — it will occasionally return an earlier
    bio verbatim. Catch that here rather than shipping twins.
    """
    for other in cast:
        if _normalise(p.name) == _normalise(other.name):
            return f"the name {other.name!r}"
        if _normalise(p.bio) == _normalise(other.bio):
            return f"{other.name}'s bio, word for word"
        if _normalise(p.traits.lens) == _normalise(other.traits.lens):
            return f"{other.name}'s lens {other.traits.lens!r}"
    return None


def _write_persona(
    traits: Traits, topic: str, cast: list[Persona], seed: int | None, mode: str,
    brief: str | None = None,
) -> Persona:
    """One panellist who isn't a copy of anyone already in the room."""
    prompt = _prompt(traits, topic, cast, brief)
    person: Persona | None = None
    for _ in range(3):
        data = complete_json(_system(mode), prompt, seed=seed, model=FAST_MODEL)
        lens = str(data.pop("lens", "")).strip()
        if not lens:
            prompt += "\n\nThe lens field is required and must be a specific free-text perspective."
            seed = None
            continue
        if isinstance(data.get("opening_move"), str):  # let Pydantic catch a missing one
            data["opening_move"] = no_preamble(data["opening_move"])
        person = Persona(**data, traits=traits.model_copy(update={"lens": lens}))
        clash = _collides(person, cast)
        if clash is None:
            return person
        # Nudge off the collision and re-roll the sampler by dropping the seed.
        prompt += (
            f"\n\nYour last attempt reused {clash}. Write a completely "
            "different person: different name, different career, different city, "
            "different decade of experience."
        )
        seed = None
    if person is None:
        raise ValueError("the model did not provide the required free-text lens")
    return person


def generate_cast(
    topic: str, n: int = 5, seed: int | None = None, mode: str = "grounded",
    brief: str | None = None,
) -> list[Persona]:
    """Generate n personalities, sequentially so each can differentiate itself."""
    return list(generate_cast_iter(topic, n, seed, mode, brief))


def generate_cast_iter(
    topic: str, n: int = 5, seed: int | None = None, mode: str = "grounded",
    brief: str | None = None,
):
    """Yield personalities as soon as each sequential model call finishes."""
    rng = random.Random(seed)
    cast: list[Persona] = []
    for traits in sample_traits(n, rng, mode):
        person = _write_persona(traits, topic, cast, seed, mode, brief)
        cast.append(person)
        yield person


def add_panellist(
    topic: str, cast: list[Persona], seed: int | None = None, mode: str = "grounded",
    brief: str | None = None,
) -> Persona:
    """One more panellist for a panel that's already running."""
    rng = random.Random(seed)
    traits = sample_traits(1, rng, mode, used=[p.traits for p in cast])[0]
    return _write_persona(traits, topic, cast, seed, mode, brief)


class Pitch(BaseModel):
    """One panellist's opening idea."""

    idea: str = Field(description="the idea in under 8 words")
    mechanism: str = Field(description="the underlying lever, under 10 words — used to de-duplicate")
    pitch: str = Field(description="how they'd say it out loud, in their voice")
    sharp_edge: str = Field(description="the concrete detail that makes it more than a vibe")


PITCH_SYSTEM = """You are speaking as one member of a brainstorming panel. \
Give your first idea on the topic.

Hard rules:
- The idea must be genuinely usable, not a joke. Your voice is how you say it, \
not how well you think.
- Think hard about the underlying why: the human need, motivation, tension, or \
desired change behind the topic. The pitch must briefly show why this mechanism \
would produce that outcome and why people would participate; merely repeating \
the topic is not a reason.
- The IDEA ITSELF must be the product of your thinking style, not just the way \
you introduce it. Someone shown only the idea, with your name removed, should be \
able to guess which thinking style produced it. If your style is adversarial, the \
idea is built around a break; if it is subtractive, the idea is something removed; \
if it is historical, the idea rests on a specific thing that already happened. An \
ordinary idea with your style bolted onto the first sentence is a failure.
- Be specific. Name a thing, a place, a number, a mechanism. No "leverage synergies".
- Do not repeat anyone else's MECHANISM. Two ideas that move the same lever are the \
same idea, however differently they are named — "refrigerated pods in car parks" and \
"shipping-container kitchens in bus depots" are one idea, not two. Read the pitches \
below in full and pick a different lever, not a different wrapper.

Return JSON with exactly these keys: idea, mechanism, pitch, sharp_edge. All \
strings. idea is under 8 words, mechanism names the underlying lever in under 10 \
words, pitch is 2-3 sentences in your voice, sharp_edge is one sentence."""


def _pitch_prompt(p: Persona, topic: str, said: list[tuple[Persona, Pitch]]) -> str:
    t = p.traits
    lines = [
        f"Topic: {topic}",
        "",
        f"You are {p.name} — {p.tagline}.",
        f"{p.bio}",
        f"You think by being {t.cognition}: {t.cognition_desc}",
        f"You drag every problem back to {t.lens}." if t.mode == "wild"
        else f"You argue on behalf of {t.lens}.",
        f"You talk like a {t.voice}." if t.mode == "wild"
        else f"In the room you are {t.voice}.",
        f"Risk appetite {t.risk}/5, abstraction {t.abstraction}/5.",
        f"You argue like this: {p.how_they_argue}",
    ]
    lines += [
        "",
        f"Your idea must visibly be the work of someone {t.cognition_desc}.",
    ]
    if said:
        lines += [
            "",
            "Already on the table. Your mechanism must differ from every mechanism "
            "listed here — not just the wording:",
        ]
        for sp, sq in said:
            lines += [
                f"- {sp.name} — {sq.idea}",
                f"  mechanism: {sq.mechanism}",
                f"  {sq.pitch}",
            ]
    return "\n".join(lines)


def one_take(
    p: Persona, topic: str, said: list[tuple[Persona, Pitch]], seed: int | None = None
) -> Pitch:
    """A single opening idea, told what's already been said so it doesn't repeat it."""
    pitch = Pitch(**complete_json(PITCH_SYSTEM, _pitch_prompt(p, topic, said), seed=seed))
    pitch.pitch = no_preamble(pitch.pitch)
    return pitch


def first_takes(cast: list[Persona], topic: str, seed: int | None = None) -> list[Pitch]:
    """Each panellist's opening idea, in order, each aware of what came before."""
    said: list[tuple[Persona, Pitch]] = []
    for p in cast:
        said.append((p, one_take(p, topic, said, seed)))
    return [q for _, q in said]


class Deliberation(BaseModel):
    """What the panel does with the ideas once they're all on the table."""

    plan_speaker: str = Field(description="name of the panellist who makes it testable")
    plan_text: str = Field(description="how they'd make the leading idea testable, in their voice")
    test_speaker: str = Field(description="name of the panellist who stress-tests it")
    test_text: str = Field(description="the failure mode they push on, in their voice")
    winner_speaker: str = Field(description="name of the panellist whose idea the panel backs")
    why: str = Field(description="one sentence on why that idea won")


DELIBERATE_SYSTEM = """You are running a brainstorming panel that has just \
heard everyone's opening idea. Now the panel does three things: makes the \
strongest idea testable, stress-tests it, and picks a winner.

Hard rules:
- Pick the two speakers from the panel below by how they think. The one who \
makes it testable should be someone empirical, pragmatic or constraint-driven; \
the one who stress-tests should be someone adversarial, contrarian or cautious. \
Do not use the same person twice.
- Write each line in that person's actual voice, the way they'd say it out loud.
- Be concrete. Name the pilot, the number, the week, the thing that breaks. \
"We should validate our assumptions" is a failure.
- The winner is the idea with the sharpest mechanism, not the loudest pitch. It \
does not have to be the first one.

Return JSON with exactly these keys: plan_speaker, plan_text, test_speaker, \
test_text, winner_speaker, why. All strings. plan_text and test_text are 1-2 \
sentences each, why is one sentence."""


def _panel_brief(cast: list[Persona], topic: str, pitches: list[Pitch]) -> str:
    lines = [f"Topic: {topic}", "", "The panel and what each of them just pitched:"]
    for p, q in zip(cast, pitches):
        t = p.traits
        lines += [
            f"- {p.name} — {p.tagline}",
            f"  thinks by being {t.cognition}: {t.cognition_desc}",
            f"  in the room they are {t.voice}",
            f"  pitched: {q.idea} (mechanism: {q.mechanism})",
            f"  {q.pitch}",
        ]
    return "\n".join(lines)


def deliberate(
    cast: list[Persona], topic: str, pitches: list[Pitch], seed: int | None = None
) -> Deliberation:
    """The plan beat, the stress-test beat, and the panel's verdict."""
    data = complete_json(DELIBERATE_SYSTEM, _panel_brief(cast, topic, pitches), seed=seed)
    return Deliberation(**data)


REPLY_SYSTEM = """You are one member of a brainstorming panel. Someone in the \
room has just said something to you. Answer them in one or two sentences, in \
your own voice.

Hard rules:
- Actually engage with what they said. Take it somewhere, push back on it, or \
build on it — do not just acknowledge it and promise to consider it later.
- Stay in character and keep thinking the way you think.
- No preamble, no "great question". Just the reply.

Return JSON with exactly one key: text."""


def reply(
    p: Persona, topic: str, message: str, seed: int | None = None, brief: str | None = None
) -> str:
    """One panellist's answer to something a human said in the room."""
    t = p.traits
    prompt = "\n".join([
        f"Topic: {topic}",
        # A reply is one call, so the whole brief goes in: half of what a human
        # interrupts to ask is "what does the document actually say about X".
        *(["", brief] if brief else []),
        "",
        f"You are {p.name} — {p.tagline}.",
        p.bio,
        f"You think by being {t.cognition}: {t.cognition_desc}",
        f"You drag every problem back to {t.lens}." if t.mode == "wild"
        else f"You argue on behalf of {t.lens}.",
        f"You talk like a {t.voice}." if t.mode == "wild"
        else f"In the room you are {t.voice}.",
        f"You argue like this: {p.how_they_argue}",
        f"It bugs you when: {p.pet_peeve}",
        "",
        f"They said: {message}",
    ])
    data = complete_json(REPLY_SYSTEM, prompt, seed=seed)
    return no_preamble(str(data["text"]))


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate a brainstorming panel.")
    ap.add_argument("topic", help="what the panel will brainstorm about")
    ap.add_argument("-n", type=int, default=6, help="number of panellists (default 6, max 20)")
    ap.add_argument("--seed", type=int, help="reproducible cast")
    ap.add_argument("--mode", choices=sorted(MODES), default="grounded",
                    help="grounded = normal colleagues, wild = eccentric outsiders")
    ap.add_argument("--json", action="store_true", help="dump raw JSON")
    ap.add_argument("--pitch", action="store_true", help="also generate each panellist's first idea")
    ap.add_argument("--traits-only", action="store_true", help="show the sampled traits, no API calls")
    args = ap.parse_args()

    if args.traits_only:
        for t in sample_traits(args.n, random.Random(args.seed), args.mode):
            print(t.model_dump_json())
        return

    cast = generate_cast(args.topic, args.n, args.seed, args.mode)
    takes = first_takes(cast, args.topic, args.seed) if args.pitch else [None] * len(cast)
    if args.json:
        print(json.dumps([
            {**p.model_dump(), "first_take": q.model_dump() if q else None}
            for p, q in zip(cast, takes)
        ], indent=2))
        return
    for p, q in zip(cast, takes):
        t = p.traits
        print(f"\n\033[1m{p.name}\033[0m — {p.tagline}")
        print(f"  {t.cognition} · {t.lens} · {t.voice} · "
              f"risk {t.risk} abstraction {t.abstraction} force {t.dominance}")
        print(f"  {p.bio}")
        print(f"  Argues: {p.how_they_argue}")
        print(f"  Hates:  {p.pet_peeve}")
        print(f"  Opens:  {p.opening_move}")
        if q:
            print(f"\n  \033[1m>> {q.idea}\033[0m  ({q.mechanism})")
            print(f"  {q.pitch}")
            print(f"  Edge:   {q.sharp_edge}")


if __name__ == "__main__":
    main()
