import unittest
from types import SimpleNamespace

from mitral.meeting import PLENARY, Meeting, TURN_SYSTEM


def persona(name):
    return SimpleNamespace(name=name)


class MeetingDecisionTests(unittest.TestCase):
    def meeting(self, vote_fn=lambda _persona, _question: True):
        return Meeting(
            "a night coffee shop",
            [persona("Builder"), persona("Skeptic"), persona("Operator")],
            turn_fn=lambda _persona, _context: {},
            vote_fn=vote_fn,
            working_rooms=False,
        )

    def test_vote_requires_another_panellists_upvote(self):
        meeting = self.meeting()
        builder = meeting.agents["Builder"]
        meeting._apply_action(builder, {
            "tool": "propose", "title": "Run the numbers", "body": "Model one shift."
        })
        meeting._apply_action(builder, {"tool": "upvote", "proposal_id": "p1"})

        meeting._apply_action(builder, {"tool": "call_vote", "proposal_id": "p1"})

        self.assertNotIn("plenary", meeting.pending_votes)
        self.assertIn("needs another panellist's upvote", builder.receipts[-1])

    def test_vote_prompt_includes_alternatives(self):
        questions = []
        meeting = self.meeting(lambda _persona, question: questions.append(question) or True)
        builder = meeting.agents["Builder"]
        skeptic = meeting.agents["Skeptic"]
        meeting._apply_action(builder, {
            "tool": "propose", "title": "Run the numbers", "body": "Model one shift."
        })
        meeting._apply_action(skeptic, {
            "tool": "propose", "title": "Shadow a nurse", "body": "Observe one route."
        })
        meeting._apply_action(skeptic, {"tool": "upvote", "proposal_id": "p1"})
        meeting._apply_action(builder, {"tool": "call_vote", "proposal_id": "p1"})

        meeting._resolve_votes()

        self.assertEqual(len(questions), 2)  # everyone but the author, who abstains
        self.assertIn('p2 "Shadow a nurse"', questions[0])

    def test_proposal_prompt_keeps_board_copy_concise(self):
        self.assertIn("title of 2-6 words", TURN_SYSTEM)
        self.assertIn("2-3 natural sentences totaling at most 60 words", TURN_SYSTEM)
        self.assertIn("has not read the conversation", TURN_SYSTEM)
        self.assertIn("State the goal, the complete approach", TURN_SYSTEM)
        self.assertIn("Do not refer to the discussion, another proposal, or an unstated idea", TURN_SYSTEM)
        self.assertIn("why it is the best fit", TURN_SYSTEM)
        self.assertIn("why the strongest alternatives are worse", TURN_SYSTEM)
        self.assertIn("No headings, bullets, markdown", TURN_SYSTEM)

    def test_turn_prompt_prevents_proposal_ratchets(self):
        self.assertIn("complete, independent approach", TURN_SYSTEM)
        self.assertIn("An amendment, contract clause, implementation detail, or rider", TURN_SYSTEM)
        self.assertIn("belongs in speech as feedback", TURN_SYSTEM)
        self.assertIn("pull back to the user's goal", TURN_SYSTEM)
        self.assertIn("plausible, proportionate, and easy to explain", TURN_SYSTEM)
        self.assertIn("Prefer the simplest mechanism", TURN_SYSTEM)

    def test_turn_prompt_treats_user_idea_as_the_brief(self):
        self.assertIn("Work with their idea", TURN_SYSTEM)
        self.assertIn("Direct most criticism at the other panellists", TURN_SYSTEM)
        self.assertIn("preserves their intent", TURN_SYSTEM)

    def test_turn_prompt_encourages_agents_to_mingle_and_contribute(self):
        self.assertIn("Bring your own ideas and pursue them", TURN_SYSTEM)
        self.assertIn("cooperating with the other panellists", TURN_SYSTEM)
        self.assertIn("Use room-a, room-b, and room-c constantly, and early", TURN_SYSTEM)
        self.assertIn("the sharpening happens one on one", TURN_SYSTEM)
        self.assertIn("take them aside", TURN_SYSTEM)
        self.assertIn("a pair is the point", TURN_SYSTEM)
        self.assertIn("Answer an invitation addressed to you by joining", TURN_SYSTEM)

    def test_zeroth_turn_hides_every_previous_answer(self):
        meeting = self.meeting()
        builder = meeting.agents["Builder"]
        skeptic = meeting.agents["Skeptic"]
        meeting.round = 0
        meeting.zeroth_turn = True
        meeting._emit(PLENARY, "spoke", "Builder", {"text": "a secret original idea"})
        meeting._apply_action(builder, {
            "tool": "propose", "title": "Secret plan", "body": "A private first answer."
        })

        context = meeting._render_context(skeptic)

        self.assertIn("zeroth turn", context)
        self.assertNotIn("secret original idea", context)
        self.assertNotIn("Secret plan", context)

    def test_first_turn_includes_the_zeroth_turn_history(self):
        meeting = self.meeting()
        builder = meeting.agents["Builder"]
        skeptic = meeting.agents["Skeptic"]
        meeting.round = 0
        meeting.zeroth_turn = True
        meeting._emit(PLENARY, "spoke", "Builder", {"text": "a secret original idea"})
        meeting._apply_action(builder, {
            "tool": "propose", "title": "Secret plan", "body": "A private first answer."
        })
        meeting.round = 1
        meeting.zeroth_turn = False

        context = meeting._render_context(skeptic)

        self.assertIn("a secret original idea", context)
        self.assertIn("Secret plan", context)


