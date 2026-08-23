import unittest
from types import SimpleNamespace

from mitral.meeting import PLENARY, Meeting, MeetingRules
from mitral.politics import POLITICS, RULES, relations, tune


def persona(name):
    return SimpleNamespace(name=name)


CAST = [persona("Builder"), persona("Skeptic"), persona("Operator")]


def meeting(rules=None, turn_fn=lambda _p, _c: {}, vote_fn=lambda _p, _q: True):
    return Meeting(
        "a night coffee shop", CAST,
        turn_fn=turn_fn, vote_fn=vote_fn, working_rooms=False, rules=rules,
    )


class SlowerDecisionTests(unittest.TestCase):
    """A politics room has to build a decision, not just call for one."""

    def table(self, m):
        builder = m.agents["Builder"]
        m._apply_action(builder, {"tool": "propose", "title": "Run the numbers", "body": "Model one shift."})
        return builder

    def test_an_author_cannot_call_a_vote_on_their_own_say_so(self):
        # The bloc is no longer the gate here — the margin is — but a proposal
        # nobody else has touched still cannot be put to the room.
        m = meeting(RULES)
        m.round = RULES.earliest_vote_round
        builder = self.table(m)

        m._apply_action(builder, {"tool": "call_vote", "proposal_id": "p1"})

        self.assertNotIn(PLENARY, m.pending_votes)
        self.assertIn("upvote", builder.receipts[-1])

    def test_a_bloc_can_call_a_vote(self):
        m = meeting(RULES)
        m.round = RULES.earliest_vote_round
        builder = self.table(m)
        m._apply_action(m.agents["Skeptic"], {"tool": "upvote", "proposal_id": "p1"})
        m._apply_action(m.agents["Operator"], {"tool": "upvote", "proposal_id": "p1"})

        m._apply_action(builder, {"tool": "call_vote", "proposal_id": "p1"})

        self.assertIn(PLENARY, m.pending_votes)

    def test_nothing_is_adopted_in_the_opening_rounds(self):
        m = meeting(RULES)
        m.round = RULES.earliest_vote_round - 1
        builder = self.table(m)
        m._apply_action(m.agents["Skeptic"], {"tool": "upvote", "proposal_id": "p1"})
        m._apply_action(m.agents["Operator"], {"tool": "upvote", "proposal_id": "p1"})

        m._apply_action(builder, {"tool": "call_vote", "proposal_id": "p1"})

        self.assertNotIn(PLENARY, m.pending_votes)
        self.assertIn("too early", builder.receipts[-1])

    def test_a_defeat_costs_the_room_rounds(self):
        m = meeting(RULES, vote_fn=lambda _p, _q: False)
        m.round = RULES.earliest_vote_round
        builder = self.table(m)
        m._apply_action(m.agents["Skeptic"], {"tool": "upvote", "proposal_id": "p1"})
        m._apply_action(m.agents["Operator"], {"tool": "upvote", "proposal_id": "p1"})
        m._apply_action(builder, {"tool": "call_vote", "proposal_id": "p1"})

        m._resolve_votes()  # one yes (the caller) out of three — fails
        m._apply_action(builder, {"tool": "call_vote", "proposal_id": "p1"})

        self.assertNotIn(PLENARY, m.pending_votes)
        self.assertIn("cool off", builder.receipts[-1])

    def four(self, vote_fn):
        m = Meeting(
            "a night coffee shop", [*CAST, persona("Chair")],
            turn_fn=lambda _p, _c: {}, vote_fn=vote_fn, working_rooms=False, rules=RULES,
        )
        m.round = RULES.earliest_vote_round
        builder = self.table(m)
        m._apply_action(m.agents["Skeptic"], {"tool": "upvote", "proposal_id": "p1"})
        m._apply_action(m.agents["Operator"], {"tool": "upvote", "proposal_id": "p1"})
        m._apply_action(builder, {"tool": "call_vote", "proposal_id": "p1"})
        m._resolve_votes()
        return m

    def test_a_lone_holdout_no_longer_sinks_it(self):
        # Two of the three entitled to vote said yes — the Builder authored it
        # and so is not one of them. Under the unanimity this mode used to ask
        # for, the Chair alone killed it; two thirds is a bar a room can clear.
        m = self.four(lambda p, _q: p.name in ("Skeptic", "Operator"))

        self.assertIsNotNone(m.result)
        self.assertEqual("p1", m.result.answer.id)

    def test_one_backer_out_of_three_is_not_enough(self):
        m = self.four(lambda p, _q: p.name == "Skeptic")

        self.assertIsNone(m.result)
        self.assertEqual("vote_failed", [e.kind for e in m.log][-1])


    def test_one_refusal_sinks_it(self):
        # Everyone but the Operator is for it. In this room that is a defeat.
        m = meeting(RULES, vote_fn=lambda p, _q: p.name != "Operator")
        m.round = RULES.earliest_vote_round
        builder = self.table(m)
        m._apply_action(m.agents["Skeptic"], {"tool": "upvote", "proposal_id": "p1"})
        m._apply_action(m.agents["Operator"], {"tool": "upvote", "proposal_id": "p1"})
        m._apply_action(builder, {"tool": "call_vote", "proposal_id": "p1"})

        m._resolve_votes()

        self.assertIsNone(m.result)
        self.assertEqual("vote_failed", m.log[-1].kind)

    def test_the_whole_room_adopts(self):
        m = meeting(RULES)
        m.round = RULES.earliest_vote_round
        builder = self.table(m)
        m._apply_action(m.agents["Skeptic"], {"tool": "upvote", "proposal_id": "p1"})
        m._apply_action(m.agents["Operator"], {"tool": "upvote", "proposal_id": "p1"})
        m._apply_action(builder, {"tool": "call_vote", "proposal_id": "p1"})

        m._resolve_votes()

        self.assertIsNotNone(m.result)
        self.assertEqual("p1", m.result.answer.id)


