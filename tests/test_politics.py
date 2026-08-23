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

    def test_one_seconder_is_not_enough_to_call_a_vote(self):
        m = meeting(RULES)
        m.round = RULES.earliest_vote_round
        builder = self.table(m)
        m._apply_action(m.agents["Skeptic"], {"tool": "upvote", "proposal_id": "p1"})

        m._apply_action(builder, {"tool": "call_vote", "proposal_id": "p1"})

        self.assertNotIn(PLENARY, m.pending_votes)
        self.assertIn("needs 2 other panellists", builder.receipts[-1])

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

    def test_a_simple_majority_no_longer_adopts(self):
        # Two of the three entitled to vote said yes — the Builder authored it
        # and so is not one of them. A majority under the ordinary rules, short
        # of the whole room politics asks for.
        four = [*CAST, persona("Chair")]
        m = Meeting(
            "a night coffee shop", four,
            turn_fn=lambda _p, _c: {}, vote_fn=lambda p, _q: p.name in ("Skeptic", "Operator"),
            working_rooms=False, rules=RULES,
        )
        m.round = RULES.earliest_vote_round
        builder = self.table(m)
        m._apply_action(m.agents["Skeptic"], {"tool": "upvote", "proposal_id": "p1"})
        m._apply_action(m.agents["Operator"], {"tool": "upvote", "proposal_id": "p1"})
        m._apply_action(builder, {"tool": "call_vote", "proposal_id": "p1"})

        m._resolve_votes()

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
        self.assertIn("2 upvotes", orders)
        self.assertIn("every panellist in the room", orders)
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


class DefectionTests(unittest.TestCase):
    """A yes in the room is not a yes in the vote."""

    def motion(self, pid, author):
        return f'Vote to adopt proposal {pid} "Run the numbers" by {author} and close plenary.\n'

    def votes(self, seed=1, answer=True):
        """The tuned vote function, over a driver that agrees to everything."""
        return tune(POLITICS, CAST, seed, {
            "turn_fn": lambda _p, _c: {}, "vote_fn": lambda _p, _q: answer,
            "total_turn_cap": 90, "room_turn_cap": 20,
        })["vote_fn"]

    def test_a_third_of_a_rivals_promised_yeses_break(self):
        rel = relations(CAST, 1)
        vote, voter = self.votes(1), CAST[0]
        author = rel[voter.name]["rival"]
        yes = sum(vote(voter, self.motion(f"p{i}", author)) for i in range(200))
        self.assertTrue(105 <= yes <= 160, yes)

    def test_only_the_person_with_history_breaks(self):
        rel = relations(CAST, 1)
        vote = self.votes(1)
        for voter in CAST:
            for other in CAST:
                if other.name in (voter.name, rel[voter.name]["rival"]):
                    continue
                self.assertTrue(all(vote(voter, self.motion(f"p{i}", other.name))
                                    for i in range(20)))

    def test_a_no_is_never_talked_into_a_yes(self):
        rel = relations(CAST, 1)
        vote, voter = self.votes(1, answer=False), CAST[0]
        author = rel[voter.name]["rival"]
        self.assertFalse(any(vote(voter, self.motion(f"p{i}", author)) for i in range(50)))

    def test_a_defeated_motion_is_not_blocked_for_ever(self):
        # Each re-tabling gets its own coin — otherwise a room that does the work
        # of rebuilding the count can never carry the same idea.
        rel = relations(CAST, 1)
        vote, voter = self.votes(1), CAST[0]
        question = self.motion("p1", rel[voter.name]["rival"])
        self.assertTrue(any(vote(voter, question) for _ in range(10)))


if __name__ == "__main__":
    unittest.main()