class RoomIsolationTests(unittest.TestCase):
    """The promise the UI's per-room transcript rests on: what is said in a
    working room reaches nobody outside it, and nobody who was not there when
    it was said."""

    def meeting(self):
        return Meeting(
            "a night coffee shop",
            [persona("Builder"), persona("Skeptic"), persona("Operator"), persona("Latecomer")],
            turn_fn=lambda _persona, _context: {},
            vote_fn=lambda _persona, _question: True,
        )

    def test_side_room_talk_is_invisible_in_plenary(self):
        meeting = self.meeting()
        builder, skeptic = meeting.agents["Builder"], meeting.agents["Skeptic"]
        meeting._move(builder, "room-a", kind="joined")
        meeting._move(skeptic, "room-a", kind="joined")
        meeting._emit("room-a", "spoke", "Builder", {"text": "the secret plan"})
        meeting._emit(PLENARY, "spoke", "Operator", {"text": "said in the open"})

        self.assertIn("the secret plan", meeting._render_context(skeptic))
        operator = meeting._render_context(meeting.agents["Operator"])
        self.assertNotIn("the secret plan", operator)
        self.assertIn("said in the open", operator)

    def test_joining_a_room_does_not_reveal_what_was_said_before(self):
        meeting = self.meeting()
        builder, skeptic = meeting.agents["Builder"], meeting.agents["Skeptic"]
        meeting._move(builder, "room-a", kind="joined")
        meeting._move(skeptic, "room-a", kind="joined")
        meeting._emit("room-a", "spoke", "Builder", {"text": "before you arrived"})

        latecomer = meeting.agents["Latecomer"]
        meeting._move(latecomer, "room-a", kind="joined")
        meeting._emit("room-a", "spoke", "Builder", {"text": "after you arrived"})

        context = meeting._render_context(latecomer)
        self.assertNotIn("before you arrived", context)
        self.assertIn("after you arrived", context)

    def test_every_event_is_stamped_with_the_room_it_happened_in(self):
        """The per-room transcript filters on this field, so nothing may be
        emitted without a room."""
        meeting = self.meeting()
        builder = meeting.agents["Builder"]
        meeting._move(builder, "room-b", kind="joined")
        meeting._apply_action(builder, {
            "tool": "propose", "title": "Run the numbers", "body": "Model one shift."
        })

        self.assertTrue(meeting.log)
        self.assertTrue(all(ev.room for ev in meeting.log))
        self.assertEqual([ev.room for ev in meeting.log if ev.kind == "proposed"], ["room-b"])
        self.assertEqual(meeting.proposals["p1"].room, "room-b")