class ContainmentTests(unittest.TestCase):
    """Politics must not leak into anybody else's meeting."""

    def test_default_rules_are_the_ordinary_meeting(self):
        m = meeting()
        self.assertEqual(m.rules, MeetingRules())
        self.assertEqual("", m._standing_orders(PLENARY))

    def test_tune_leaves_other_modes_alone(self):
        args = {"turn_fn": "t", "vote_fn": "v", "total_turn_cap": 90, "room_turn_cap": 20}
        for mode in ("grounded", "wild"):
            self.assertEqual(tune(mode, CAST, 1, dict(args)), args)

    def test_tune_stretches_the_budget_and_swaps_the_rules(self):
        args = {"turn_fn": lambda _p, _c: {}, "vote_fn": "v", "total_turn_cap": 90, "room_turn_cap": 20}
        tuned = tune(POLITICS, CAST, 1, dict(args))
        self.assertEqual(tuned["rules"], RULES)
        self.assertGreater(tuned["total_turn_cap"], args["total_turn_cap"])
        self.assertIsNot(tuned["turn_fn"], args["turn_fn"])

    def test_a_stiff_room_says_so_in_the_context(self):
        m = meeting(RULES)
        m.round = 1
        orders = m._standing_orders(PLENARY)
        self.assertIn("66%", orders)
        self.assertIn("not a simple majority", orders)
        self.assertIn("before round 3", orders)


class PrivateNoteTests(unittest.TestCase):
    def contexts(self):
        seen = []
        args = tune(POLITICS, CAST, 5, {
            "turn_fn": lambda p, c: seen.append((p.name, c)) or {"speak": "…"},
            "vote_fn": lambda _p, _q: False,
            "working_rooms": False, "total_turn_cap": 5, "room_turn_cap": 5,
        })
        Meeting("a night coffee shop", CAST, **args).run()
        return seen

    def test_everyone_gets_a_rival_and_an_ally(self):
        rel = relations(CAST, 5)
        for name, r in rel.items():
            self.assertNotEqual(r["rival"], name)
            self.assertNotEqual(r["ally"], name)
            self.assertNotEqual(r["rival"], r["ally"])
            self.assertTrue(r["agenda"])
        # Everybody is somebody's problem.
        self.assertEqual(len({r["rival"] for r in rel.values()}), len(CAST))

    def test_each_note_carries_only_that_persons_business(self):
        rel = relations(CAST, 5)
        notes = 0
        for name, context in self.contexts():
            if "private note" not in context:
                continue
            notes += 1
            note = context.split("--- private note, for you only ---")[1]
            self.assertIn(rel[name]["rival"], note)
            self.assertIn(rel[name]["agenda"], note)
            self.assertNotIn(name, note.splitlines()[1])  # nobody is their own rival
        self.assertTrue(notes)

    def test_the_zeroth_turn_stays_out_of_the_politics(self):
        zeroth = [c for _n, c in self.contexts() if "This is the zeroth turn" in c]
        self.assertTrue(zeroth)
        for context in zeroth:
            self.assertNotIn("private note", context)

    def test_the_note_comes_before_the_prompt_to_reply(self):
        live = [c for _n, c in self.contexts() if "private note" in c]
        self.assertTrue(live)
        for context in live:
            self.assertEqual(1, context.count("It is your turn."))
            self.assertLess(context.index("private note"), context.index("It is your turn."))


class VoteNoteTests(unittest.TestCase):
    """The ballot carries the voter's history too, not just the motion."""

    def motion(self, pid, author):
        return f'Vote to adopt proposal {pid} "Run the numbers" by {author} and close plenary.\n'

    def votes(self, answer=True, seen=None):
        """The tuned vote function, over a driver that records what it was asked."""

        def vote_fn(_p, question):
            if seen is not None:
                seen.append(question)
            return answer

        return tune(POLITICS, CAST, 1, {
            "turn_fn": lambda _p, _c: {}, "vote_fn": vote_fn,
            "total_turn_cap": 90, "room_turn_cap": 20,
        })["vote_fn"]

    def test_the_voter_sees_their_own_rival_on_the_ballot(self):
        seen, rel = [], relations(CAST, 1)
        voter = CAST[0]
        self.votes(seen=seen)(voter, self.motion("p1", rel[voter.name]["rival"]))
        self.assertEqual(1, len(seen))
        self.assertIn("private note", seen[0])
        self.assertIn(rel[voter.name]["rival"], seen[0])

    def test_the_drivers_answer_is_the_answer(self):
        rel = relations(CAST, 1)
        voter = CAST[0]
        question = self.motion("p1", rel[voter.name]["rival"])
        self.assertTrue(self.votes()(voter, question))
        self.assertFalse(self.votes(answer=False)(voter, question))


if __name__ == "__main__":
    unittest.main()
