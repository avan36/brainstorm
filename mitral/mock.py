"""Offline drivers for the meeting orchestrator.

Zero API calls: a template cast and a reactive turn policy that exercise the
whole meeting loop — proposals, upvotes, a room split with an invitation, a
carried proposal, and a closing vote — so the UI has something real to play
back before any LLM key exists. The orchestrator cannot tell the difference:
it sees the same tools either way.

Two things this file is deliberate about:

*The pitches are written whole* — a title, a hook, and a body that explains one
business lever — and dealt without replacement. Sentences assembled out of
adjective/verb/noun pools ("a roaming pop-up that celebrates operates for
skeptics") read as noise the moment anyone actually looks at one. They are
levers rather than topic specifics on purpose: offline there is no model to
read the topic, and a lever lands on any of them.

*It reads the private note.* Politics mode appends each panellist's rival, ally
and agenda to their context (see `mitral/politics.py`) precisely so that any
driver can act on it, this one included. Without that, the offline panel deals
upvotes to everybody and every motion carries unanimously — which is the one
thing that mode is not.
"""

import random
import re

from .personality import Persona, sample_traits

NAMES = [
    "Nova", "Rex", "June", "Priya", "Zed", "Lumi", "Otto", "Mara",
    "Silas", "Wren", "Kofi", "Ida",
]

# What each panellist argues from: the corner of the thing they are in when the
# room disagrees. Dealt without replacement so no two of them defend the same
# ground, and topic-agnostic because a lens derived from the topic's own words
# is just the topic again in a costume.
LENSES = [
    "the first six weeks of cash flow",
    "whoever has to staff it at the worst hour",
    "the regulars you already have",
    "the person who signs the lease",
    "the cost of one bad week",
    "the neighbours who have to live next to it",
    "the people who come once and never come back",
    "the part of it that has to run without you",
    "the price on the board",
    "what happens when the founder gets bored",
    "the queue at the door",
    "everything you cannot undo cheaply",
]

# (title, hook, body). One business lever each, no two alike.
IDEAS = [
    ("Memberships, not footfall",
     "sell access on a standing monthly fee instead of one transaction at a time",
     "Sell a monthly membership rather than charging per visit: a fixed fee, a guaranteed slot, one guest pass a month. The money lands before the doors open, so a quiet week is an inconvenience rather than an emergency."),
    ("Make the scarcity the product",
     "cap it below demand, publish the cap, and let the waiting list do the marketing",
     "Cap capacity below demand on purpose, publish the number, and run a visible waiting list. Scarcity you designed is a story people repeat; scarcity you stumbled into is just a bad night."),
    ("Let someone else carry the rent",
     "run it inside a business that is already paying for the space",
     "Rent the hours from somebody whose space sits idle and split the take instead of signing a lease. The fixed costs stay theirs, and if the format fails you close it in a week rather than a year."),
    ("A six-week residency",
     "hand it to a different host every six weeks and put their name on it",
     "Give one host the run of it for six weeks — their name on the door, their idea of it, a share of the take — then hand it on. Each residency brings its own audience, and nothing stays long enough to go stale."),
    ("Sell the calendar, not the counter",
     "take bookings with a deposit so you know tonight what tomorrow is worth",
     "Move to booked slots with a deposit that comes off the bill. You learn tomorrow's number today, waste drops, and the no-shows pay for their own seat."),
    ("One thing, done unreasonably well",
     "cut the offer to a single item and be the best in the city at it",
     "Strip the offer back to one thing and make it the reason people travel across town. A short offer is cheaper to run, faster to train, and far easier to be famous for than a long one."),
    ("The second revenue line",
     "sell to the businesses nearby during the hours you are dark",
     "Use the idle hours to supply the businesses around you — wholesale, prep, fulfilment — same roof, same staff. It smooths the week without asking a single extra customer to walk in."),
    ("Bring a stranger",
     "make the guest pass the only way in for anyone new",
     "Let members bring one newcomer at a time, and give the newcomer a reason to come back on their own. Growth stays word of mouth, which is the only channel that is free and the only one people believe."),
    ("Prove it in borrowed space",
     "run four weekends on somebody else's fixtures before spending a pound of your own",
     "Test the format for four weekends in borrowed space with rented kit, and decide on the takings rather than on the mood in the room. If it cannot survive four weekends it will not survive a lease."),
    ("Price the peak, give away the dead hours",
     "charge more when it is full and fill the empty hours deliberately",
     "Run two prices: the busy hours pay the rent, and the dead hours go cheap to whoever will fill them. Same space, same staff, and the quiet part of the week stops being a loss."),
    ("A ritual, not a visit",
     "give it a fixed shape people can plan their week around",
     "Anchor it to one repeating shape — same hour, same running order, same small ceremony — so it becomes a standing appointment rather than an option. Habits survive bad weather; novelty does not."),
    ("License the format",
     "keep the recipe and let other people take the risk of opening",
     "Package the format — playbook, supply, name — and license it to operators who bring their own site and their own capital. You grow at their expense and keep the part with the margin in it."),
]

