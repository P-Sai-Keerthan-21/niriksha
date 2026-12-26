"""What code reads in a question: days, hours, direction and call type. No model, no database.

Every wrong reading that was once accepted has a test here.
"""

from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta
from typing import Any

from app.assistant import wording
from app.assistant.models import Understood
from app.assistant.reading import Unclear, read
from app.assistant.tools import Search, Stop, StopKind
from app.investigation.query_models import IST
from tests.test_assistant_planning import A, B, PlanningTestCase, plan

TODAY = date(2026, 12, 23)  # a Wednesday
COVERED = (datetime(2026, 3, 2, 9, tzinfo=IST), datetime(2026, 12, 23, 9, tzinfo=IST))


def days(text: str, covered: Any = COVERED) -> tuple[str | None, str | None] | str | None:
    found = read(text, TODAY, covered).days
    if found is None or isinstance(found, Unclear):
        return found and found.code
    first, last = (day and day.isoformat() for day in found)
    return first, last


def hours(text: str) -> tuple[str, str] | str | None:
    found = read(text, TODAY, COVERED).hours
    return found.code if isinstance(found, Unclear) else found


class DayTests(unittest.TestCase):
    def test_relative_days(self) -> None:
        for text, first, last in (
            ("Calls of N yesterday", "2026-12-22", "2026-12-22"),
            ("Calls today", "2026-12-23", "2026-12-23"),
            ("Calls the day before yesterday", "2026-12-21", "2026-12-21"),
            ("Calls 3 days ago", "2026-12-20", "2026-12-20"),
            ("Calls in the last 7 days", "2026-12-17", "2026-12-23"),
            ("Calls in the past seven days", "2026-12-17", "2026-12-23"),
            ("Calls last week", "2026-12-14", "2026-12-20"),
            ("Calls this week", "2026-12-21", "2026-12-23"),
            ("Calls last month", "2026-11-01", "2026-11-30"),
            ("Calls this month", "2026-12-01", "2026-12-23"),
            ("Calls last year", "2025-01-01", "2025-12-31"),
            ("Calls since yesterday", "2026-12-22", None),
            ("Calls until yesterday", None, "2026-12-22"),
        ):
            with self.subTest(text):
                self.assertEqual(days(text), (first, last))

    def test_relative_days_in_tamil(self) -> None:
        for text, first, last in (
            ("நேற்று வந்த அழைப்புகள்", "2026-12-22", "2026-12-22"),
            ("நேத்து calls", "2026-12-22", "2026-12-22"),
            ("nethu calls kaattunga", "2026-12-22", "2026-12-22"),
            ("netru vandha calls", "2026-12-22", "2026-12-22"),
            ("முந்தாநாள் அழைப்புகள்", "2026-12-21", "2026-12-21"),
            ("நேற்று முன்தினம் அழைப்புகள்", "2026-12-21", "2026-12-21"),
            ("mundhanaal calls", "2026-12-21", "2026-12-21"),
            ("இன்று அழைப்புகள்", "2026-12-23", "2026-12-23"),
            ("innikku calls", "2026-12-23", "2026-12-23"),
            ("கடந்த 7 நாட்களில் அழைப்புகள்", "2026-12-17", "2026-12-23"),
            ("kadandha 7 naal calls", "2026-12-17", "2026-12-23"),
            ("கடந்த வாரம் அழைப்புகள்", "2026-12-14", "2026-12-20"),
            ("pona vaaram calls", "2026-12-14", "2026-12-20"),
            ("இந்த மாதம் அழைப்புகள்", "2026-12-01", "2026-12-23"),
            ("2 நாட்களுக்கு முன் அழைப்புகள்", "2026-12-21", "2026-12-21"),
            ("rendu naalaikku munnadi calls", "2026-12-21", "2026-12-21"),
        ):
            with self.subTest(text):
                self.assertEqual(days(text), (first, last))

    def test_written_dates(self) -> None:
        one = ("2026-03-05", "2026-03-05")
        for text in ("on 5 March 2026", "on 05/03/2026", "on 5.3.2026", "on 5/3/26", "on 2026-03-05", "on March 5th, 2026",
                     "March 5 2026 annaikku", "2026 மார்ச் 5 அன்று", "மார்ச் 5, 2026 அன்று", "5 மார்ச் 2026", "on 5 March", "மார்ச் 5-ம் தேதி"):
            with self.subTest(text):
                self.assertEqual(days(text), one)

    def test_ranges(self) -> None:
        both = ("2026-03-02", "2026-03-04")
        for text in ("from 2 March to 4 March 2026", "between 2026-03-02 and 2026-03-04", "2 to 4 March 2026", "March 2-4, 2026",
                     "2026 மார்ச் 2 முதல் 2026 மார்ச் 4 வரை", "march 2 mudhal march 4 varai", "02/03/2026 - 04/03/2026"):
            with self.subTest(text):
                self.assertEqual(days(text), both)
        self.assertEqual(days("in March 2026"), ("2026-03-01", "2026-03-31"))
        self.assertEqual(days("மார்ச் மாதம்"), ("2026-03-01", "2026-03-31"))
        self.assertEqual(days("in 2026"), ("2026-01-01", "2026-12-31"))

    def test_open_ranges(self) -> None:
        self.assertEqual(days("after 2 March 2026"), ("2026-03-03", None))
        self.assertEqual(days("since 2 March 2026"), ("2026-03-02", None))
        self.assertEqual(days("before 2 March 2026"), (None, "2026-03-01"))
        self.assertEqual(days("until 2 March 2026"), (None, "2026-03-02"))
        self.assertEqual(days("after 5 pm on 2 March 2026"), ("2026-03-02", "2026-03-02"))

    def test_unclear_days_are_asked_for(self) -> None:
        for text in ("recent calls", "calls some days ago", "calls a few days ago", "calls on Monday", "calls at the weekend", "calls in the last 24 hours",
                     "on 31 February 2026", "on 2 March and 4 March 2026", "on 4 March to 2 March 2026", "சமீபத்திய அழைப்புகள்", "last week of March"):
            with self.subTest(text):
                self.assertEqual(days(text), "PERIOD_UNCLEAR")

    def test_a_missing_year_comes_from_the_imported_calls_or_is_asked_for(self) -> None:
        two_years = (datetime(2025, 2, 1, tzinfo=IST), datetime(2026, 4, 1, tzinfo=IST))
        self.assertEqual(days("on 5 March", two_years), "PERIOD_UNCLEAR")
        self.assertEqual(days("on 5 December", two_years), ("2025-12-05", "2025-12-05"))
        self.assertEqual(days("on 5 March", (None, None)), ("2026-03-05", "2026-03-05"))

    def test_words_that_name_no_period(self) -> None:
        for text in (f"On which day did {A} have the most calls?", "calls per day", "+919000000017 oda adhiga calls endha naal la irundhuchu?",
                     "What was the latest call?", "What may be missing?", "List 5 calls", "எந்த நாளில்", "calls of 1930"):
            with self.subTest(text):
                self.assertIsNone(days(text))


