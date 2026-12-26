"""Who called whom, in English, Tamil, Tamil with English words and Tamil in English letters.

All numbers and questions are invented. The Tamil was written without a Tamil speaker, whose
review is still open. The questions came from a review of the grammar, not from the held-out
set; the last test keeps them apart from it.
"""

from __future__ import annotations

import re
import unittest
from datetime import UTC, date, datetime
from difflib import SequenceMatcher

from app.assistant import wording
from app.assistant.reading import Unclear, read
from app.assistant.tools import StopKind
from scripts import compare_models as compare
from tests.test_assistant_planning import PlanningTestCase, plan

TODAY = date(2026, 3, 20)
COVERED = (datetime(2026, 3, 1, tzinfo=UTC), datetime(2026, 3, 20, tzinfo=UTC))
A, B = "9000000301", "9000000302"
IN, OUT, NONE, ASK = "INCOMING", "OUTGOING", None, "DIRECTION_UNCLEAR"

ONE_NUMBER = (
    # Tamil
    (f"{A} எண்ணுக்கு மார்ச் 5 அன்று டயல் செய்த நபர்கள் யாவர்?", IN),
    (f"யாரெல்லாம் {A}-ஐ தொடர்பு கொண்டார்கள்?", IN),
    (f"{A} எண்ணிற்கு கிடைத்த குறுஞ்செய்திகளைக் காட்டு", IN),
    (f"{A} பெற்ற அழைப்புகளின் பட்டியல்", IN),
    (f"{A} ஆல் அழைக்கப்பட்ட எண்கள் எவை?", OUT),
    (f"{A} எண்ணுக்கு நேற்றிலிருந்து செய்யப்பட்ட அழைப்புகள் எத்தனை?", IN),
    (f"{A} எண்ணிலிருந்து இரவு 10 மணிக்கு வந்த அழைப்புகள் எவை?", OUT),
    (f"{A} யாரிடமிருந்து அதிக அழைப்புகளைப் பெற்றது?", IN),
    (f"{A} யாரை அதிக முறை அழைத்துள்ளது?", OUT),
    (f"யாரை {A} இரவு 9 மணிக்குப் பிறகு கூப்பிட்டது?", OUT),
    (f"{A} அனுப்பிய குறுஞ்செய்திகள் யாருக்குச் சென்றன?", OUT),
    (f"{A} எண்ணின் உள்வரும் அழைப்புகள் வேண்டாம், வெளிச்செல்லும் அழைப்புகளை மட்டும் காட்டு", OUT),
    (f"{A} எண்ணிலிருந்து வந்த அழைப்புகளை எடுத்தவர்கள் யார்?", OUT),
    (f"{A} அழைப்பு விடுத்த எண்களைத் தருக", OUT),
    # Tamil with English words
    (f"{A} dial பண்ணின numbers எல்லாம் குடுங்க", OUT),
    (f"{A} நேத்து யாருக்கெல்லாம் phone பண்ணிருக்காங்க?", OUT),
    (f"{A}-க்கு ring பண்ணினது யாரு?", IN),
    (f"{A} phone-க்கு வந்த SMS எத்தனை?", IN),
    (f"{A}-ல இருந்து இன்னைக்கு வந்த calls காட்டுங்க", OUT),
    (f"{A} attend பண்ண calls எத்தனை?", IN),
    (f"{A}-ல இருந்து receive பண்ண calls list", OUT),
    (f"{A}-க்கு missed call குடுத்தவங்க யாரு?", IN),
    (f"{A} யாருக்கு missed call குடுத்தாரு?", OUT),
    (f"{A} கிட்ட இருந்து யாருக்கெல்லாம் call போயிருக்கு?", OUT),
    (f"10 மணியிலிருந்து 12 மணி வரை {A}-க்கு யாரும் call பண்ணலையா?", IN),
    (f"{A} receive பண்ணது வேண்டாம், dial பண்ணது மட்டும் போதும்", OUT),
    (f"{A}-ஓட outgoing வேணாம், incoming மட்டும்", IN),
    (f"{A}-க்கு phone அடிச்சவங்க list", IN),
    (f"யாருக்கு {A}-ல இருந்து SMS போச்சு?", OUT),
    (f"{A}-ஐ call பண்ண numbers", IN),
    (f"{A}-க்கு காலை 10 மணியிலிருந்து போன் வந்ததா", IN),
    (f"{A}-ல இருந்து யாருக்கு SMS வந்தது", OUT),
    # Tamil in English letters, in different spellings
    (f"{A} ku nethu call vandhuchaa", IN),
    (f"{A} ku nethu call vanthucha", IN),
    (f"{A} la irundhu yaaruku ellam msg pochu", OUT),
    (f"{A} ah yaar koopitanga", IN),
    (f"{A} oda number ku sms anupunadhu yaaru", IN),
    (f"{A} number ku edhavadhu call vandirukka", IN),
    (f"{A} nambarukku yaar yaar call panninaanga", IN),
    (f"{A} eduththa calls evlo", IN),
    (f"{A} phone pannadhu yaarukku", OUT),
    (f"yaaru kitta irundhu {A} ku phone varudhu", IN),
    (f"{A} kitta irundhu enna calls vandhuchu", OUT),
    (f"{A} ku march 4 la irundhu call pannirukanga", IN),
    (f"march 2 la irundhu {A} panna calls", OUT),
    (f"{A} ku yaarum sms anupalaya", IN),
    (f"{A} yaarukku adhigama phone pannirukaaru", OUT),
    # English
    (f"Which numbers rang {A} on 4 March?", IN),
    (f"Numbers dialled by {A} after 9 pm", OUT),
    (f"Calls answered by {A}", IN),
    (f"Whom was {A} calling on 6 March?", OUT),
    (f"Do not show incoming calls of {A}, only what it dialled", OUT),
    (f"How many calls did {A} get?", IN),
    (f"Calls that came to {A}", IN),
    (f"Calls that went out from {A}", OUT),
    (f"{A} எண்ணைத் தொடர்பு கொண்டவர்கள் யார்?", IN), (f"{A} யாரைத் தொடர்பு கொண்டது?", OUT),
    (f"{A} எண்ணுக்கு யார் யார் அடிக்கடி அழைக்கிறார்கள்?", IN), (f"{A} எண் யாருக்கு அடிக்கடி அழைக்கிறது?", OUT),
    (f"{A} எண்ணுக்கு எந்த நாளில் அதிக அழைப்புகள் வந்தன?", IN),
    (f"{A} எண்ணிலிருந்து கடைசியாக எப்போது அழைப்பு சென்றது?", OUT), (f"{A} nethu night calls pannicha", OUT),
    (f"{A} வந்து யாருக்கு அதிகமா call பண்ணுது?", OUT), (f"{A} எங்க இருந்து call பண்ணாரு?", OUT),
    (f"{A} engerundhu call pannaru", OUT), (f"{A} கால் பண்ணின numbers", OUT), (f"{A} க்கு கால் வந்த நாட்கள்", IN),
    (f"{A} எண்ணிலிருந்து அழைப்புகளைப் பெற்ற எண்கள்", OUT), (f"{A} எண்ணிலிருந்து வந்த அழைப்புகளைப் பெற்றவர்", OUT),
    (f"{A} எண்ணுக்கு அழைப்பு விடுத்த எண்கள்", IN), (f"{A} miss பண்ண calls", IN),
    (f"Who contacted {A} on 5 March?", IN), (f"Did anyone call {A}?", IN), (f"Who has been calling {A}?", IN),
    (f"Whom did {A} call most?", OUT), (f"Did {A} text anyone?", OUT), (f"When did {A} last receive a call?", IN),
)
NEITHER = (  # the question names no direction, or both: all calls are meant
    f"{A} எண்ணில் பதிவான அழைப்புகள் எத்தனை?", f"{A} யாருடன் அதிகம் பேசியுள்ளார்?",
    f"{A} எண்ணுக்கு மார்ச் 3 முதல் மார்ச் 8 வரை உள்ள அழைப்புகள்",
    f"{A} எண்ணின் உள்வரும், வெளிச்செல்லும் அழைப்புகள் எத்தனை?",
    f"{A}-க்கு call details அனுப்புங்க", f"எனக்கு {A} calls எல்லாம் அனுப்புங்க",
    f"{A} calls-ஐ filter பண்ணி காட்டுங்க", f"{A} வந்து யார் கூட அதிகமா பேசுறாரு?",
    f"போன வாரம் {A}-க்கு எத்தனை calls பதிவாகி இருக்கு?",
    f"{A} காலை 10 மணியிலிருந்து போன்ல பேசின calls", f"{A}-ல incoming அதிகமா outgoing அதிகமா?",
    f"{A} யார் பேர்ல இருக்கு?",
    f"enaku {A} call list venum", f"{A} pathi details eduthu kudunga", f"{A} pona vaaram calls ethana",
    f"kaalaila 9 mani la irundhu 11 mani varai {A} calls iruka", f"{A} kooda yaar pesinanga march 4 la irundhu",
    f"{A} calls ah check panni sollunga", f"{A} கூட பேசின numbers-ஐ order பண்ணுங்க",
    f"{A} யாருடன் அடிக்கடி தொடர்பு கொள்கிறது?", f"{A} yaar kooda romba call pannuraaru",
    f"{A} வச்சு யாராவது scam பண்ணாங்களா?", f"{A} calls table pannunga",
    f"How many calls were made and received by {A}?", f"Calls made or received by {A}",
    f"SMS sent and received by {A}", f"Has {A} received or made any calls?",
    f"{A} தொடர்பு கொண்ட எண்களை அதிகம் முதல் குறைவு வரை வரிசைப்படுத்து", f"{A} உடன் அடிக்கடி பேசிய ஐந்து எண்கள்",
    f"{A} எண்ணுடன் தொடர்பில் இருந்த எண்கள்", f"{A} எண்ணுடன் அதிக அழைப்புகள் வைத்திருந்த எண்கள்",
    f"{A} அதிகமா contact பண்ண numbers", f"{A} romba contact panna number edhu",
    f"{A} எண் மொத்தம் எவ்வளவு நேரம் பேசியது?", f"{A} எண்ணின் அழைப்புகளைத் தேதி வாரியாகத் தொகுத்துக் காட்டு",
    f"{A} எண்ணுக்கான அழைப்புகளின் விவரம்", f"{A} எண்ணைப் பற்றி சொல்லுங்கள்",
    f"{A} எண் குறித்த அழைப்பு விவரங்கள் கிடைத்துள்ளனவா?", f"{A} எண்ணின் பதிவுகள் எந்தக் கோப்பிலிருந்து வந்தன?",
    f"{A} data endha file la irundhu vandhuchu", f"{A} பற்றி வந்த அழைப்பு பதிவுகளைக் காட்டு",
    f"{A} yaar kitta ellam pesinaar", f"{A} romba neram pesina call edhu", f"{A} oda calls ellam eduthu podunga",
    f"{A} ku nethu night edhavadhu call irundhucha", f"Who was in contact with {A}?", f"Everyone {A} spoke to",
    f"Calls to or from {A}", f"Incoming and outgoing calls of {A}", f"Calls for {A}",
    f"How many calls did {A} have?",
)
UNCLEAR = (  # who called is left out: the officer has to say it
    f"{A} call பண்ணவங்க யார்?", f"{A}-க்கு நேத்து போன்ல பேசினது யாரு?", f"{A} sms anupinavanga yaar",
    f"{A} வந்த calls காட்டுங்க", f"{A} yaar call pannanga",
    f"{A} எண்ணில் எந்த நாளில் அதிக அழைப்புகள் வந்தன?", f"{A} எண்ணின் கடைசி அழைப்பு எப்போது வந்தது?",
    f"{A} number use panni call pannunadhu yaaru",
)
TWO_NUMBERS = (  # which of the two called; None: calls between them, whoever called
    (f"{A} எண்ணை {B} எத்தனை முறை அழைத்தது?", 1), (f"{A}-க்கு {B} கிட்ட இருந்து வந்த calls", 1),
    (f"{A}-ஐ நேத்துல இருந்து {B} 10 மணிக்கு call பண்ணாரா?", 1), (f"{A} ku {B} call pannara", 1),
    (f"{A} la irundhu {B} ku pona calls", 0), (f"{A} ஆல் {B} அழைக்கப்பட்டதா?", 0),
    (f"{A} calls {B}-ல இருந்து எத்தனை வந்துச்சு?", 1), (f"{A}-க்கு call பண்ணது {B}-ஆ?", 1),
    (f"{A} அழைத்தது {B} எண்ணையா?", 0), (f"{A} {B} ku ethana sms anupichu", 0),
    (f"{A} 5 pm la irundhu 6 pm varai {B} ku evlo calls pannuchu", 0),
    (f"Calls from {A} to {B}", 0), (f"Did {B} ring {A}?", 0),
    (f"{A}-க்கும் {B}-க்கும் நடுவுல எத்தனை calls?", None), (f"{A} {B} kooda pesinara", None),
    (f"Calls from {A} to {B} and vice versa", None), (f"Did {A} call {B} or the other way round?", None),
    (f"{A}, {B} எண்களுக்கு இடையே யார் அதிகம் அழைத்தார்கள்?", None),
    (f"{A} மற்றும் {B} எண்களுக்கு இடையேயான அழைப்புகள்", None),
    (f"{A} எண்ணிலிருந்து {B} எண்ணுக்கு அனுப்பப்பட்ட SMS", 0), (f"{B} எண்ணை {A} அழைத்ததா?", 1),
    (f"{A} எண்ணும் {B} எண்ணும் பேசிக்கொண்ட அழைப்புகள்", None), (f"{A} um {B} um pesuna calls", None),
    (f"{A} {B} calls", None), (f"{A} {B} -kku call pannicha", 0),
    (f"{A} எண்ணிற்கு {B} எண்ணிலிருந்து வந்த அழைப்புகள்", 1), (f"Show calls {A} made to {B}", 0),
    (f"Did {B} answer calls from {A}?", 1),
)