class PairingTests(unittest.TestCase):
    """Breaking into a working room is a two-person manoeuvre, and the panel
    only attempts it if the manoeuvre is cheap. These are the shortcuts."""

    def meeting(self):
        return Meeting(
            "a night coffee shop",
            [persona("Builder"), persona("Skeptic"), persona("Operator"), persona("Latecomer")],
            turn_fn=lambda _persona, _context: {},
            vote_fn=lambda _persona, _question: True,
            seed=7,
        )

    def test_inviting_someone_queues_your_own_move_too(self):
        meeting = self.meeting()
        builder = meeting.agents["Builder"]

        meeting._apply_action(builder, {"tool": "invite", "agent_id": "Skeptic", "room_id": "room-a"})

        self.assertEqual(builder.move_request, "room-a")

    def test_an_invite_elsewhere_does_not_override_a_move_you_asked_for(self):
        meeting = self.meeting()
        builder = meeting.agents["Builder"]

        meeting._apply_action(builder, {"tool": "join_room", "room_id": "room-b"})
        meeting._apply_action(builder, {"tool": "invite", "agent_id": "Skeptic", "room_id": "room-a"})

        self.assertEqual(builder.move_request, "room-b")

    def test_an_unanswered_invitation_wins_the_floor(self):
        meeting = self.meeting()
        meeting.round = 1
        meeting._apply_action(meeting.agents["Builder"], {
            "tool": "invite", "agent_id": "Skeptic", "room_id": "room-a"
        })
        occupants = meeting.occupants(PLENARY)

        picks = [meeting._pick_speaker(occupants).name for _ in range(200)]
        self.assertGreater(picks.count("Skeptic"), 100)

        # The boost is for the chance to answer, not for holding the invitation:
        # once they have seen it in their context the room is level again.
        meeting._render_context(meeting.agents["Skeptic"])
        picks = [meeting._pick_speaker(occupants).name for _ in range(200)]
        self.assertLess(picks.count("Skeptic"), 100)

    def test_carrying_a_proposal_back_does_not_lock_you_out_of_pairing_again(self):
        meeting = self.meeting()
        builder = meeting.agents["Builder"]
        meeting.round = 5
        meeting._move(builder, "room-a", kind="joined")
        self.assertFalse(meeting._free_to_move(builder))

        meeting._move(builder, PLENARY, kind="returned")

        self.assertTrue(meeting._free_to_move(builder))

    def test_you_cannot_invite_somebody_to_the_room_they_are_in(self):
        meeting = self.meeting()
        builder = meeting.agents["Builder"]
        meeting._move(meeting.agents["Skeptic"], "room-a", kind="joined")

        meeting._apply_action(builder, {"tool": "invite", "agent_id": "Skeptic", "room_id": "room-a"})

        self.assertIn("already in room-a", builder.receipts[-1])
        self.assertIsNone(builder.move_request)

    def test_the_same_invitation_is_not_sent_twice(self):
        meeting = self.meeting()
        builder = meeting.agents["Builder"]
        meeting._apply_action(builder, {"tool": "invite", "agent_id": "Skeptic", "room_id": "room-a"})

        meeting._apply_action(builder, {"tool": "invite", "agent_id": "Skeptic", "room_id": "room-a"})

        self.assertEqual(1, len(meeting.agents["Skeptic"].invites))
        self.assertIn("already has your invitation", builder.receipts[-1])

    def test_a_queued_move_tells_you_it_is_waiting_on_a_partner(self):
        meeting = self.meeting()
        builder = meeting.agents["Builder"]
        meeting.round = 1
        meeting._apply_action(builder, {"tool": "join_room", "room_id": "room-a"})
        meeting._resolve_movement()

        self.assertEqual(builder.room, PLENARY)
        self.assertIn("stays queued until somebody moves there with you", meeting._render_context(builder))


class AmendmentTests(unittest.TestCase):
    """A price named in the room has to have somewhere to be paid."""

    def meeting(self):
        m = Meeting(
            "a night coffee shop",
            [persona("Builder"), persona("Skeptic"), persona("Operator")],
            turn_fn=lambda _persona, _context: {},
            vote_fn=lambda _persona, _question: True,
            working_rooms=False,
        )
        m._apply_action(m.agents["Builder"], {
            "tool": "propose", "title": "Run the numbers", "body": "Model one shift."
        })
        return m

    def test_the_author_can_rewrite_their_own_proposal(self):
        meeting = self.meeting()

        meeting._apply_action(meeting.agents["Builder"], {
            "tool": "amend", "proposal_id": "p1", "body": "Model one shift. Skeptic runs it."
        })

        self.assertEqual("Model one shift. Skeptic runs it.", meeting.proposals["p1"].body)
        self.assertEqual("amended", meeting.log[-1].kind)

    def test_nobody_rewrites_somebody_elses_proposal(self):
        meeting = self.meeting()
        skeptic = meeting.agents["Skeptic"]

        meeting._apply_action(skeptic, {"tool": "amend", "proposal_id": "p1", "body": "Mine now."})

        self.assertEqual("Model one shift.", meeting.proposals["p1"].body)
        self.assertIn("is Builder's", skeptic.receipts[-1])

    def test_backing_already_given_survives_the_amendment(self):
        meeting = self.meeting()
        meeting._apply_action(meeting.agents["Skeptic"], {"tool": "upvote", "proposal_id": "p1"})

        meeting._apply_action(meeting.agents["Builder"], {
            "tool": "amend", "proposal_id": "p1", "body": "Model one shift. Skeptic runs it."
        })

        self.assertEqual(["Skeptic"], meeting.proposals["p1"].votes)

    def test_the_amended_version_is_the_one_the_room_reads(self):
        meeting = self.meeting()
        meeting._apply_action(meeting.agents["Builder"], {
            "tool": "amend", "proposal_id": "p1", "body": "Model one shift. Skeptic runs it."
        })

        context = meeting._render_context(meeting.agents["Skeptic"])

        self.assertIn("Skeptic runs it.", context)
        self.assertNotIn("Model one shift.\n", context)