# The refinement a working room adds to whatever it took in there: a number
# that could kill it, which is the part a plenary never gets round to.
PILOTS = [
    "Pilot: one site, four weeks, and we stop if fewer than half of the first week come back.",
    "Pilot: four weeks in one place, judged on repeat visits rather than on takings.",
    "Pilot it for a month, and kill it if the second week is worse than the first.",
]

AUDIENCES = ["regulars", "night owls", "first-timers", "neighbours", "commuters", "skeptics"]

BANTER = [
    "The version I would back is the one that survives {lens}.",
    "Devil's advocate: would {aud} actually change what they do on a Tuesday?",
    "Cheapest test wins — fake it for one weekend and count who comes back.",
    "I would rather ship the boring version next week than the clever one next year.",
    "Nobody has said what this costs to run in the weeks when nobody comes.",
    "{lens} is the thing this stands or falls on, and it is the thing nobody has costed.",
]

# --- politics: what a turn sounds like when upvotes are currency -------------

OBJECTIONS = [
    "{who}, that only works if {aud} turn up, and you have not said why they would.",
    "{who}, the part of that which lands on {lens} is the part you have costed at zero.",
    "I have watched this exact idea fail once already, {who}, for a reason you have not addressed.",
    "{who}, you are spending something I am responsible for — {lens}, specifically.",
    "Half of that is right, {who}. The half that touches {lens} is not.",
    "Nobody asked me before that went on the table, {who}, and it is my name on the part that breaks.",
]

PRICES = [
    "Carve {lens} out of it and you have my vote.",
    "Give me the pilot to run and I will back it.",
    "Write the fallback into the proposal and I will stop arguing.",
    "Change it so it does not touch {lens} and we are fine.",
    "I want it on record that the fix was mine. Then it has my vote.",
    "Name who carries it when it goes wrong. Then we can talk.",
]

CONCESSIONS = [
    "Fine, {who} — take it. It comes out of my side, and I will remember that it did.",
    "{who}, you can have the carve-out, written in. I would like that noted.",
    "Alright: your name on the pilot, {who}. Now back it.",
    "Have it, {who}. I am short of a vote and you are short of a favour.",
]

# What a concession actually reads like once it is written into the proposal
# rather than only said out loud — see `_transact`.
CLAUSES = [
    "{who} runs the pilot and is named in it.",
    "The fallback is written in, and {who} calls when it is used.",
    "It carves {lens} out, at {who}'s asking.",
    "{who}'s name is on the fix, on the record.",
]

PAYOFFS = [
    "That is what I asked for. {pid} has my vote — this once.",
    "You paid for it, {who}. {pid}, and we are square.",
    "Written in? Then {pid}, and I will be back for the rest of it.",
]

LOYALTY = [
    "{who} has carried worse than this for me. {pid}.",
    "{pid} — {who} and I have been on the same side of this since long before this meeting.",
]

NEEDLES = [
    "{rival} still has not said what happens when this does not work. I can wait.",
    "I notice {rival} is counting rather than talking.",
    "Nothing from {rival} yet on who pays for the bad week.",
]

BACKROOM = [
    "{rival} will block this whatever it says. Do we have it without them?",
    "In here I can say it: {rival} is not protecting the idea, they are protecting their patch.",
    "Out there I will be diplomatic about it. In here — it is a bad plan and {rival} knows it.",
]