class HourTests(unittest.TestCase):
    def test_clear_hours(self) -> None:
        for text, found in (
            ("between 1 PM and 3 PM", ("13:00", "15:00")),
            ("between 1 and 3 pm", ("13:00", "15:00")),
            ("between 11 and 1 pm", ("11:00", "13:00")),
            ("between 11 pm and 4 am", ("23:00", "04:00")),
            ("between 1 a.m. and 3 a.m.", ("01:00", "03:00")),
            ("from 1:30 pm to 3:15 pm", ("13:30", "15:15")),
            ("between 22:00 and 23:30", ("22:00", "23:30")),
            ("between 00:00 and 05:00", ("00:00", "05:00")),
            ("from 9:00 to 17:00", ("09:00", "17:00")),
            ("from 1300 hrs to 1500 hrs", ("13:00", "15:00")),
            ("from 22:00 to 24:00", ("22:00", "00:00")),
            ("from 12 am to 6 am", ("00:00", "06:00")),
            ("from noon to 3 pm", ("12:00", "15:00")),
            ("from midnight to 5 am", ("00:00", "05:00")),
            ("after 10 pm", ("22:00", "00:00")),
            ("before 6 am", ("00:00", "06:00")),
            ("at night from 10 pm to 5 am", ("22:00", "05:00")),
        ):
            with self.subTest(text):
                self.assertEqual(hours(text), found)

    def test_clear_hours_in_tamil(self) -> None:
        for text, found in (
            ("மதியம் 1 மணி முதல் 3 மணி வரை", ("13:00", "15:00")),
            ("இரவு 11 மணி முதல் அதிகாலை 4 மணி வரை", ("23:00", "04:00")),
            ("காலை 9 மணி முதல் மாலை 5 மணி வரை", ("09:00", "17:00")),
            ("காலை 9 மணி முதல் 5 மணி வரை", ("09:00", "17:00")),
            ("மதியம் 1 மணில இருந்து 3 மணி வரை", ("13:00", "15:00")),
            ("madhiyam 1 mani la irundhu 3 mani varai", ("13:00", "15:00")),
            ("Night 11 mani la irundhu kaalaila 4 mani varaikkum", ("23:00", "04:00")),
            ("iravu 10 mani mudhal 6 mani varai", ("22:00", "06:00")),
            ("இரவு 10 மணிக்கு மேல்", ("22:00", "00:00")),
            ("iravu 10 manikku mela", ("22:00", "00:00")),
        ):
            with self.subTest(text):
                self.assertEqual(hours(text), found)

    def test_unclear_hours_are_asked_for(self) -> None:
        for text in ("between 1 and 3 o'clock", "from 1:00 to 3:00", "calls at night", "calls in the evening", "calls at 10 pm", "இரவு அழைப்புகள்",
                     "1 மணி முதல் 3 மணி வரை", "raathiri calls", "between 9 pm and 9 pm",
                     # A time that was named must never be left out of the search without a word.
                     "calls after 10", "calls before 6", "calls at 1 to 3", "calls from 1 to 3", "calls during the day", "calls in the daytime",
                     "இரவில் வந்த அழைப்புகள்", "நேற்று இரவில் அழைப்புகள்", "நள்ளிரவில் அழைப்புகள்"):
            with self.subTest(text):
                self.assertEqual(hours(text), "HOURS_UNCLEAR")

    def test_words_that_name_no_hours(self) -> None:
        for text in ("At what time was the last call?", "எத்தனை மணிக்கு?", "ethana manikku?", "How many calls between A and B?", "from 2 March to 4 March 2026",
                     "maalai", "Compare 2 and 3", "Show 10 calls", "இரவிச்சந்திரன் calls", "calls after 10 March 2026"):
            with self.subTest(text):
                self.assertIn(hours(text), (None, "HOURS_UNCLEAR") if text == "maalai" else (None,))

    def test_a_word_that_only_contains_noon_names_no_hours(self) -> None:
        """"Import" was read as "noon", so the officer was asked for a time of day."""
        for text in (
            "இறக்குமதியின்போது எத்தனை வரிசைகள் நிராகரிக்கப்பட்டன?",  # of the import
            "இறக்குமதியில் என்ன பிழைகள் உள்ளன?",
            "இறக்குமதியான கோப்புகள் எவை?",
            "ஏற்றுமதியின் வரிசைகள்",  # export
            "அனுமதியின்றி யார் பார்த்தார்?",  # permission
            "மதியின் எண் எது?", "மதியழகன் யாருடன் பேசினார்?",  # names
            "மதியரசன் யாருக்கு அழைத்தார்?",
            "இந்த file இறக்குமதியில எத்தனை rows reject ஆச்சு?",
            "Import pannumbodhu ethana rows reject aachu?",
            "Irakkumadhiyin podhu ethana varisai reject aachu?",
            "How many rows were rejected during the import?",
            "+919000000102 யாருடன் அதிகம் பேசியது?",
        ):
            with self.subTest(text):
                self.assertIsNone(hours(text))

    def test_noon_itself_is_still_read(self) -> None:
        for text, expected in (
            ("மதியம் 1 மணி முதல் 3 மணி வரை வந்த அழைப்புகள்", ("13:00", "15:00")),
            ("நேற்று மதியம் 2 மணிக்குப் பிறகு அழைப்புகள்", ("14:00", "00:00")),
            ("மதியானம் 1 மணி முதல் 3 மணி வரை calls", ("13:00", "15:00")),
            ("மதியம் 2 மணில இருந்து 4 மணி வரை calls", ("14:00", "16:00")),
            ("madhiyam 2 mani la irundhu 4 mani varai calls", ("14:00", "16:00")),
            ("இறக்குமதியான அழைப்புகளில் மதியம் 1 மணி முதல் 3 மணி வரை", ("13:00", "15:00")),
        ):
            with self.subTest(text):
                self.assertEqual(hours(text), expected)
        for text in ("மதிய அழைப்புகள்", "மதியத்தில் வந்த அழைப்புகள்", "மதியமும் பேசினார்களா?",
                     "மதியநேர அழைப்புகள்", "மதியவேளையில் வந்த அழைப்புகள்", "மதியம் calls காட்டுங்க",
                     "மதியப் பொழுதில் வந்த அழைப்புகள்", "மதியானத்தில் வந்த அழைப்புகள்",
                     "நேற்றுமதியம் 2 மணிக்குப் பிறகு அழைப்புகள்",  # one word: asked, not guessed
                     "madhiyam calls kaattunga", "Calls in the afternoon"):
            with self.subTest(text):
                self.assertEqual(hours(text), "HOURS_UNCLEAR")


