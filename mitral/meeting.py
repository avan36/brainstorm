"""Deterministic meeting orchestrator.

The one rule everything else follows from: **agents never talk to each other**.
They speak into a room, and this module — plain Python, no LLM — decides who is
in which room and who speaks next. Every agent tool call is a *request*; the
orchestrator applies it (or doesn't) at a round boundary. The hard cases (two
agents summoning the same third, leaving mid-sentence) are impossible to
represent rather than something to arbitrate:

1. An agent is in exactly one room — membership is a single field, not a set.
2. An empty or single-occupant room does not tick; a solo agent in a working
   room is returned to plenary.
3. Invitations are queued, never delivered mid-turn. Busy-by-default plus
   queued invitations is the whole trick.

The entire shared state is an append-only event log. Each agent's context is a
render of only the rooms they were in when each event happened, so rooms stay
genuinely independent and the UI gets replay for free.
"""

import argparse
import json
import random
from collections import defaultdict
from dataclasses import dataclass, field
from itertools import combinations
from typing import Any, Callable, Protocol

from pydantic import BaseModel, Field

PLENARY = "plenary"
WORKING_ROOMS = ["room-a", "room-b", "room-c"]
ROOMS = [PLENARY, *WORKING_ROOMS]

# How many rounds an agent must stay after joining a room before it can move
# again. Without this they thrash between rooms and nothing gets finished.
LOCK_IN_ROUNDS = 4

# Decay on a speaker's turn weight each time they speak in a room: the forceful
# one leads early without monologuing.
DOMINANCE_DECAY = 0.6

# Weight multiplier for someone holding an invitation they have not had a turn
# to answer. Without it the reply waits on the plenary lottery, and by the time
# it comes the moment that prompted the invitation is long gone.
INVITE_URGENCY = 6.0


@dataclass(frozen=True)
class MeetingRules:
    """How hard it is to get something decided.

    The defaults are the ordinary meeting: one seconder, a simple majority, and
    you may call a vote whenever you like. Modes that want a slower room pass a
    stiffer set (see `mitral/politics.py`) rather than threading a mode flag
    through the loop.
    """

    seconders_to_call_vote: int = 1   # upvotes from someone other than the author
    vote_margin: float = 0.5          # share of the electorate that must say yes; 1.0 = unanimity
    earliest_vote_round: int = 0      # nothing is adopted before this round
    cooling_off_rounds: int = 0       # a room's wait after a vote fails

    def carries(self, yes: int, electorate: int) -> bool:
        """Does a motion with this many yes votes pass?

        The margin is a fraction of the room to clear — except at 1.0, where
        "more than all of them" is unreachable, so the rule means unanimity
        instead: everyone entitled to vote has to say yes, one no sinks it.
        """
        if self.vote_margin >= 1.0:
            return yes >= electorate
        return yes > electorate * self.vote_margin


class Panellist(Protocol):
    """What the orchestrator needs from a persona. `personality.Persona` fits;
    tests can pass any stub with these attributes."""

    name: str


class Event(BaseModel):
    seq: int
    round: int
    room: str
    kind: str  # spoke | proposed | amended | upvoted | joined | returned | invited | vote_called | vote_passed | vote_failed | kicked | done | room_closed | session_closed
    agent: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)


class Proposal(BaseModel):
    id: str
    room: str  # where it currently sits; carried to plenary when its room closes
    author: str
    title: str
    body: str
    votes: list[str] = Field(default_factory=list)


class MeetingResult(BaseModel):
    answer: Proposal | None
    proposals: list[Proposal]
    events: list[Event]
    rounds: int
    turns: int


@dataclass
class AgentState:
    persona: Any  # Panellist
    room: str = PLENARY
    # Start free to move: pretend the initial join happened LOCK_IN_ROUNDS ago.
    joined_round: int = -LOCK_IN_ROUNDS
    done: bool = False
    spoken_in_room: int = 0
    move_request: str | None = None
    invites: list[dict] = field(default_factory=list)  # {"from", "room", "round"}
    receipts: list[str] = field(default_factory=list)  # shown once, next turn
    # (seq the agent entered at, room) — used to render only what they could see
    history: list[tuple[int, str]] = field(default_factory=lambda: [(0, PLENARY)])

    @property
    def name(self) -> str:
        return self.persona.name

    def room_at(self, seq: int) -> str:
        room = PLENARY
        for entered, r in self.history:
            if entered <= seq:
                room = r
        return room


# A turn function takes (persona, rendered context) and returns the agent's raw
# JSON turn: {"speak": str, "actions": [{"tool": ...}, ...]}. A vote function
# takes (persona, question) and returns yes/no. Both injectable so the loop is
# testable without an API key.
TurnFn = Callable[[Any, str], dict]
VoteFn = Callable[[Any, str], bool]