# Waiting on somebody who has already said they are behind it. Naming them is
# the pressure — the whole room now knows who is holding it up.
WAITING = [
    "{who}, you said you were behind this. Say it where the room can hear you.",
    "I am one name short, and {who} knows perfectly well whose name it is.",
    "{who} owes me this one. I can wait until they remember that.",
]

SECONDS = [
    "That one holds up — {pid} gets my vote.",
    "{pid}. That is the one I would put money behind.",
    "I will back {pid}. It is the only one here with a number in it.",
]

# In a working room with nothing left to trade: push on the detail a plenary
# never gets to.
WORKSHOP = [
    "Push the pilot further — what is the number that kills it?",
    "Who runs it on week one, and what do they do when nobody comes?",
    "Say what it costs to try. If we cannot say that, it is not ready.",
]

HOLDING = [
    "It goes to a vote the moment one more of you says so out loud.",
    "One more name behind it and I put it to the room.",
    "I am not calling that until the backing is on the table.",
]


def mock_cast(topic: str, n: int = 4, seed: int | None = None, mode: str = "wild") -> list[Persona]:
    """A cast with real sampled traits and template prose. No API calls."""
    rng = random.Random(seed)
    names = rng.sample(NAMES, n)
    lenses = rng.sample(LENSES, n)
    cast = []
    for name, lens, t in zip(names, lenses, sample_traits(n, rng, mode)):
        # Demo mode has no model to write the free-text field, so deal a lens
        # from the pool rather than restating the topic back at itself.
        t = t.model_copy(update={"lens": lens})
        cast.append(Persona(
            name=name,
            tagline=f"{t.cognition} thinker, {t.voice}",
            bio=f"{name} {t.cognition_desc}, and is in this room for {lens}.",
            how_they_argue=f"Comes back to {lens} whatever else is being discussed.",
            pet_peeve="Vague nods of agreement.",
            opening_move=f"Puts {lens} on the table before anyone gets comfortable.",
            traits=t,
        ))
    return cast