class DirectionAndKindTests(unittest.TestCase):
    def direction(self, text: str) -> str | None:
        found = read(text, TODAY, COVERED).direction
        return found and found.value

    def test_direction_of_one_number(self) -> None:
        for text, wanted in (
            (f"How many calls did {A} receive?", "INCOMING"), (f"Calls received by {A}", "INCOMING"), (f"Calls received from {A}", "OUTGOING"),
            (f"Incoming calls of {A}", "INCOMING"), (f"Calls to {A}", "INCOMING"), (f"SMS sent to {A}", "INCOMING"), (f"Who called {A}?", "INCOMING"),
            (f"Calls placed by {A}", "OUTGOING"), (f"Calls made by {A}", "OUTGOING"), (f"Calls made to {A}", "INCOMING"), (f"Whom did {A} call?", "OUTGOING"),
            (f"Calls from {A}", "OUTGOING"), (f"Outgoing calls of {A}", "OUTGOING"), (f"How many calls did {A} make?", "OUTGOING"),
            (f"{A} எண்ணுக்கு வந்த அழைப்புகள்", "INCOMING"), (f"{A} ku vandha calls ethana", "INCOMING"), (f"{A} la irundhu pona calls", "OUTGOING"),
            (f"{A} எண்ணிலிருந்து சென்ற அழைப்புகள்", "OUTGOING"),
            (f"{A} எண்ணுக்கு எத்தனை அழைப்புகள் வந்தன?", "INCOMING"), (f"{A} எண்ணிலிருந்து எத்தனை அழைப்புகள் சென்றன?", "OUTGOING"),
        ):
            with self.subTest(text):
                self.assertEqual(self.direction(text), wanted)

    def test_no_direction(self) -> None:
        for text in (f"Calls of {A}", f"How many calls (incoming and outgoing) did {A} have?", "List calls made between 00:00 and 05:00",
                     f"Calls of {A} from 2 March 2026", f"{A} pona vaaram calls", f"{A} சென்ற வாரம் அழைப்புகள்", f"How many calls between {A} and {B}?"):
            with self.subTest(text):
                self.assertIsNone(self.direction(text))

    def test_who_called_whom(self) -> None:
        for text in (f"Calls from {A} to {B}", f"How often did {A} call {B}?", f"Did {B} receive calls from {A}?"):
            with self.subTest(text):
                self.assertEqual(read(text, TODAY, COVERED).caller, 0 if text.index(A) < text.index(B) else 1)

    def test_kind(self) -> None:
        for text, wanted in ((f"SMS of {A}", "SMS"), (f"text messages of {A}", "SMS"), (f"{A} குறுஞ்செய்திகள்", "SMS"), (f"voice calls of {A}", "VOICE"),
                             (f"calls of {A}", None), (f"calls and SMS of {A}", None)):
            with self.subTest(text):
                found = read(text, TODAY, COVERED).kind
                self.assertEqual(found and found.value, wanted)

    def test_conditions_that_no_search_supports(self) -> None:
        for text in (f"Calls of {A} longer than 5 minutes", f"Calls of {A} under 30 seconds", f"Contacts of {A} except 1930", f"{A} calls 10 நிமிடத்துக்கு மேல்"):
            with self.subTest(text):
                self.assertTrue(read(text, TODAY, COVERED).unsupported)
        self.assertFalse(read(f"Total minutes of {A}", TODAY, COVERED).unsupported)