class SelfAttributionTests(unittest.TestCase):
    """An agent that cannot tell which line is its own writes about itself."""

    def test_your_own_lines_are_marked_as_yours(self):
        meeting = Meeting(
            "a night coffee shop",
            [persona("Builder"), persona("Skeptic")],
            turn_fn=lambda _persona, _context: {},
            vote_fn=lambda _persona, _question: True,
            working_rooms=False,
        )
        meeting.round = 1
        meeting._emit(PLENARY, "spoke", "Builder", {"text": "Model one shift."})
        meeting._emit(PLENARY, "spoke", "Skeptic", {"text": "Model two."})

        context = meeting._render_context(meeting.agents["Builder"])

        self.assertIn("You: Model one shift.", context)
        self.assertIn("Skeptic: Model two.", context)
        self.assertNotIn("Builder: Model one shift.", context)


if __name__ == "__main__":
    unittest.main()


class FinalAnswerTests(unittest.TestCase):
    """What the panel is left holding when the turn budget runs out."""

    def meeting(self):
        m = Meeting(
            "a night coffee shop",
            [persona("Builder"), persona("Skeptic"), persona("Operator")],
            turn_fn=lambda _persona, _context: {},
            vote_fn=lambda _persona, _question: True,
            working_rooms=False,
        )
        for i, (author, title) in enumerate(
            [("Builder", "First thought"), ("Skeptic", "What that missed"), ("Operator", "The version that survived")]
        ):
            m._apply_action(m.agents[author], {"tool": "propose", "title": title, "body": f"body {i}"})
        return m

    def test_unbacked_ties_go_to_the_newest_proposal(self):
        m = self.meeting()

        self.assertEqual("p3", m._final_answer().id)

    def test_backing_still_beats_being_late(self):
        m = self.meeting()
        m._apply_action(m.agents["Skeptic"], {"tool": "upvote", "proposal_id": "p1"})

        self.assertEqual("p1", m._final_answer().id)

    def test_a_backed_working_room_proposal_beats_an_unbacked_plenary_one(self):
        # The old rule looked in plenary first and stopped there, so the one
        # proposal anybody had actually backed lost to whatever happened to be
        # sitting in plenary when the lights went out.
        m = self.meeting()
        m._apply_action(m.agents["Skeptic"], {"tool": "upvote", "proposal_id": "p2"})
        m.proposals["p2"].room = "room-a"  # the room it was argued out in

        self.assertEqual("p2", m._final_answer().id)

    def test_the_cap_closes_the_session_on_that_answer(self):
        m = self.meeting()
        m._apply_action(m.agents["Skeptic"], {"tool": "upvote", "proposal_id": "p2"})
        m.proposals["p2"].room = "room-a"  # the room it was argued out in
        m.turns = m.total_turn_cap

        m._check_termination()

        self.assertEqual("p2", m.result.answer.id)


class DominanceDecayTests(unittest.TestCase):
    def test_moving_rooms_does_not_wipe_the_floor_they_have_had(self):
        # A full reset let agents launder the decay by moving every round.
        m = Meeting(
            "a night coffee shop",
            [persona("Builder"), persona("Skeptic")],
            turn_fn=lambda _persona, _context: {},
            vote_fn=lambda _persona, _question: True,
        )
        builder = m.agents["Builder"]
        builder.spoken_in_room = 4

        m._move(builder, "room-a", kind="joined")

        self.assertEqual(2, builder.spoken_in_room)