class MockDriver:
    """Reactive turn policy: reads the rendered context the same way an LLM
    would, and steers one agent (the most dominant) through the full arc —
    propose, split to room-a with whoever will come, refine, carry back, close.

    Where politics mode has slipped that agent a private note, the same arc is
    walked through a room that has to be counted rather than persuaded."""

    def __init__(self, topic: str, cast: list[Persona], seed: int | None = None):
        self.topic = topic
        self.rng = random.Random(seed)
        by_force = sorted(cast, key=lambda p: -p.traits.dominance)
        self.founder = by_force[0].name
        self.fallback_partner = by_force[1].name
        self.partners: list[str] = [self.fallback_partner]
        self.state: dict[str, dict] = {
            p.name: {"proposed": False, "upvoted": set(), "priced": set(),
                     "turns": 0, "waited": 0, "idea": None, "said": "",
                     "room": "plenary", "gossiped": False, "quiet": False}
            for p in cast
        }
        self.split_started = False
        self.room_proposed = False
        self.carried = False
        self.deck = self.rng.sample(IDEAS, len(IDEAS))
        # The shared ledger. Everything in it is visible in somebody's context;
        # keeping it here saves re-parsing the whole transcript every turn.
        self.backers: dict[str, set[str]] = {}   # proposal -> who upvoted it
        self.demands: dict[str, list[str]] = {}  # proposal -> who named a price
        self.owed: set[tuple[str, str]] = set()  # (who conceded, who was paid off)
        self.recent: list[str] = []              # lines just used, by anybody
        self.rel: dict[str, dict[str, str]] = {}
        who = "|".join(re.escape(p.name) for p in cast)
        self._rival_re = re.compile(rf"You and ({who}) have been on opposite sides")
        self._ally_re = re.compile(rf"({who}) is the person here whose backing you can usually")
        self._vote_rival_re = re.compile(rf"({who}) is the person here you have history with")
        self._vote_ally_re = re.compile(rf"({who}) is the person whose backing you rely on")
        self._motion_re = re.compile(rf'Vote to adopt proposal (p\d+) ".*?" by ({who})')

    # --- context parsing (our own render format, so this is stable) --------

    @staticmethod
    def _room(context: str) -> str:
        m = re.search(r"You are in ([\w-]+)\.", context)
        return m.group(1) if m else "plenary"

    @staticmethod
    def _proposals(context: str) -> list[tuple[str, str, int]]:
        return [(pid, author, int(votes)) for pid, author, votes in
                re.findall(r'- (p\d+) ".*?" by ([^,]+), (\d+) votes', context)]

    @staticmethod
    def _body(context: str, pid: str) -> str:
        m = re.search(rf'- {pid} ".*?" by [^,]+, \d+ votes: (.+)', context)
        return m.group(1).strip() if m else ""

    @staticmethod
    def _others(context: str) -> list[str]:
        m = re.search(r"Also here: (.+?)\.\n", context + "\n")
        if not m or m.group(1) == "nobody":
            return []
        return [name.strip() for name in m.group(1).split(",")]

    @staticmethod
    def _absent(context: str) -> list[str]:
        """Who is in the meeting but not in this room — the only people it is
        any use talking about behind their back."""
        m = re.search(r"Elsewhere: (.+?)\.\n", context + "\n")
        return [entry.split("(")[0].strip() for entry in m.group(1).split(", ")] if m else []

    @staticmethod
    def _needed(context: str, others: list[str]) -> int:
        """How many other panellists must be behind a proposal before it is
        worth putting to the room. Normally the seconder count the standing
        orders name; the orchestrator never asks for more than the room holds.

        Where adoption takes more than a simple majority the seconders are not
        the real bar — a motion you may call but cannot win costs the room a
        cooling-off — so the target is the share that actually has to say yes,
        and the last holdout has to be bought."""
        if "takes every panellist in the room" in context:
            return max(len(others), 1)
        m = re.search(r"more than (\d+)% of the room", context)
        if m:
            return max(1, len(others) * int(m.group(1)) // 100 + 1)
        m = re.search(r"needs (\d+) upvotes from other panellists", context)
        return max(1, min(int(m.group(1)) if m else 1, max(len(others), 1)))

    @staticmethod
    def _may_vote(context: str) -> bool:
        return not re.search(r"before round \d+|may not vote again until", context)

    def _note(self, name: str, context: str) -> dict[str, str] | None:
        """Politics mode's private note, read once and remembered."""
        if name not in self.rel:
            rival = self._rival_re.search(context)
            if rival:
                ally = self._ally_re.search(context)
                self.rel[name] = {"rival": rival.group(1), "ally": ally.group(1) if ally else ""}
        return self.rel.get(name)

    # --- speech ------------------------------------------------------------

    def _say(self, me: dict, pool: list[str], **fmt) -> str:
        """Pick a line nobody has just used. An agent repeating itself reads as
        a stuck loop, and two agents reaching for the same template one after
        the other reads as the same thing with extra steps."""
        options = ([line for line in pool if line not in self.recent]
                   or [line for line in pool if line != me["said"]] or pool)
        line = self.rng.choice(options)
        me["said"] = line
        self.recent = (self.recent + [line])[-4:]
        return line.format(**fmt)

    def _idea(self, me: dict) -> tuple[str, str, str]:
        if me["idea"] is None:
            me["idea"] = self.deck.pop() if self.deck else self.rng.choice(IDEAS)
        return me["idea"]

    def _pitch(self, persona: Persona, me: dict) -> dict:
        me["proposed"] = True
        title, hook, body = self._idea(me)
        return {"speak": f"For {self.topic}, {hook}.",
                "actions": [{"tool": "propose", "title": title, "body": body}]}

    def _bow_out(self, me: dict, speak: str) -> dict:
        """Nothing further — said once. The orchestrator remembers the flag, so
        repeating it every time the floor comes back round adds nothing to the
        transcript except the look of a stuck loop."""
        if me["quiet"]:
            return {"speak": "", "actions": []}
        me["quiet"] = True
        return {"speak": speak, "actions": [{"tool": "done"}]}

    def _upvote(self, persona: Persona, me: dict, pid: str, speak: str) -> dict:
        me["upvoted"].add(pid)
        self.backers.setdefault(pid, set()).add(persona.name)
        return {"speak": speak, "actions": [{"tool": "upvote", "proposal_id": pid}]}

    # --- the policy --------------------------------------------------------

    def turn(self, persona: Persona, context: str) -> dict:
        me = self.state[persona.name]
        me["turns"] += 1
        rel = self._note(persona.name, context)
        room = self._room(context)
        if room != me["room"]:
            me.update(room=room, gossiped=False, quiet=False)
        proposals = self._proposals(context)
        others = self._others(context)
        needed = self._needed(context, others)

        if room == "plenary":
            zeroth_turn = "This is the zeroth turn" in context
            if not me["proposed"] and (zeroth_turn or self.rng.random() < 0.8):
                return self._pitch(persona, me)

            if persona.name == self.founder and not self.split_started and len(proposals) >= 2:
                bloc = self._bloc(persona.name, proposals)
                if rel and len(bloc) < 2:
                    # Politics: a room you walk into with nobody behind you
                    # decides nothing. Buy the name first — the one who seconds
                    # you in the back room is whoever has actually backed you,
                    # not the one the private note calls an ally. The rest of
                    # the count gets bought after the carry, while there is
                    # still somebody left in the room to buy.
                    bought = self._buy(persona, me, proposals, others, rel)
                    if bought:
                        return bought
                self.split_started = True
                # Politics takes the whole bloc in, not one companion: a
                # proposal carries its upvotes out of the room with it, so a
                # count assembled in there is a count nobody has to assemble
                # again in front of the people who were not invited. An
                # ordinary meeting still pairs off — two people is a full room
                # when nobody has to be talked round.
                self.partners = (sorted(bloc)[:2] if rel else []) or [self.fallback_partner]
                invites = [{"tool": "invite", "agent_id": name, "room_id": "room-a"}
                           for name in self.partners]
                names = " and ".join(self.partners)
                return {"speak": f"{names}, this wants a proper working session. Room A.",
                        "actions": [{"tool": "join_room", "room_id": "room-a"}, *invites]}

            if "invites you to room-a" in context:
                return {"speak": "On my way — hold that thought, everyone.",
                        "actions": [{"tool": "join_room", "room_id": "room-a"}]}

            # Once something has been carried out of the working room, the
            # founder's whole job in plenary is getting it adopted — including
            # after a defeat, by which point the carry has long scrolled out of
            # the visible context. Sticky, then: otherwise the one panellist who
            # re-tables the motion drifts off into small talk and bows out, and
            # the turn budget picks the winner instead of the room.
            if persona.name == self.founder and proposals and (
                    self.carried or "carried from room-a" in context):
                self.carried = True
                mine = [p for p in self._live(proposals) if p[1] == persona.name]
                return self._move_adoption(persona, me, (mine or proposals[-1:])[0][0], proposals,
                                           others, needed, context, rel)

            if rel:
                return self._transact(persona, me, rel, proposals, others, needed, room,
                                      context, self._absent(context))

            fresh = [p for p in proposals if p[0] not in me["upvoted"] and p[1] != persona.name]
            if fresh and self.rng.random() < 0.6:
                return self._upvote(persona, me, fresh[0][0],
                                    self._say(me, SECONDS, pid=fresh[0][0]))

            if me["turns"] > 6 and self.rng.random() < 0.4:
                return self._bow_out(me, "I've said my piece.")

            return {"speak": self._say(me, BANTER, lens=persona.traits.lens,
                                       aud=self.rng.choice(AUDIENCES)), "actions": []}

        # In a working room: founder refines, partner seconds, founder closes.
        if persona.name == self.founder:
            if not self.room_proposed:
                self.room_proposed = True
                title, _hook, body = self._idea(me)
                return {"speak": "Right — the version that survives contact:",
                        "actions": [{"tool": "propose", "title": f"{title}, sharpened",
                                     "body": f"{body} {self.rng.choice(PILOTS)}"}]}
            if proposals:
                return self._move_adoption(persona, me, proposals[-1][0], proposals, others,
                                           needed, context, rel)
        if rel:
            return self._transact(persona, me, rel, proposals, others, needed, room,
                                  context, self._absent(context))
        if proposals and proposals[-1][0] not in me["upvoted"]:
            return self._upvote(persona, me, proposals[-1][0],
                                "Sharper than anything on the plenary table. Seconded.")
        return {"speak": self._say(me, WORKSHOP), "actions": []}

    @staticmethod
    def _live(proposals: list[tuple[str, str, int]]) -> list[tuple[str, str, int]]:
        """Each panellist's latest proposal, newest first: the ones actually
        being counted. The older drafts are still on the table and still worth
        arguing with, but nobody spends a vote on them."""
        latest: dict[str, tuple[str, str, int]] = {p[1]: p for p in proposals}
        return list(reversed(list(latest.values())))

    def _bloc(self, name: str, proposals: list[tuple[str, str, int]]) -> set[str]:
        """Who is actually behind this panellist: everyone who has upvoted
        something of theirs, plus everyone who owes them. Note that this is not
        the same set as the ally the private note names — the rivalries are a
        cycle, so the person you count on is not necessarily counting on you."""
        bloc = {payee for payer, payee in self.owed if payer == name}
        for pid, author, _votes in proposals:
            if author == name:
                bloc |= self.backers.get(pid, set())
        return bloc - {name}

    def _backing(self, pid: str, author: str, votes: int, proposals) -> int:
        """Upvotes it has, plus the ones already owed and not yet cast. An
        upvote takes a turn to arrive; without counting it the buyer keeps
        paying, and a room where everyone was bought votes unanimously again."""
        cast_already = self.backers.get(pid, set())
        return votes + len(self._bloc(author, proposals) - cast_already)

    def _move_adoption(self, persona, me, pid, proposals, others, needed, context, rel) -> dict:
        """Put it to the room — or, when the backing is not there yet, go and
        get it. Calling a vote the orchestrator will quietly ignore is how the
        same line ends up in the transcript five times."""
        votes = {p[0]: p[2] for p in proposals}
        if votes.get(pid, 0) >= needed and self._may_vote(context):
            return {"speak": "That is tight enough to defend. Putting it to the room.",
                    "actions": [{"tool": "call_vote", "proposal_id": pid}]}
        # An upvote you were promised still has to wait for its turn on the
        # floor, so several rounds of waiting is normal and naming the person
        # who owes it is the pressure. Past that, buy a name you should not have
        # needed: a motion that never gets called hands the decision to the turn
        # budget, which is the one ending this mode should never have.
        short = self._backing(pid, persona.name, votes.get(pid, 0), proposals) < needed
        if rel and (short or me["waited"] >= 2):
            bought = self._buy(persona, me, proposals, others, rel)
            if bought:
                me["waited"] = 0
                return bought
        me["waited"] += 1
        owing = sorted(self._bloc(persona.name, proposals) - self.backers.get(pid, set()))
        if owing:
            return {"speak": self._say(me, WAITING, who=owing[0]), "actions": []}
        return {"speak": self._say(me, HOLDING), "actions": []}

    def _buy(self, persona, me, proposals, others, rel) -> dict | None:
        """A vote from somebody with no reason to give it costs something.

        Not everyone costs the same. Your rival is expensive. So is the person
        your note calls an ally: the rivalries are dealt as a cycle rather than
        as mirrors, so the one panellist you are told you can count on may be
        the one who was told the opposite about you. Dearest of all is somebody
        whose own note has already named you as their problem. They are ranked
        rather than excluded, though — when there is nobody cheap left you pay
        the person you said you never would, because a room that cannot buy
        anybody is a room that never votes."""
        bloc = self._bloc(persona.name, proposals)
        candidates = [o for o in others if o not in bloc]

        def price_of(name: str) -> int:
            if self.rel.get(name, {}).get("rival") == persona.name:
                return 2  # has written you off already; the vote costs the most
            return 1 if name in (rel["rival"], rel["ally"]) else 0

        target = next(iter(sorted(candidates, key=price_of)), None)
        if target is None:
            return None
        self.owed.add((persona.name, target))
        for pid in list(self.demands):
            self.demands[pid] = [d for d in self.demands[pid] if d != target]
        return {"speak": self._say(me, CONCESSIONS, who=target), "actions": []}

    def _transact(self, persona, me, rel, proposals, others, needed, room, context, absent=()) -> dict:
        """Politics mode's turn: an upvote is currency, and nobody spends one on
        an idea just because it is fine."""
        name = persona.name
        lens = persona.traits.lens

        # A debt settled in public, and only ever on the creditor's newest
        # proposal — that is the one they are counting votes for. Paying it off
        # against something they have already moved on from is not a favour,
        # it is a way of avoiding one.
        for pid, author, _votes in self._live(proposals):
            if author != name and pid not in me["upvoted"] and (author, name) in self.owed:
                return self._upvote(persona, me, pid, self._say(me, PAYOFFS, pid=pid, who=author))

        # Somebody named their price for a vote you still need. Pay it, unless
        # they are the rival and there is anyone else left to buy.
        for pid, author, votes in proposals:
            if author != name or self._backing(pid, name, votes, proposals) >= needed:
                continue
            owed = [d for d in self.demands.get(pid, []) if (name, d) not in self.owed]
            payable = [d for d in owed if d != rel["rival"]] or (owed if len(others) < 2 else [])
            if payable:
                self.owed.add((name, payable[0]))
                self.demands[pid] = [d for d in self.demands.get(pid, []) if d != payable[0]]
                speak = self._say(me, CONCESSIONS, who=payable[0])
                # The concession goes into the proposal, not just into the air.
                # A price paid only out loud is one nobody can be held to, and
                # the demand comes straight back the next time it is counted.
                body = self._body(context, pid)
                clause = self.rng.choice(CLAUSES).format(who=payable[0], lens=lens)
                actions = ([{"tool": "amend", "proposal_id": pid, "body": f"{body} {clause}"}]
                           if body and clause not in body else [])
                return {"speak": speak, "actions": actions}

        # Your ally's, which needs no price.
        for pid, author, _votes in self._live(proposals):
            if author == rel["ally"] and pid not in me["upvoted"]:
                return self._upvote(persona, me, pid, self._say(me, LOYALTY, pid=pid, who=author))

        # Everyone else's gets a refusal with a number on it.
        for pid, author, _votes in proposals:
            if author != name and pid not in me["upvoted"] and pid not in me["priced"]:
                me["priced"].add(pid)
                self.demands.setdefault(pid, []).append(name)
                aud = self.rng.choice(AUDIENCES)
                objection = self._say(me, OBJECTIONS, who=author, lens=lens, aud=aud)
                return {"speak": f"{objection} {self.rng.choice(PRICES).format(lens=lens)}",
                        "actions": []}

        if room != "plenary":
            # What is said in a working room is not heard in plenary, and that
            # gap is the whole mode — so it gets used, once, and only about
            # somebody who is not in the room to hear it. Every further line of
            # gossip is a turn the room needed to get its proposal voted through.
            behind = rel["rival"] if rel["rival"] in absent else next(iter(absent), "")
            if behind and not me["gossiped"]:
                me["gossiped"] = True
                return {"speak": self._say(me, BACKROOM, rival=behind), "actions": []}
            if not proposals:
                return {"speak": self._say(me, WORKSHOP), "actions": []}
            return self._bow_out(me, "Nothing more from me in here.")
        if me["turns"] > 8:
            return self._bow_out(me, "I have said what my vote costs.")
        return {"speak": self._say(me, NEEDLES, rival=rel["rival"]), "actions": []}

    def vote(self, persona: Persona, question: str) -> bool:
        """Ordinary modes vote the room's way. Politics votes its own book: the
        note appended to the motion names the author, so a panellist can tell
        whose win they are being asked to sign."""
        motion = self._motion_re.search(question)
        rival = self._vote_rival_re.search(question)
        if not motion or not rival:
            return True
        pid, author = motion.groups()
        ally = self._vote_ally_re.search(question)
        if author == persona.name or (author, persona.name) in self.owed:
            return True
        # You named your price in the room and nobody met it. Backing it now
        # would teach everyone that the price was never real.
        if persona.name in self.demands.get(pid, []):
            return False
        return bool(ally and author == ally.group(1))