class CheckedPlanTests(PlanningTestCase):
    """The wrong readings of 23 Dec 2026. A plan that differs from the question never searches."""

    def test_wrong_readings_are_refused(self) -> None:
        for question, fields, code in (
            (f"Calls of {A} between 1 PM and 3 PM", {"daily_from": "01:00", "daily_to": "03:00"}, "HOURS_MISMATCH"),
            (f"Calls of {A} between 22:00 and 23:30", {"daily_from": "10:00", "daily_to": "11:30"}, "HOURS_MISMATCH"),
            (f"Calls of {A} between 1 PM and 3 PM", {}, "HOURS_MISMATCH"),
            (f"Calls of {A} yesterday", {}, "PERIOD_MISMATCH"),
            (f"Calls of {A} yesterday", {"first_day": "2026-12-01", "last_day": "2026-12-01"}, "PERIOD_MISMATCH"),
            (f"Calls of {A} the day before yesterday", {"first_day": "2026-12-22", "last_day": "2026-12-22"}, "PERIOD_MISMATCH"),
            (f"Calls of {A} today", {"first_day": "2026-12-20", "last_day": "2026-12-20"}, "PERIOD_MISMATCH"),
            (f"Calls of {A} in the last 7 days", {"first_day": "2026-01-01", "last_day": "2026-12-31"}, "PERIOD_MISMATCH"),
            (f"{A} 2026 மார்ச் 5 அழைப்புகள்", {"first_day": "2026-03-09", "last_day": "2026-03-09"}, "PERIOD_MISMATCH"),
            (f"Calls of {A} on 5 March", {"first_day": "2024-03-05", "last_day": "2024-03-05"}, "PERIOD_MISMATCH"),
            (f"Show {A}’s calls", {"first_day": "2026-03-05", "last_day": "2026-03-05"}, "PERIOD_NOT_ASKED"),
            (f"How many calls did {A} receive?", {"direction": "OUTGOING"}, "DIRECTION_MISMATCH"),
            (f"How many calls did {A} receive?", {}, "DIRECTION_MISMATCH"),
            (f"Calls placed by {A}", {"direction": "INCOMING"}, "DIRECTION_MISMATCH"),
            (f"{A} ku vandha calls ethana", {"direction": "OUTGOING"}, "DIRECTION_MISMATCH"),
            (f"SMS of {A}", {}, "KIND_MISMATCH"),
            (f"SMS sent to {A}", {"direction": "INCOMING", "kind": "VOICE"}, "KIND_MISMATCH"),
            (f"Calls of {A}", {"direction": "INCOMING"}, "DIRECTION_NOT_ASKED"),
            (f"Calls of {A}", {"kind": "VOICE"}, "KIND_NOT_ASKED"),
        ):
            with self.subTest(question, **fields):
                self.refused_plan(question, plan("calls", number=A, **fields), code)

    def test_who_called_whom_is_compared(self) -> None:
        question = f"How often did {A} call {B}?"
        self.search(question, plan("number_summary", number=A, contact=B, direction="OUTGOING"))
        self.search(question, plan("number_summary", number=B, contact=A, direction="INCOMING"))
        self.refused_plan(question, plan("number_summary", number=A, contact=B, direction="INCOMING"), "DIRECTION_MISMATCH")
        self.refused_plan(question, plan("number_summary", number=A, contact=B), "DIRECTION_MISMATCH")

    def test_unclear_questions_are_asked_back(self) -> None:
        for question, code in ((f"Calls of {A} at night", "HOURS_UNCLEAR"), (f"Calls of {A} between 1 and 3 o'clock", "HOURS_UNCLEAR"),
                               (f"Recent calls of {A}", "PERIOD_UNCLEAR"), (f"Calls of {A} longer than 5 minutes", "UNSUPPORTED_CONDITION")):
            with self.subTest(question):
                kind, found = self.stop(question, plan("calls", number=A, daily_from="22:00", daily_to="05:00"))
                self.assertEqual((kind, found), (StopKind.NEEDS_INPUT, code))
                self.assertEqual(len(self.sent), 1)
        # A refusal of the whole question matters more than an unclear day in it.
        self.assertEqual(self.stop("What did they say recently?", plan("cannot_answer", reason="CALL_CONTENT")), (StopKind.REFUSED, "CALL_CONTENT"))

    def test_the_model_is_told_what_was_read(self) -> None:
        self.search(f"Calls of {A} yesterday between 1 PM and 3 PM", plan(
            "calls", number=A, first_day="2026-12-22", last_day="2026-12-22", daily_from="13:00", daily_to="15:00"))
        last = self.sent[0][-1]["content"]
        for part in ("2026-12-22", "13:00", "15:00"):
            self.assertIn(part, last)

    def test_what_code_cannot_confirm_is_named(self) -> None:
        # Code can read this ending now, so nothing has to be checked by the officer.
        found = self.search(f"{A} எண்ணை அழைத்தவை", plan("calls", number=A, direction="INCOMING"))
        self.assertEqual(found.unchecked, ())
        # "called" is there, but not who. Named also if the plan leaves the direction out.
        for direction in ("INCOMING", None):
            found = self.search(f"{A}: people called from the shop", plan("calls", number=A, direction=direction))
            self.assertEqual(found.unchecked, ("direction",))
        self.assertEqual(self.search(f"Calls of {A}", plan("calls", number=A)).unchecked, ())

    def test_every_stop_has_its_own_text(self) -> None:
        for code in ("PERIOD_UNCLEAR", "HOURS_UNCLEAR", "DIRECTION_UNCLEAR", "UNSUPPORTED_CONDITION"):
            self.assertNotIn("not understood", wording.reason(code).text)

    def test_one_night_runs_into_the_next_day(self) -> None:
        # Not 3 March 00:00-04:00, which is the night before.
        found = self.search(f"Calls of {A} on 3 March 2026 from 11 pm to 4 am", plan(
            "calls", number=A, first_day="2026-03-03", last_day="2026-03-03", daily_from="23:00", daily_to="04:00"))
        assert found.wanted is not None
        self.assertEqual((found.wanted.start, found.wanted.end), (datetime(2026, 3, 3, 23, tzinfo=IST), datetime(2026, 3, 4, 4, tzinfo=IST)))
        self.assertIsNone(found.wanted.model_dump()["daily_from"])
        shown = Understood.of(found)
        self.assertEqual((str(shown.first_day), str(shown.last_day), str(shown.daily_from), str(shown.daily_to)),
                         ("2026-03-03", "2026-03-04", "23:00:00", "04:00:00"))


if __name__ == "__main__":
    unittest.main()