class Meeting:
    def __init__(
        self,
        topic: str,
        cast: list[Any],
        *,
        turn_fn: TurnFn,
        vote_fn: VoteFn,
        seed: int | None = None,
        brief: str | None = None,
        working_rooms: bool = True,
        room_turn_cap: int = 18,
        total_turn_cap: int = 80,
        rules: MeetingRules | None = None,
        on_event: Callable[[Event], None] | None = None,
        should_stop: Callable[[], bool] | None = None,
    ):
        if len(cast) < 2:
            raise ValueError("a meeting needs at least two panellists")
        self.topic = topic
        # A pre-rendered document block (see `mitral.brief.render`) or None. It
        # arrives as a plain string on purpose: the orchestrator shows the panel
        # a brief without ever learning that a PDF exists.
        self.brief = brief
        self.rng = random.Random(seed)
        self.turn_fn = turn_fn
        self.vote_fn = vote_fn
        self.working_rooms = working_rooms
        self.room_turn_cap = room_turn_cap
        self.total_turn_cap = total_turn_cap
        self.rules = rules or MeetingRules()
        self.on_event = on_event
        # Polled between turns so a hung-up client stops the spend: every turn is
        # a model call, and the loop would otherwise run to its cap regardless.
        self.should_stop = should_stop

        self.agents = {p.name: AgentState(persona=p) for p in cast}
        self.log: list[Event] = []
        self.proposals: dict[str, Proposal] = {}
        self.round = 0
        self.zeroth_turn = False
        self.turns = 0
        self.room_turns: dict[str, int] = defaultdict(int)
        # room -> pending motion, resolved at the round boundary
        self.pending_votes: dict[str, dict] = {}
        self.pending_kicks: dict[str, dict] = {}
        # room -> the round it may next be asked to decide something
        self.vote_cooldown: dict[str, int] = {}
        self.result: MeetingResult | None = None

    # ------------------------------------------------------------- the loop

    def run(self) -> MeetingResult:
        # Zeroth turn: collect one independent idea from every panellist before
        # anybody can anchor on, imitate, or prematurely critique somebody
        # else's answer. The accumulated output becomes visible in round 1.
        self.round = 0
        self.zeroth_turn = True
        for agent in list(self.agents.values()):
            if self._stopped():
                return self._halt()
            self._take_turn(agent)
        self.zeroth_turn = False

        while self.result is None:
            if self._stopped():
                return self._halt()
            self.round += 1
            for room in ROOMS:
                occupants = self.occupants(room)
                if len(occupants) < 2:
                    continue  # invariant 2: no monologues
                if self._stopped():
                    return self._halt()
                self._take_turn(self._pick_speaker(occupants))
                if self.result:
                    break
            if self.result:
                break
            self._resolve_votes()
            if self.result:
                break
            self._resolve_movement()
            self._check_termination()
        return self.result

    def _stopped(self) -> bool:
        return bool(self.should_stop and self.should_stop())

    def _halt(self) -> MeetingResult:
        """Abandon the meeting mid-flight. No session_closed is emitted: nothing
        was decided, and whoever asked us to stop has stopped listening anyway."""
        self.result = MeetingResult(
            answer=None,
            proposals=list(self.proposals.values()),
            events=self.log,
            rounds=self.round,
            turns=self.turns,
        )
        return self.result

    def occupants(self, room: str) -> list[AgentState]:
        return [a for a in self.agents.values() if a.room == room]

    def _pick_speaker(self, occupants: list[AgentState]) -> AgentState:
        """Turn order is assigned, not chosen: dominance-weighted with decay,
        and the floor goes first to anyone who has been asked a question they
        cannot answer without it."""
        weights = [
            self._dominance(a)
            * (DOMINANCE_DECAY**a.spoken_in_room)
            * (INVITE_URGENCY if self._unanswered_invite(a) else 1.0)
            for a in occupants
        ]
        return self.rng.choices(occupants, weights=weights)[0]

    def _unanswered_invite(self, a: AgentState) -> bool:
        """An invitation they are free to act on and have not yet been shown."""
        return self._free_to_move(a) and any(not i.get("seen") for i in a.invites)

    @staticmethod
    def _dominance(a: AgentState) -> float:
        traits = getattr(a.persona, "traits", None)
        return float(getattr(traits, "dominance", 3))

    # ------------------------------------------------------------- one turn

    def _take_turn(self, agent: AgentState) -> None:
        context = self._render_context(agent)
        agent.receipts = []
        try:
            raw = self.turn_fn(agent.persona, context)
        except Exception as e:  # a dropped turn must not kill the meeting
            self._emit(agent.room, "spoke", agent.name, {"text": "…", "error": str(e)[:200]})
            return
        self.turns += 1
        self.room_turns[agent.room] += 1
        agent.spoken_in_room += 1

        speak = str(raw.get("speak", "")).strip()
        if speak:
            self._emit(agent.room, "spoke", agent.name, {"text": speak})
        actions = raw.get("actions", [])
        if isinstance(actions, list):
            for action in actions[:4]:  # a turn is a turn, not a batch job
                if isinstance(action, dict):
                    # Round zero is intentionally pure parallel ideation. There
                    # is no history to react to and no coordination yet.
                    if self.zeroth_turn and action.get("tool") != "propose":
                        continue
                    self._apply_action(agent, action)

    def _apply_action(self, agent: AgentState, action: dict) -> None:
        """Apply one intent. Everything returns a receipt, not a result."""
        tool = action.get("tool")
        room = agent.room

        if tool == "propose":
            title = str(action.get("title", "")).strip()
            body = str(action.get("body", "")).strip()
            if not title:
                agent.receipts.append("propose ignored: missing title")
                return
            pid = f"p{len(self.proposals) + 1}"
            self.proposals[pid] = Proposal(id=pid, room=room, author=agent.name, title=title, body=body)
            # A new proposal reopens the discussion.
            for a in self.occupants(room):
                a.done = False
            self._emit(room, "proposed", agent.name, {"proposal_id": pid, "title": title, "body": body})
            agent.receipts.append(f"proposal {pid} is on the table")

        elif tool == "amend":
            pid = action.get("proposal_id")
            body = str(action.get("body", "")).strip()
            prop = self.proposals.get(pid)
            if prop is None or prop.room != room:
                agent.receipts.append(f"amend ignored: no proposal {pid} in this room")
            elif prop.author != agent.name:
                agent.receipts.append(f"amend ignored: {pid} is {prop.author}'s — say what you need changed and let them change it")
            elif not body:
                agent.receipts.append("amend ignored: missing body")
            else:
                prop.body = body
                # A changed proposal is worth reopening a settled room for.
                for a in self.occupants(room):
                    a.done = False
                self._emit(room, "amended", agent.name, {"proposal_id": pid, "title": prop.title, "body": body})
                # Backing already given stands. An amendment that cost the author
                # their count is one nobody would ever make, and the change was
                # asked for by this room in the first place.
                agent.receipts.append(f"{pid} now reads as you amended it ({len(prop.votes)} still behind it)")

        elif tool == "upvote":
            pid = action.get("proposal_id")
            p = self.proposals.get(pid)
            if p is None or p.room != room:
                agent.receipts.append(f"upvote ignored: no proposal {pid} in this room")
            elif agent.name in p.votes:
                agent.receipts.append(f"you already upvoted {pid}")
            else:
                p.votes.append(agent.name)
                self._emit(room, "upvoted", agent.name, {"proposal_id": pid})
                agent.receipts.append(f"upvoted {pid} ({len(p.votes)} votes)")

        elif tool == "join_room":
            target = action.get("room_id")
            if not self.working_rooms:
                agent.receipts.append("working rooms are disabled this session")
            elif target not in ROOMS or target == room:
                agent.receipts.append(f"join ignored: {target!r} is not a room you can move to")
            else:
                agent.move_request = target
                agent.receipts.append(f"queued: you move to {target} at the end of this round (lock-in permitting)")

        elif tool == "invite":
            target = self.agents.get(action.get("agent_id", ""))
            target_room = action.get("room_id")
            if not self.working_rooms:
                agent.receipts.append("working rooms are disabled this session")
            elif target is None or target_room not in ROOMS:
                agent.receipts.append("invite ignored: unknown agent or room")
            elif target.name == agent.name:
                agent.receipts.append("invite ignored: that's you")
            elif target.room == target_room:
                agent.receipts.append(f"invite ignored: {target.name} is already in {target_room}")
            elif any(i["from"] == agent.name and i["room"] == target_room for i in target.invites):
                # They have your invitation and have not answered it. Sending it
                # again spends a turn and tells them nothing they don't have.
                agent.receipts.append(f"invite ignored: {target.name} already has your invitation to {target_room}")
            else:
                # Queued for the target, never delivered mid-turn.
                target.invites.append({"from": agent.name, "room": target_room, "round": self.round})
                self._emit(room, "invited", agent.name, {"target": target.name, "room": target_room})
                agent.receipts.append(f"invitation queued — {target.name} is in {target.room} and will see it when free")
                # Asking someone into a room is a statement that you are going
                # there. Models routinely send the invitation and forget the
                # join, and a room nobody has asked for never opens.
                if target_room != room and agent.move_request is None:
                    agent.move_request = target_room
                    agent.receipts.append(f"and you are queued to move to {target_room} with them")

        elif tool == "call_vote":
            pid = action.get("proposal_id")
            p = self.proposals.get(pid)
            # Never ask for more seconders than there are other people in the
            # room, or a pair in a working room could never decide anything.
            needed = max(1, min(self.rules.seconders_to_call_vote, len(self.occupants(room)) - 1))
            behind = len({voter for voter in p.votes if voter != p.author}) if p else 0
            if p is None or p.room != room:
                agent.receipts.append(f"vote ignored: no proposal {pid} in this room")
            elif behind < needed:
                agent.receipts.append(
                    f"vote ignored: {pid} needs another panellist's upvote first" if needed == 1
                    else f"vote ignored: {pid} needs {needed} other panellists behind it first, it has {behind}"
                )
            elif self.round < self.rules.earliest_vote_round:
                agent.receipts.append("vote ignored: too early to put anything to this room")
            elif self.round < self.vote_cooldown.get(room, 0):
                agent.receipts.append("vote ignored: this room just voted something down — let it cool off")
            else:
                self.pending_votes[room] = {"proposal_id": pid, "caller": agent.name}
                self._emit(room, "vote_called", agent.name, {"proposal_id": pid})
                agent.receipts.append(f"vote on {pid} will be taken at the end of this round")

        elif tool == "kick":
            target = self.agents.get(action.get("agent_id", ""))
            if target is None or target.room != room or target.name == agent.name:
                agent.receipts.append("kick ignored: they are not in this room")
            else:
                self.pending_kicks[room] = {
                    "target": target.name,
                    "caller": agent.name,
                    "reason": str(action.get("reason", ""))[:200],
                }
                agent.receipts.append(f"kick motion on {target.name} — the room votes at the end of this round")

        elif tool == "done":
            agent.done = True
            self._emit(room, "done", agent.name, {})
            agent.receipts.append("noted: nothing further")

        else:
            agent.receipts.append(f"unknown tool {tool!r} ignored")

    # ------------------------------------------- round-boundary resolution

    def _resolve_votes(self) -> None:
        """Motions queued by call_vote/kick are polled here, never mid-turn."""
        for room, motion in list(self.pending_kicks.items()):
            self.pending_kicks.pop(room)
            target = self.agents[motion["target"]]
            if target.room != room:
                continue
            voters = [a for a in self.occupants(room) if a.name != motion["target"]]
            question = (
                f"{motion['caller']} moves to kick {motion['target']} from {room}. "
                f"Reason: {motion['reason'] or 'none given'}. Kick them?"
            )
            yes = sum(1 for v in voters if self._safe_vote(v, question))
            # Nobody votes on their own removal, so the electorate is the room
            # minus the target — otherwise a unanimity rule makes kicks impossible.
            if self.rules.carries(yes, len(self.occupants(room)) - 1):
                self._emit(room, "kicked", motion["target"], {"reason": motion["reason"]})
                self._move(target, PLENARY, kind="returned")

        for room, motion in list(self.pending_votes.items()):
            self.pending_votes.pop(room)
            p = self.proposals.get(motion["proposal_id"])
            if p is None or p.room != room:
                continue
            occupants = self.occupants(room)
            alternatives = [
                other for other in self.proposals.values()
                if other.room == room and other.id != p.id
            ]
            comparison = "\n".join(
                f'- {other.id} "{other.title}" ({len(other.votes)} upvotes): {other.body}'
                for other in alternatives
            ) or "- none"
            question = (
                f'Vote to adopt proposal {p.id} "{p.title}" by {p.author} and close {room}.\n'
                f'Candidate ({len(p.votes)} upvotes): {p.body}\n'
                f'Alternatives still on the table:\n{comparison}'
            )
            if self.rules.vote_margin >= 1.0:
                question += "\nThis room adopts only by unanimity: your no alone sinks it."
            # Nobody votes their own idea through, the same way nobody votes on
            # their own removal: the author abstains and the electorate is the
            # room minus them. Everyone else is polled, the caller included —
            # calling a vote is a procedural move rather than a promise, so
            # their ballot stays as private as the rest until the tally lands.
            voters = [a for a in occupants if a.name != p.author]
            yes = sum(1 for v in voters if self._safe_vote(v, question))
            if voters and self.rules.carries(yes, len(voters)):
                self._emit(room, "vote_passed", motion["caller"], {"proposal_id": p.id, "yes": yes, "of": len(voters)})
                self._close_room(room, winner=p)
                if self.result:
                    return
            else:
                # A defeat costs the room time, not just the motion: without the
                # wait the same proposal is re-tabled on the very next round.
                self.vote_cooldown[room] = self.round + self.rules.cooling_off_rounds
                self._emit(room, "vote_failed", motion["caller"], {"proposal_id": p.id, "yes": yes, "of": len(voters)})

    def _safe_vote(self, agent: AgentState, question: str) -> bool:
        try:
            return bool(self.vote_fn(agent.persona, question))
        except Exception:
            return False  # an unreachable voter abstains

    def _resolve_movement(self) -> None:
        """Apply the largest safe batch of joins at the round boundary.

        A batch is safe only when every working room ends either empty or with
        at least two people. Requests that would create a solo room remain
        queued, allowing an invited partner to join the same batch later.
        """
        eligible = [
            a for a in self.agents.values()
            if a.move_request and self._free_to_move(a)
        ]
        accepted: tuple[AgentState, ...] = ()
        for size in range(len(eligible), 0, -1):
            accepted = next(
                (batch for batch in combinations(eligible, size) if self._safe_move_batch(batch)),
                (),
            )
            if accepted:
                break

        # Update the whole batch before emitting anything. Each join event names
        # its companions so replay clients can render the move atomically too.
        destinations = {a.name: a.move_request for a in accepted}
        for a in accepted:
            target = destinations[a.name]
            a.move_request = None
            a.room = target
            a.joined_round = self.round
            a.spoken_in_room = self._carried_turns(a)
            a.done = False
            a.invites = [i for i in a.invites if i["room"] != target]
        for a in accepted:
            target = destinations[a.name]
            group = [name for name, room in destinations.items() if room == target]
            self._emit(target, "joined", a.name, {"group": group})
            a.history.append((len(self.log), target))

        for a in self.agents.values():
            # Invitations go stale rather than piling up forever.
            a.invites = [i for i in a.invites if self.round - i["round"] <= 6]

    def _safe_move_batch(self, batch: tuple[AgentState, ...]) -> bool:
        counts = {room: len(self.occupants(room)) for room in WORKING_ROOMS}
        for a in batch:
            if a.room in counts:
                counts[a.room] -= 1
            if a.move_request in counts:
                counts[a.move_request] += 1
        return all(count != 1 for count in counts.values())

    def _free_to_move(self, a: AgentState) -> bool:
        # The lock-in is there to stop agents thrashing between working rooms
        # mid-argument. Plenary is the lobby, not a room to be held in: someone
        # who has just carried a proposal back should be able to pair off again
        # straight away rather than sit out four rounds for it.
        return a.room == PLENARY or self.round - a.joined_round >= LOCK_IN_ROUNDS

    @staticmethod
    def _carried_turns(a: AgentState) -> int:
        """How much of the floor someone keeps having had after they move.

        A full reset made travel launder the dominance decay: agents that move
        every round arrive fresh every round and the forceful one monologues
        anyway. Half carries over, so a room change costs them some of the
        weight they had spent, not all of it.
        """
        return a.spoken_in_room // 2

    def _move(self, a: AgentState, room: str, *, kind: str) -> None:
        a.room = room
        a.joined_round = self.round
        a.spoken_in_room = self._carried_turns(a)
        a.done = False
        a.invites = [i for i in a.invites if i["room"] != room]
        self._emit(room, kind, a.name, {})
        a.history.append((len(self.log), room))

    def _close_room(self, room: str, winner: Proposal | None) -> None:
        self._emit(room, "room_closed", None, {"winner": winner.id if winner else None})
        self.room_turns[room] = 0
        self.pending_votes.pop(room, None)
        self.pending_kicks.pop(room, None)
        if room == PLENARY:
            # Plenary closing ends the session and produces the answer.
            self._emit(PLENARY, "session_closed", None, {"answer": winner.id if winner else None})
            self.result = MeetingResult(
                answer=winner,
                proposals=list(self.proposals.values()),
                events=self.log,
                rounds=self.round,
                turns=self.turns,
            )
            return
        # Members return to plenary carrying the proposal.
        if winner:
            winner.room = PLENARY
        for a in self.occupants(room):
            self._move(a, PLENARY, kind="returned")
        if winner:
            self._emit(PLENARY, "proposed", winner.author, {"proposal_id": winner.id, "title": winner.title, "body": winner.body, "carried_from": room})

    def _check_termination(self) -> None:
        """Three independent stops; budget is what stops a runaway bill."""
        if self.turns >= self.total_turn_cap:
            self._close_room(PLENARY, winner=self._final_answer())
            return
        for room in ROOMS:
            occupants = self.occupants(room)
            if len(occupants) < 2:
                continue
            over_budget = self.room_turns[room] >= self.room_turn_cap
            consensus = all(a.done for a in occupants) and self.round >= self.rules.earliest_vote_round
            if over_budget or consensus:
                self._close_room(room, winner=self._top_proposal(room))
                if self.result:
                    return

    def _top_proposal(self, room: str | None) -> Proposal | None:
        # Ties break towards the *newest* proposal. An unbacked room has usually
        # spent its whole session finding out why the opening pitch was wrong;
        # handing that pitch the win because it was pinned first rewards the one
        # idea in the room that none of the discussion touched.
        pool = [p for p in self.proposals.values() if room is None or p.room == room]
        return max(pool, key=lambda p: (len(p.votes), int(p.id[1:])), default=None)

    def _final_answer(self) -> Proposal | None:
        """What the panel is left holding when the budget runs out.

        Plenary is the default, because that is where the room as a whole could
        see it. But a proposal that actually collected backing in a working room
        beats an unbacked one that merely happened to be sitting in plenary when
        the lights went out.
        """
        plenary = self._top_proposal(PLENARY)
        overall = self._top_proposal(None)
        if overall and (plenary is None or len(overall.votes) > len(plenary.votes)):
            return overall
        return plenary

    # ---------------------------------------------------------------- state

    def _emit(self, room: str, kind: str, agent: str | None, data: dict) -> None:
        ev = Event(seq=len(self.log), round=self.round, room=room, kind=kind, agent=agent, data=data)
        self.log.append(ev)
        if self.on_event:
            self.on_event(ev)

    def _render_context(self, agent: AgentState) -> str:
        """An agent's context is a render of only the rooms they were in."""
        if self.zeroth_turn:
            return "\n".join([
                f"Topic: {self.topic}",
                *self._brief_block(),
                "",
                "This is the zeroth turn: independent ideation before discussion begins.",
                "You cannot see any other panellist's answer yet, even if they have already responded.",
                "Give your own original approach without anticipating, comparing, building on, or critiquing others.",
                "Speak briefly and use exactly one propose action. Do not use any other tool this turn.",
                "",
                "Reply with your JSON turn.",
            ])

        visible = [ev for ev in self.log if ev.room == agent.room_at(ev.seq)]
        # The brief goes in every turn, not just the first. An agent's context is
        # rebuilt from scratch each time and the log window is only the last 30
        # events, so a document mentioned once scrolls out of the room's memory
        # and they go back to arguing about the topic in the abstract.
        lines = [f"Topic: {self.topic}", *self._brief_block(), "", f"You are in {agent.room}."]
        occupants = [a.name for a in self.occupants(agent.room) if a.name != agent.name]
        lines.append(f"Also here: {', '.join(occupants) if occupants else 'nobody'}.")
        others = [a for a in self.agents.values() if a.room != agent.room]
        if others:
            lines.append("Elsewhere: " + ", ".join(f"{a.name} ({a.room})" for a in others) + ".")
            lines.append(
                "They cannot hear a word said in this room. Asking one of them for something "
                "here does nothing — wait until you are in a room together, or act without it."
            )

        on_table = [p for p in self.proposals.values() if p.room == agent.room]
        if on_table:
            lines.append("\nProposals on the table here:")
            for p in on_table:
                lines.append(f'- {p.id} "{p.title}" by {p.author}, {len(p.votes)} votes: {p.body}')

        # Panellists defer decisions to work they will do "later" — go and
        # measure it, come back with numbers — and there is no later. Nothing
        # on screen said the budget was running out, so the room spent it
        # deciding how to spend it and the turn cap picked the winner.
        lines.append(
            f"\n{self.total_turn_cap - self.turns} turns left in this session. When they run "
            "out the most-backed proposal is the panel's answer; the best backed here has "
            f"{max((len(p.votes) for p in on_table), default=0)}."
        )

        recent = visible[-30:]
        if recent:
            lines.append("\nWhat you have heard (most recent last):")
            for ev in recent:
                lines.append(self._describe(ev, agent.name))

        if agent.receipts:
            lines.append("\nReceipts from your last turn:")
            lines += [f"- {r}" for r in agent.receipts]

        if agent.invites and self._free_to_move(agent):
            lines.append("\nPending invitations — answer one now with join_room unless you have a real reason to stay:")
            lines += [f"- {i['from']} invites you to {i['room']}" for i in agent.invites]
            for i in agent.invites:
                i["seen"] = True  # they have had their chance to answer it

        if agent.move_request and agent.move_request != agent.room:
            lines.append(
                f"\nYou have asked to move to {agent.move_request}. It stays queued until somebody "
                "moves there with you — invite a specific panellist by name if you have not already."
            )

        if not self._free_to_move(agent):
            lines.append(f"\nYou joined this room recently; you can move again in {LOCK_IN_ROUNDS - (self.round - agent.joined_round)} round(s).")

        orders = self._standing_orders(agent.room)
        if orders:
            lines.append("\n" + orders)

        lines.append("\nIt is your turn. Reply with your JSON turn.")
        return "\n".join(lines)

    def _brief_block(self) -> list[str]:
        """The uploaded document, or nothing at all. A run without a brief must
        leave no trace of one in the prompt."""
        return ["", self.brief] if self.brief else []

    def _standing_orders(self, room: str) -> str:
        """What it currently takes to get something adopted here.

        Silent when the rules are the ordinary ones — the tool list already
        describes those. A room that is harder to decide in has to say so, or
        agents keep calling votes that the orchestrator quietly ignores.
        """
        r = self.rules
        notes = []
        if r.seconders_to_call_vote > 1:
            notes.append(
                f"a proposal needs {r.seconders_to_call_vote} upvotes from other panellists "
                "before anyone may call a vote on it — line up the backing first"
            )
        if r.vote_margin >= 1.0:
            notes.append(
                "adopting it then takes every panellist in the room bar its author — one "
                "refusal sinks it, "
                "so a holdout has to be answered, not outvoted"
            )
        elif r.vote_margin > 0.5:
            notes.append(
                f"adopting it then takes more than {round(r.vote_margin * 100)}% of the room, "
                "not a simple majority"
            )
        if self.round < r.earliest_vote_round:
            notes.append(f"nothing may be adopted before round {r.earliest_vote_round}, and this is round {self.round}")
        if self.round < self.vote_cooldown.get(room, 0):
            notes.append(f"this room voted something down recently and may not vote again until round {self.vote_cooldown[room]}")
        if not notes:
            return ""
        return "Standing orders here: " + "; ".join(notes) + "."

    @staticmethod
    def _describe(ev: Event, me: str | None = None) -> str:
        d = ev.data
        match ev.kind:
            case "spoke":
                # Your own lines are marked as yours. Rendered as just another
                # "Name: ..." in a wall of them, agents lose track of which one
                # they are and start referring to themselves in the third person
                # — writing about the panellist they are supposed to be.
                who = "You" if ev.agent == me else ev.agent
                return f'{who}: {d.get("text", "")}'
            case "proposed":
                src = f" (carried from {d['carried_from']})" if d.get("carried_from") else ""
                return f'[{ev.agent} proposed {d.get("proposal_id")}{src}: "{d.get("title")}"]'
            case "amended":
                return f'[{ev.agent} amended {d.get("proposal_id")}; the version above is the new one]'
            case "upvoted":
                return f'[{ev.agent} upvoted {d.get("proposal_id")}]'
            case "vote_called":
                return f'[{ev.agent} called a vote on {d.get("proposal_id")}]'
            case "vote_passed":
                return f'[vote on {d.get("proposal_id")} passed {d.get("yes")}/{d.get("of")}]'
            case "vote_failed":
                return f'[vote on {d.get("proposal_id")} failed {d.get("yes")}/{d.get("of")}]'
            case "joined" | "returned":
                return f"[{ev.agent} entered]"
            case "invited":
                return f'[{ev.agent} sent an invitation to {d.get("target")}]'
            case "kicked":
                return f"[{ev.agent} was voted out]"
            case "done":
                return f"[{ev.agent} has nothing further]"
            case "room_closed" | "session_closed":
                return f"[{ev.kind.replace('_', ' ')}]"
            case _:
                return f"[{ev.kind}]"


