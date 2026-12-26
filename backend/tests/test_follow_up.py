"""A question that changes the last search changes only what it names. No model, no database."""

from __future__ import annotations

import json
import unittest
from datetime import date
from typing import Any
from uuid import uuid4

from app.assistant.follow_up import Previous
from app.assistant.planner import Planner
from app.assistant.tools import Search, Stop, Tool
from tests.test_assistant_planning import A, B, COVERED, plan

RECORDS = (uuid4(), uuid4())
C = "+919000000003"


class FollowUpTests(unittest.TestCase):
    def decide(self, question: str, before: dict[str, Any] | None, *plans: dict[str, Any]) -> Search | Stop:
        self.sent: list[str] = []
        outputs = list(plans)

        def complete(messages: list[dict[str, str]], _schema: object) -> str:
            self.sent.append(messages[-1]["content"])
            if not outputs:
                self.fail("the model is not needed for this")
            return json.dumps(outputs.pop(0) if len(outputs) > 1 else outputs[0])
        previous = Previous(before, RECORDS) if before else None
        return Planner(complete).decide(question, date(2026, 12, 23), COVERED, 0, previous)

    def asked(self, question: str, before: dict[str, Any], *plans: dict[str, Any]) -> dict[str, Any]:
        found = self.decide(question, before, *plans)
        self.assertIsInstance(found, Search, found)
        assert isinstance(found, Search) and found.asked is not None
        self.carried = set(found.carried)
        return {k: v for k, v in found.asked.model_dump(mode="json").items() if v is not None}

    BEFORE = plan("contacts", number=A, focus="TOP_CONTACT")

    def test_the_chain_from_the_brief(self) -> None:
        first = self.asked("Now show only incoming calls.", self.BEFORE)
        self.assertEqual(first, {"tool": "contacts", "focus": "TOP_CONTACT", "number": A, "direction": "INCOMING"})
        self.assertEqual(self.carried, {"number"})
        second = self.asked("Limit it to the last seven days.", first | {"reason": None})
        self.assertEqual(second, {**first, "first_day": "2026-12-17", "last_day": "2026-12-23"})
        self.assertEqual(self.carried, {"number", "direction"})
        lines = self.decide("Show me the supporting records.", second)
        assert isinstance(lines, Search)
        self.assertEqual((lines.tool, lines.records), (Tool.RECORD_SOURCES, RECORDS))
        self.assertEqual(self.asked("Explain the result in Tamil.", second), second)

    def test_other_wordings(self) -> None:
        before = plan("calls", number=A, direction="INCOMING", first_day="2026-03-02", last_day="2026-03-02")
        for question, changed in (
            ("What about yesterday?", {"first_day": "2026-12-22", "last_day": "2026-12-22"}),
            ("Show the same results for last week.", {"first_day": "2026-12-14", "last_day": "2026-12-20"}),
            (f"What about {C}?", {"number": C}),
            ("Only between 1 pm and 3 pm", {"daily_from": "13:00", "daily_to": "15:00"}),
            ("And only SMS?", {"kind": "SMS"}),
            ("நேற்று?", {"first_day": "2026-12-22", "last_day": "2026-12-22"}),
            ("adhe netru", {"first_day": "2026-12-22", "last_day": "2026-12-22"}),
        ):
            with self.subTest(question):
                self.assertEqual(self.asked(question, before), {k: v for k, v in {**before, **changed}.items() if v is not None})
        self.assertEqual(self.asked("The same for all days", before), {"tool": "calls", "number": A, "direction": "INCOMING"})

    def test_the_model_may_change_the_question_but_not_the_kept_filters(self) -> None:
        before = plan("contacts", number=A, first_day="2026-03-02", last_day="2026-03-02")
        good = plan("number_summary", number=A, focus="TOTAL_DURATION_SECONDS", first_day="2026-03-02", last_day="2026-03-02")
        self.assertEqual(self.asked("How long did this number talk in total?", before, good)["tool"], "number_summary")
        self.assertIn(A, self.sent[0], "it is told what is kept")
        dropped = self.decide("How long did this number talk in total?", before, plan("number_summary", number=A))
        self.assertIsInstance(dropped, Stop, "a filter never disappears silently")

    def test_a_complete_question_starts_afresh(self) -> None:
        before = plan("calls", number=A, first_day="2026-03-02", last_day="2026-03-02")
        self.assertEqual(self.asked(f"Who did {B} contact most?", before, plan("contacts", number=B)), {"tool": "contacts", "number": B})
        self.assertEqual(self.carried, set())
        found = self.asked("List all calls between 11 pm and 4 am", before, plan("calls", daily_from="23:00", daily_to="04:00"))
        self.assertNotIn("number", found)

    def test_he_and_she_are_the_last_number_in_every_spelling(self) -> None:
        before = plan("calls", number=A)
        for text in ("avan yaaroda romba pesinaan", "aval yaar kooda pesinaal", "அவன் யாரோட பேசினான்", "avar yaar kitta pesinaar"):
            with self.subTest(text):
                self.assertEqual(self.asked(text, before, plan("contacts", number=A))["number"], A)

    def test_a_direction_is_changed_and_never_kept_against_the_question(self) -> None:
        before = plan("contacts", number=A, direction="INCOMING")
        self.assertEqual(self.asked("And whom did he call?", before, plan("contacts", number=A, direction="OUTGOING"))["direction"], "OUTGOING")
        self.assertNotIn("direction", self.asked("incoming and outgoing calls", before))
        two = plan("calls", number=A, contact=B)
        self.assertEqual(self.asked("Which of them were outgoing?", two, plan("calls", number=A, contact=B, direction="OUTGOING"))["number"], A)
        turned = self.decide("Which of them were outgoing?", two, plan("calls", number=B, contact=A, direction="OUTGOING"))
        self.assertEqual(getattr(turned, "code", turned), "DIRECTION_MISMATCH")

    def test_what_is_unclear_is_asked(self) -> None:
        two = plan("number_summary", number=A, contact=B)
        for question, before, code in ((f"What about {C}?", two, "WHICH_NUMBER"), ("What about recently?", self.BEFORE, "PERIOD_UNCLEAR"),
                                       ("Compare these two numbers", two, "UNSUPPORTED_CONDITION")):
            with self.subTest(question):
                found = self.decide(question, before, plan("calls", number=A))
                self.assertEqual(getattr(found, "code", found), code)
        # Days, hours and figures that code cannot read are never replaced by the old ones.
        for question, code in (("What about the 20th?", "PERIOD_UNCLEAR"), ("now only the 20th", "PERIOD_UNCLEAR"), ("what about 20 to 22", "PERIOD_UNCLEAR"),
                               ("what about that week?", "PERIOD_UNCLEAR"), ("what about the month before", "PERIOD_UNCLEAR"),
                               ("only 10 calls", "UNSUPPORTED_CONDITION"), ("last 10 calls", "UNSUPPORTED_CONDITION")):
            with self.subTest(question):
                found = self.decide(question, self.BEFORE, plan("calls", number=A))
                self.assertEqual(getattr(found, "code", found), code)
        found = self.decide("Only incoming calls", None, plan("ask_user", reason="NUMBER_MISSING"))
        self.assertEqual(getattr(found, "code", found), "NUMBER_MISSING")


if __name__ == "__main__":
    unittest.main()
