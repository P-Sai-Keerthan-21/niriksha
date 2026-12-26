"""How many or which ones, and which of two numbers is which. Invented numbers and questions."""

from __future__ import annotations

import re
import unittest
from datetime import date
from difflib import SequenceMatcher

from app.assistant.reading import asks_how_many, read
from app.assistant.tools import Search, StopKind, Tool
from scripts import compare_models as compare
from tests.test_assistant_planning import COVERED, PlanningTestCase, plan

A, B = "+919000000001", "+919000000002"
IN, OUT = "INCOMING", "OUTGOING"

HOW_MANY = (  # question, direction, kind
    (f"How many times was {A} phoned?", IN, None), (f"Total number of voice calls of {A}", None, "VOICE"),
    (f"Count of SMS sent by {A}", OUT, "SMS"), (f"Show me how many calls {A} made", OUT, None),
    (f"{A} எண்ணுக்கு எத்தனை முறை அழைப்பு வந்தது?", IN, None), (f"{A} எண்ணின் மொத்த அழைப்புகளின் எண்ணிக்கை", None, None),
    (f"{A}-க்கு எத்தனை SMS வந்துச்சுன்னு காட்டு", IN, "SMS"), (f"{A} dial பண்ண calls எவ்ளோ?", OUT, None),
    (f"{A} ku evlo calls vandhuchu", IN, None), (f"{A} eththanai thadava phone pannuchu", OUT, None),
    (f"{A} oda calls ettana nu sollunga", None, None), (f"{A} la irundhu yethana msg pochu", OUT, "SMS"),
)
NOT_A_TOTAL = (  # a list, another thing that is counted, or a count for each of several
    f"List every call {A} had", f"{A} அழைப்புகளின் பட்டியல்", f"{A} calls list kaatunga", f"{A} oda call details kudunga",
    f"How many days did {A} have calls?", f"How many people are in touch with {A}?", f"{A} எத்தனை பேருடன் பேசியது?",
    f"{A} ethana per kitta pesuchu", f"{A} evlo neram call la irundhuchu", f"How many minutes of calls has {A}?",
    f"How many calls per day had {A}?", f"On which day had {A} how many calls?", f"How many calls each contact had with {A}",
    f"{A} ஒவ்வொரு நாளும் எத்தனை அழைப்புகள்?", f"{A} yaarukku ethana calls pannuchu", f"{A} calls ethana, list um kudunga",
    f"How many calls had {A}, and when was the last one?", f"{A} கூட பேசின நம்பர்களை call எண்ணிக்கைப்படி அடுக்கு",
    f"Rank the numbers of {A} by number of calls",
)


class CountTests(PlanningTestCase):
    def test_a_question_for_a_total_gets_the_total(self) -> None:
        for text, direction, kind in HOW_MANY:
            for tool, focus in (("calls", None), ("days", None), ("days", "BUSIEST_DAY"), ("calls", "CALLS")):
                with self.subTest(text, tool=tool, focus=focus):
                    got = self.search(text, plan(tool, number=A, direction=direction, kind=kind, focus=focus))
                    self.assertEqual((got.tool, got.focus), (Tool.NUMBER_SUMMARY, "CALLS"))
                    self.assertEqual((got.wanted.number, got.wanted.direction, got.wanted.kind), (A, direction, kind))  # type: ignore[union-attr]

    def test_days_and_hours_stay_the_condition(self) -> None:
        for text in (f"How many calls did {A} have the day before yesterday between 1 pm and 3 pm?",
                     f"நேற்று முன்தினம் மதியம் 1 மணி முதல் 3 மணி வரை {A} எண்ணுக்கு எத்தனை அழைப்புகள் இருந்தன?"):
            for tool in ("days", "calls"):
                with self.subTest(text, tool=tool):
                    got = self.search(text, plan(tool, number=A, first_day="2026-12-21", last_day="2026-12-21",
                                                 daily_from="13:00", daily_to="15:00"))
                    self.assertEqual((got.tool, got.asked.first_day.isoformat(), got.asked.daily_from),  # type: ignore[union-attr]
                                     (Tool.NUMBER_SUMMARY, "2026-12-21", "13:00"))
            self.refused_plan(text, plan("days", number=A), "PERIOD_MISMATCH")

    def test_a_list_stays_a_list(self) -> None:
        for text in NOT_A_TOTAL:
            with self.subTest(text):
                self.assertFalse(asks_how_many(text))

    def test_without_a_number_the_list_states_the_total(self) -> None:
        for tool in ("calls", "days"):
            self.assertEqual(self.search("How many calls are there?", plan(tool)).tool, Tool.CALLS)
        self.assertEqual(self.search("How many calls were there on each day?", plan("days")).tool, Tool.DAYS)

    def test_missed_calls_are_not_all_calls(self) -> None:
        for text in (f"How many missed calls did {A} have?", f"Unanswered calls of {A}", f"{A} missed calls ethana", f"{A} எடுக்காத அழைப்புகள்"):
            with self.subTest(text):
                self.assertEqual(self.stop(text, plan("calls", number=A)), (StopKind.NEEDS_INPUT, "UNSUPPORTED_CONDITION"))


    def test_a_part_of_the_calls_is_not_all_calls(self) -> None:
        for text in (f"Last 10 calls of {A}", f"{A} latest 5 SMS", f"The 100 longest calls of {A}", f"{A} கடைசி 10 அழைப்புகள்", f"{A} kadaisi 10 calls"):
            with self.subTest(text):
                self.assertEqual(self.stop(text, plan("calls", number=A)), (StopKind.NEEDS_INPUT, "UNSUPPORTED_CONDITION"))
        for text in (f"When was the last call of {A}?", f"Calls of {A} in the last 3 days", f"Top 5 contacts of {A}"):
            with self.subTest(text):
                self.assertFalse(read(text, date(2026, 12, 23), COVERED).unsupported)

    def test_hidden_characters_that_turn_the_text_around_are_refused(self) -> None:
        for sign in "\u202a\u202b\u202d\u202e\u2066\u2067\u2068":
            with self.subTest(hex(ord(sign))):
                self.assertEqual(self.stop(f"Calls of {sign}{A}", plan("calls", number=A)), (StopKind.NOT_UNDERSTOOD, "UNSUPPORTED_CHARACTERS"))
        self.search(f"{A} எண்ணின் அழைப்பு\u200cகள்", plan("calls", number=A))  # Tamil text may hold joiners