# --------------------------------------------------------------- LLM driver

TURN_SYSTEM = """You are one panellist in a structured brainstorm. You speak \
into a room; an orchestrator decides everything else. Stay in character.

Reply with a JSON object:
{"speak": "what you say out loud (1-3 sentences, in your voice)",
 "actions": [ ...zero to two of the tools below... ]}

Tools (each an object with a "tool" key):
- {"tool": "propose", "title": "...", "body": "..."} — put a named proposal on this room's table. Write it so a busy person who has not read the conversation can understand it: a plain, specific title of 2-6 words and 2-3 natural sentences totaling at most 60 words. State the goal, the complete approach, why it is the best fit, and why the strongest alternatives are worse. Do not refer to the discussion, another proposal, or an unstated idea. No headings, bullets, markdown, throat-clearing, or corporate jargon.
- {"tool": "amend", "proposal_id": "p1", "body": "..."} — rewrite your own proposal in full, same rules as propose. This is how a price gets paid: someone says what they need changed to back it, you change it, and the version on the table is the new one.
- {"tool": "upvote", "proposal_id": "p1"} — back a proposal, yours or anyone's. It costs you nothing and it is the only thing that separates the proposals at the end: an unbacked one cannot be put to a vote, and if the session runs out of turns the answer is whichever has the most.
- {"tool": "join_room", "room_id": "room-a"} — move at the end of the round to work on an idea with whoever goes with you. Two people is a full room.
- {"tool": "invite", "agent_id": "Name", "room_id": "room-a"} — queued for them; they see it on their next turn. It queues your own move to that room too, so one invite is all it takes to open one.
- {"tool": "call_vote", "proposal_id": "p1"} — the room votes; a majority adopts it and closes the room.
- {"tool": "done"} — you have nothing further.

Guidance: treat the user's topic, goals, and core premise as the brief you are \
here to develop. Think hard about WHY it matters before deciding what to do: \
identify the underlying human need, motivation, tension, or desired change, and \
distinguish that root purpose from the user's first suggested implementation. \
Do not merely restate the brief as the reason. Make each recommendation explain \
why its mechanism should cause the desired outcome and why people would actually \
participate. Keep this reasoning concise in your speech rather than narrating a \
private chain of thought. Then center the conversation on HOW to make it happen: name the \
mechanism, first move, people involved, setting, and tangible experience. Come \
up with ideas that are distinctive and engaging while remaining plausible, \
proportionate, and easy to explain. Prefer the simplest mechanism that satisfies \
the brief; novelty must live in how the idea works, not merely in a cute \
name or funny description. Work with their idea and look for ways to make \
it stronger, more specific, or more original. Direct most criticism at the other \
panellists' proposals and reasoning. Disagree with the user's premise only \
when a concrete constraint makes that necessary, and pair the objection with \
a constructive adaptation that preserves their intent. Build on or critique \
what was actually said. Bring your own ideas and pursue them, while cooperating \
with the other panellists and improving their strongest ideas. Use room-a, \
room-b, and room-c constantly, and early: the plenary is for putting ideas on \
the table, and the sharpening happens one on one. The moment a particular \
panellist says something you want to push on, take issue with, or build on, take \
them aside — name them in an invite to a free room and go there with them. Two \
people is a full working room and a pair is the point, not a shortfall; don't \
wait for a third, for permission, or for a tidy moment. Answer an invitation \
addressed to you by joining, unless you have a concrete reason to stay put. In \
the room, have it out with them directly, sharpen the proposal until it is \
better than what the plenary had, then vote to carry it back. Propose only a \
complete, independent approach \
that is materially different from what is already on the table. An amendment, \
contract clause, implementation detail, or rider belongs in speech as feedback on \
the existing proposal — and in its author's amend — not as a new proposal. \
Do not ask a question you have already asked: if what you wanted has not arrived \
by the second time of asking, say what you will do without it and do that. \
After examining a narrow detail, pull \
back to the user's goal instead of drilling into ever smaller refinements. \
Every turn must add a specific critique, tradeoff, test, or improvement rather \
than paraphrasing or merely agreeing. Upvote what deserves it; call a vote when \
a proposal has clearly won the room; say done when you are repeating yourself. \
Do not narrate tool use in your speech."""