def direction(text: str) -> str | None:
    found = read(text, TODAY, COVERED).direction
    return found.code if isinstance(found, Unclear) else found and found.value


class ReadingTests(unittest.TestCase):
    def test_incoming_and_outgoing(self) -> None:
        for text, wanted in ONE_NUMBER:
            with self.subTest(text):
                self.assertEqual(direction(text), wanted)

    def test_a_question_about_all_calls_gets_no_direction(self) -> None:
        for text in NEITHER:
            with self.subTest(text):
                self.assertIsNone(direction(text))

    def test_what_is_left_open_is_asked(self) -> None:
        for text in UNCLEAR:
            with self.subTest(text):
                self.assertEqual(direction(text), ASK)

    def test_two_numbers(self) -> None:
        for text, wanted in TWO_NUMBERS:
            with self.subTest(text):
                found = read(text, TODAY, COVERED)
                self.assertEqual((found.caller, found.direction), (wanted, None))

    def test_two_numbers_without_a_caller_are_asked(self) -> None:
        for text in (f"{A} {B} call பண்ணாங்க", f"{A}, {B} இவங்கள்ல யாரு யாருக்கு அதிகமா call பண்ணாங்க?"):
            with self.subTest(text):
                self.assertEqual((read(text, TODAY, COVERED).caller, direction(text)), (None, ASK))