class RolesTests(PlanningTestCase):
    def test_exchanged_numbers_are_put_right(self) -> None:
        """Seen with two models: the numbers in the order of the question, but the direction of the caller."""
        for text in (f"How many times did {B} get called by {A}?", f"{B} எண்ணை {A} எத்தனை முறை அழைத்தது?", f"{B} ku {A} ethana calls pannuchu"):
            for number, contact in ((A, B), (B, A)):
                with self.subTest(text, number=number):
                    got = self.search(text, plan("number_summary", number=number, contact=contact, direction=OUT))
                    self.assertEqual((got.asked.number, got.asked.contact, got.asked.direction), (A, B, OUT))  # type: ignore[union-attr]
        # The number of the called one with "incoming" is the same search and stays as it is.
        got = self.search(f"How many calls did {B} get from {A}?", plan("number_summary", number=B, contact=A, direction=IN))
        self.assertEqual((got.asked.number, got.asked.contact), (B, A))  # type: ignore[union-attr]

    def test_only_the_two_numbers_of_the_question_and_only_a_known_caller(self) -> None:
        text = f"How many times did {A} ring {B}?"
        self.refused_plan(text, plan("number_summary", number=A, contact=B, direction=IN), "DIRECTION_MISMATCH")
        self.refused_plan(text, plan("number_summary", number=B, contact="+919000000009", direction=OUT), "NUMBER_NOT_IN_QUESTION")
        self.refused_plan(text, plan("number_summary", number=B, direction=OUT), "NUMBER_NOT_USED")
        self.refused_plan(f"Calls between {A} and {B}", plan("calls", number=B, contact=A, direction=OUT), "DIRECTION_NOT_ASKED")

    def test_a_number_is_never_its_own_contact(self) -> None:
        self.refused_plan(f"Calls of {A}", plan("calls", number=A, contact=A), "INVALID_ARGUMENT")

    def test_a_short_number_has_a_role_too(self) -> None:
        text = f"Calls from {A} to 1930"
        for fields in ({"number": A, "contact": "1930", "direction": OUT}, {"number": "1930", "contact": A, "direction": IN}):
            self.search(text, plan("calls", **fields))
        self.refused_plan(text, plan("calls", number="1930", contact=A, direction=OUT), "DIRECTION_MISMATCH")
        self.refused_plan(text, plan("calls", number=A, direction=OUT), "NUMBER_NOT_USED")
        # Clock times are not numbers of a service.
        self.assertEqual(self.stop(f"Calls of {A} from 1000 to 1500 hours", plan("calls", number=A)), (StopKind.NEEDS_INPUT, "HOURS_UNCLEAR"))
        self.search(f"Calls from {A} in 2026", plan("calls", number=A, direction=OUT, first_day="2026-01-01", last_day="2026-12-31"))

    def test_an_exception_is_not_a_search_for_both(self) -> None:
        for text in (f"Calls of {A} but not with {B}", f"Calls of {A} without {B}", f"Calls of {A} or {B}",
                     f"How many calls did {A} and {B} each make?", f"How many calls did {A} and {B} receive?"):
            with self.subTest(text):
                self.assertEqual(self.stop(text, plan("calls", number=A, contact=B)), (StopKind.NEEDS_INPUT, "UNSUPPORTED_CONDITION"))

    def test_a_third_party_is_not_the_two_numbers(self) -> None:
        for text in (f"People between {A} and {B}", f"Calls between {A} and {B} through a mediator"):
            with self.subTest(text):
                self.refused_plan(text, plan("contacts", number=A, contact=B), "UNSUPPORTED_ARGUMENT")

    def test_another_kind_of_search_is_not_changed_by_a_value(self) -> None:
        got = self.search("Which numbers are in more than one file?", plan("shared_numbers", focus="BUSIEST_DAY"))
        self.assertIsInstance(got, Search)
        self.assertEqual(got.tool, Tool.SHARED_NUMBERS)


class SeparationTests(unittest.TestCase):
    def test_no_question_here_is_nearly_the_same_as_one_that_was_held_out(self) -> None:
        def bare(text: str) -> str:
            return re.sub(r"[+\d][\d :,]*", "#", text.lower())
        held_out = [bare(t) for q in compare.load_questions(compare.QUESTIONS).questions
                    if q.part == "held_out" for t in q.text.values()]
        near = [i for i, t in enumerate([*(t for t, *_ in HOW_MANY), *NOT_A_TOTAL])
                if any(SequenceMatcher(None, bare(t), h, autojunk=False).ratio() > 0.8 for h in held_out)]
        self.assertEqual(near, [])
