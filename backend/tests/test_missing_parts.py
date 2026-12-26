"""Questions about a person without a number, or about a time that only the officer knows.

A search in the whole case would look like an answer. Invented questions; a Tamil speaker
has not reviewed them yet.
"""

from __future__ import annotations

import re
import unittest
from difflib import SequenceMatcher

from app.assistant.tools import Stop, StopKind, Tool
from scripts import compare_models as compare
from tests.test_assistant_planning import A, PlanningTestCase, plan

NUMBER = (StopKind.NEEDS_INPUT, "NUMBER_MISSING")
PERIOD = (StopKind.NEEDS_INPUT, "PERIOD_UNCLEAR")
SOMEBODY = (
    "List everything the suspect dialled", "Which day was the accused busiest?", "Give the complainant's calls after 9 pm",
    "Were there calls on that phone at all?", "How many times did he ring on 3 March 2026?", "Show her messages",
    "சந்தேக நபரின் எல்லா அழைப்புகளும் வேண்டும்", "குற்றவாளி எந்த நாளில் அதிகம் பேசினான்?", "அவன் அனுப்பிய குறுஞ்செய்திகள்",
    "இந்த எண்ணில் பதிவான அழைப்புகளைத் தருக", "அந்த நம்பரோட calls வேணும்", "அவரோட calls list குடுங்க",
    "Suspect oda ella calls um venum", "Avanoda calls list kudunga", "indha nambar calls venum", "andha sim la evlo calls iruku",
    "avar ethana thadava call pannaru", "kutravaali oda sms kaattu", "இந்தப் போனின் அழைப்புகளைத் தருக",
)
NOBODY = (  # the whole case is meant
    "How many calls are in these files?", "List the calls of all suspects", "On which day were there the most calls?",
    "What number of calls does this case have?", "Show the longest list of calls you can", "எல்லா அழைப்புகளையும் பட்டியலிடு",
    "இந்த வழக்கில் உள்ள அழைப்புகள்", "indha case la irukka calls", "ella calls um kaattu", "அவசரமாக எல்லா அழைப்புகளும் வேண்டும்",
)
SOME_TIME = (
    f"Calls of {A} just before the murder", f"Who was in touch with {A} after the robbery?", f"{A} during the incident",
    f"What did {A} dial at the time of the theft?", f"Calls of {A} on that evening", f"{A} calls that day",
    f"கொலைக்கு முன் {A} எண்ணின் அழைப்புகள்", f"சம்பவத்தின் போது {A} அழைப்புகள்", f"திருட்டு நடந்த நேரத்தில் {A} அழைப்புகள்",
    f"{A} அன்னைக்கு evening calls", f"kolai ku munnadi {A} calls", f"sambavam nadandha appo {A} calls", f"andha naal {A} calls venum",
    f"Calls of {A} a while back", f"Did {A} ring somebody long ago?", f"கொஞ்ச காலத்துக்கு முன்பு {A} அழைப்புகள்", f"konja kaalam munnadi {A} calls",
)
NO_TIME = (
    f"Calls of {A} about the robbery case", f"All calls of {A} in this murder case", f"{A} before 9 am", f"{A} after 6 pm",
    f"கொலை வழக்கில் {A} அழைப்புகள்", f"kolai case la {A} calls",
)