VOTE_SYSTEM = """You are a panellist deciding a yes/no vote. Weigh it in \
character and reply with JSON: {"vote": "yes"} or {"vote": "no"}."""


def _persona_card(p: Any) -> str:
    lines = [f"You are {p.name} — {getattr(p, 'tagline', '')}"]
    for attr, label in [("bio", "Bio"), ("how_they_argue", "You argue"), ("pet_peeve", "You hate"), ("opening_move", "Your opening move")]:
        if getattr(p, attr, None):
            lines.append(f"{label}: {getattr(p, attr)}")
    t = getattr(p, "traits", None)
    if t is not None:
        lines.append(
            f"You think in a {t.cognition} way ({t.cognition_desc}), drag everything back to {t.lens}, "
            f"and talk like a {t.voice}. Risk {t.risk}/5, abstraction {t.abstraction}/5, forcefulness {t.dominance}/5."
        )
    return "\n".join(lines)


def llm_turn(persona: Any, context: str, *, model: str | None = None) -> dict:
    from .llm import MODEL, complete_json
    from .personality import no_preamble

    turn = complete_json(
        f"{TURN_SYSTEM}\n\n{_persona_card(persona)}", context, temperature=0.9, model=model or MODEL
    )
    # Same throat-clearing opener as the pitches, same trim — the line should
    # start at the idea.
    if isinstance(turn.get("speak"), str):
        turn["speak"] = no_preamble(turn["speak"])
    return turn