class PlanningTests(PlanningTestCase):
    def test_all_calls_are_never_searched_for_one_direction(self) -> None:
        self.refused_plan(f"{A} பண்ண calls list", plan("calls", number=A), "DIRECTION_MISMATCH")
        self.refused_plan(f"{A} ku yaar SMS anuppinanga?", plan("contacts", number=A, kind="SMS"), "DIRECTION_MISMATCH")
        got = self.search(f"{A} ku yaar SMS anuppinanga?", plan("contacts", number=A, kind="SMS", direction=IN))
        self.assertEqual((got.wanted.direction, got.unchecked), (IN, ()))  # type: ignore[union-attr]

    def test_an_unclear_direction_is_asked_whatever_the_model_says(self) -> None:
        for given in (IN, OUT, None):
            self.assertEqual(self.stop(f"{A} call பண்ணவங்க யார்?", plan("contacts", number=A, direction=given)),
                             (StopKind.NEEDS_INPUT, ASK))
        self.assertNotIn("not understood", wording.reason(ASK).text)

    def test_a_refusal_comes_first(self) -> None:
        self.assertEqual(self.stop(f"{A} call பண்ணவங்க யார்?", plan("cannot_answer", reason="SUBSCRIBER_DETAILS")),
                         (StopKind.REFUSED, "SUBSCRIBER_DETAILS"))


class SeparationTests(unittest.TestCase):
    def test_no_question_here_is_nearly_the_same_as_one_that_was_held_out(self) -> None:
        """Only the positions in this file are shown, never a text that was held out."""
        def bare(text: str) -> str:
            return re.sub(r"[+\d][\d :,]*", "#", text.lower())
        held_out = [bare(t) for q in compare.load_questions(compare.QUESTIONS).questions
                    if q.part == "held_out" for t in q.text.values()]
        ours = [t for t, _ in (*ONE_NUMBER, *TWO_NUMBERS)] + [*NEITHER, *UNCLEAR]
        near = [i for i, t in enumerate(ours)
                if any(SequenceMatcher(None, bare(t), h, autojunk=False).ratio() > 0.8 for h in held_out)]
        self.assertEqual(near, [])