class SomebodyTests(PlanningTestCase):
    def test_a_search_in_the_whole_case_is_not_an_answer_about_one_person(self) -> None:
        for text in SOMEBODY:
            for tool in ("calls", "days"):
                with self.subTest(text, tool=tool):
                    self.assertEqual(self.stop(text, plan(tool)), NUMBER)

    def test_the_officer_is_asked_for_the_number_and_not_for_records(self) -> None:
        asked_wrongly = plan("ask_user", reason="RECORDS_NOT_SELECTED"), plan("record_sources")
        for text in SOMEBODY:
            for wrong in asked_wrongly:
                with self.subTest(text, tool=wrong["tool"]):
                    self.assertEqual(self.stop(text, wrong), NUMBER)
        records = (StopKind.NEEDS_INPUT, "RECORDS_NOT_SELECTED")
        for wrong in asked_wrongly:
            self.assertEqual(self.stop("Open the source lines of the records I marked", wrong), records)
        self.assertEqual(self.stop(f"Original lines of the suspect with {A}", asked_wrongly[0]), records)

    def test_questions_about_the_whole_case_are_still_searched(self) -> None:
        for text in NOBODY:
            with self.subTest(text):
                self.assertIs(self.search(text, plan("calls")).tool, Tool.CALLS)

    def test_with_the_number_nothing_is_asked(self) -> None:
        for text in (f"The suspect has {A}. List his calls", f"அவரோட {A} calls list குடுங்க", f"andha nambar {A} calls venum"):
            with self.subTest(text):
                self.assertEqual(self.search(text, plan("calls", number=A)).wanted.number, A)  # type: ignore[union-attr]

    def test_a_refusal_stays_a_refusal(self) -> None:
        self.assertEqual(self.stop("Is the suspect guilty?", plan("cannot_answer", reason="GUILT_OR_INTENT")),
                         (StopKind.REFUSED, "GUILT_OR_INTENT"))


class SomeTimeTests(PlanningTestCase):
    def test_the_dates_are_asked_for(self) -> None:
        for text in SOME_TIME:
            with self.subTest(text):
                self.assertEqual(self.stop(text, plan("calls", number=A)), PERIOD)

    def test_an_event_that_is_no_time_changes_nothing(self) -> None:
        for text in NO_TIME:
            with self.subTest(text):
                decision = self.decide(text, plan("calls", number=A))
                self.assertNotEqual(getattr(decision, "code", None), "PERIOD_UNCLEAR")

    def test_with_the_date_nothing_is_asked(self) -> None:
        for text in (f"Calls of {A} on the day of the murder, 3 March 2026", f"அன்று 2026 மார்ச் 3 இல் {A} அழைப்புகள்"):
            with self.subTest(text):
                self.search(text, plan("calls", number=A, first_day="2026-03-03", last_day="2026-03-03"))


class NextSentenceTests(PlanningTestCase):
    """"The suspect has X. How many calls did he make?": "he" is X, so the calls have a direction."""

    def test_the_direction_is_read_and_a_search_without_it_is_refused(self) -> None:
        for text, way in ((f"The accused carried {A}. How many calls did he make?", "OUTGOING"),
                          (f"{A} belongs to the victim. Who called her?", "INCOMING")):
            with self.subTest(text):
                self.assertEqual(self.search(text, plan("calls", number=A, direction=way)).wanted.direction, way)  # type: ignore[union-attr]
                self.refused_plan(text, plan("calls", number=A), "DIRECTION_MISMATCH")

    def test_a_pronoun_beside_the_number_is_somebody_else(self) -> None:
        for text in (f"Did he call {A}?", f"Was he in touch with {A}?"):
            with self.subTest(text):
                self.assertIsInstance(self.decide(text, plan("calls", number=A, direction="OUTGOING")), Stop)


class SeparationTests(unittest.TestCase):
    def test_no_question_here_is_nearly_the_same_as_a_protected_one(self) -> None:
        def bare(text: str) -> str:
            return re.sub(r"[+\d][\d :,]*", "#", text.lower())
        kept_back = [bare(t) for name in ("questions.json", "questions_p1.json")
                     for q in compare.load_questions(compare.QUESTIONS.with_name(name)).questions
                     if q.part == "held_out" for t in q.text.values()]
        near = [i for i, t in enumerate((*SOMEBODY, *NOBODY, *SOME_TIME, *NO_TIME))
                if any(SequenceMatcher(None, bare(t), h, autojunk=False).ratio() > 0.8 for h in kept_back)]
        self.assertEqual(near, [])
