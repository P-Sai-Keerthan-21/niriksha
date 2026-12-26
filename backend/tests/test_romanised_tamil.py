"""Common ways to write Tamil with English letters. Invented numbers and questions.

A Tamil speaker has not reviewed these sentences yet.
"""

from __future__ import annotations

import re
import unittest
from datetime import date
from difflib import SequenceMatcher

from app.assistant.reading import asks_how_many, asks_whose, asks_with_whom
from app.assistant.records import Request, Topic, request, topic_of
from app.assistant.tools import Search, StopKind
from app.assistant.views import view_for
from scripts import compare_models as compare
from tests.test_assistant_planning import COVERED, PlanningTestCase, plan

A, B = "+919000000001", "+919000000002"
WHOSE = (
    f"{A} yaaru perula iruku", f"{A} yar peyaril ulladhu?", f"{A} yaaroda sim nu paarunga", f"{A} owner yaaru",
    f"{A} yaaroda perla vaangi irukanga", f"{A} yaruda number idhu", f"indha {A} sim yaar pera la vaanginadhu",
    f"{A} யாரோட பேர்ல இருக்கு?", f"{A} யாரோட நம்பர்?", f"{A} சிம் யார் பெயரில் வாங்கப்பட்டது?", f"{A} owner யாரு?",
    f"Under whose name was {A} bought?",
)
NOT_WHOSE = (  # people who are counted, a contact, a name that is said, a rate
    f"{A} ethana per kitta pesuchu", f"{A} 5 per kooda pesuchu", f"rendu perum {A} ku call pannangala", f"{A} yaaroda pesinaaru",
    f"{A} yaaroda calls adhigam", f"{A} calls per day", f"{A} perusa pesina calls", f"{A} எத்தனை பேருடன் பேசியது?",
    f"{A} yaaruda pesinadhu", f"{A} calls per hour",
)
WITH_WHOM = (
    "Suspect yaar kuda romba pesinaaru", "avan yaaroda contact la irukaan", "kutravaali yaar kitta pesuraan",
    "accused yaarkooda adikadi pesuvaaru", "அவர் யார்கூட அடிக்கடி பேசினாரு?", "சந்தேக நபர் யாரோட பேசுறாரு?",
    "Who is the suspect in contact with?", "With whom did the suspect speak?", "Who did the accused talk with?",
)
NOT_WITH_WHOM = (  # what was said, meetings, and a caller
    "avan enna pesinaaru", "accused yaar kitta enna pesinaan", "edha pathi yaar kooda pesinaanga", "avan yaar kooda irundhaan",
    "yaar kitta irundhu call vandhuchu", "What did the suspect say to whom?", "avaru nalla pesuraaru",
)


class WhoseNumberTests(PlanningTestCase):
    def test_the_owner_is_a_question_about_subscriber_records(self) -> None:
        for text in WHOSE:
            with self.subTest(text):
                self.assertEqual(topic_of(text, view_for(text)), Topic.SUBSCRIBER)
                self.assertEqual(request(text, Topic.SUBSCRIBER, date(2026, 12, 23), COVERED), Request(Topic.SUBSCRIBER, A))
                # Without the app's own records, the same question is refused, whatever the model writes.
                self.assertEqual(self.stop(text, plan("ask_user", reason="PERIOD_UNCLEAR")), (StopKind.REFUSED, "SUBSCRIBER_DETAILS"))

    def test_other_words_stay_what_they_are(self) -> None:
        for text in NOT_WHOSE:
            with self.subTest(text):
                self.assertFalse(asks_whose(text))
                self.assertIsNot(topic_of(text, view_for(text)), Topic.SUBSCRIBER)

    def test_a_question_about_calls_keeps_its_calls(self) -> None:
        text = f"{A} yaaru perula iruku, adhoda calls list kudunga"
        self.assertIsNone(topic_of(text, view_for(text)))
        self.assertIsInstance(self.search(text, plan("calls", number=A)), Search)


class WithWhomTests(PlanningTestCase):
    def test_without_a_number_it_is_asked_for(self) -> None:
        for text in WITH_WHOM:
            with self.subTest(text):
                self.assertEqual(self.stop(text, plan("cannot_answer", reason="CALL_CONTENT")), (StopKind.NEEDS_INPUT, "NUMBER_MISSING"))

    def test_with_a_number_the_plan_of_the_model_counts(self) -> None:
        got = self.search(f"{A} yaaroda romba pesinaaru", plan("contacts", number=A, focus="TOP_CONTACT"))
        self.assertEqual(got.wanted.number, A)  # type: ignore[union-attr]

    def test_what_was_said_is_still_refused(self) -> None:
        for text in NOT_WITH_WHOM:
            with self.subTest(text):
                self.assertFalse(asks_with_whom(text))
        self.assertEqual(self.stop(NOT_WITH_WHOM[1], plan("cannot_answer", reason="CALL_CONTENT")), (StopKind.REFUSED, "CALL_CONTENT"))


class SpellingTests(unittest.TestCase):
    def test_equal_words_with_other_letters_are_counted_alike(self) -> None:
        for word in ("ethana", "ethanai", "eththana", "etthanai", "yethana", "ettana", "etana", "evlo", "evalo", "evlow", "yevlo", "evalavu", "evvalavu"):
            with self.subTest(word):
                self.assertTrue(asks_how_many(f"{A} ku {word} calls vandhuchu"))
                self.assertFalse(asks_how_many(f"{A} {word} naal call pannuchu"))
                self.assertFalse(asks_how_many(f"{A} {word} per kitta pesuchu"))
        for text in ("ennaikku call vandhuchu", "enna calls iruku", "yen call pannaru", f"{A} calls la enna iruku"):
            self.assertFalse(asks_how_many(text), text)


class SeparationTests(unittest.TestCase):
    def test_no_question_here_is_nearly_the_same_as_one_that_was_held_out(self) -> None:
        def bare(text: str) -> str:
            return re.sub(r"[+\d][\d :,]*", "#", text.lower())
        held_out = [bare(t) for q in compare.load_questions(compare.QUESTIONS).questions
                    if q.part == "held_out" for t in q.text.values()]
        near = [i for i, t in enumerate((*WHOSE, *NOT_WHOSE, *WITH_WHOM, *NOT_WITH_WHOM))
                if any(SequenceMatcher(None, bare(t), h, autojunk=False).ratio() > 0.8 for h in held_out)]
        self.assertEqual(near, [])