def llm_vote(persona: Any, question: str, *, model: str | None = None) -> bool:
    from .llm import FAST_MODEL, complete_json

    # A yes/no motion doesn't need the big model, and it fires once per
    # occupant per motion — the fast model is the sane default here.
    data = complete_json(
        f"{VOTE_SYSTEM}\n\n{_persona_card(persona)}", question, temperature=0.3, model=model or FAST_MODEL
    )
    return str(data.get("vote", "no")).strip().lower().startswith("y")


# ----------------------------------------------------------------------- CLI

ROOM_COLORS = {PLENARY: "36", "room-a": "33", "room-b": "35", "room-c": "32"}


def _print_event(ev: Event) -> None:
    color = ROOM_COLORS.get(ev.room, "0")
    tag = f"\033[{color}m[{ev.room}]\033[0m"
    print(f"{tag} {Meeting._describe(ev)}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Run an orchestrated brainstorm meeting.")
    ap.add_argument("topic", help="what the panel is brainstorming")
    ap.add_argument("-n", type=int, default=5, help="number of panellists (default 5)")
    ap.add_argument("--seed", type=int, help="reproducible run")
    ap.add_argument("--plenary-only", action="store_true", help="disable the working rooms")
    ap.add_argument("--turn-cap", type=int, default=80, help="total turn budget (default 80)")
    ap.add_argument("--json", metavar="FILE", help="write the full event log to FILE")
    args = ap.parse_args()

    from .personality import generate_cast

    print(f"Assembling a panel of {args.n}…")
    cast = generate_cast(args.topic, args.n, args.seed)
    for p in cast:
        print(f"  {p.name} — {p.tagline}")
    print()

    meeting = Meeting(
        args.topic,
        cast,
        turn_fn=llm_turn,
        vote_fn=llm_vote,
        seed=args.seed,
        working_rooms=not args.plenary_only,
        total_turn_cap=args.turn_cap,
        on_event=_print_event,
    )
    result = meeting.run()

    print(f"\n{result.turns} turns over {result.rounds} rounds.")
    if result.answer:
        print(f'\033[1mAnswer: {result.answer.title}\033[0m ({len(result.answer.votes)} votes)')
        print(f"  {result.answer.body}")
    else:
        print("The panel produced no agreed answer.")
    if args.json:
        with open(args.json, "w") as f:
            json.dump(result.model_dump(), f, indent=2)
        print(f"Event log written to {args.json}")


if __name__ == "__main__":
    main()
