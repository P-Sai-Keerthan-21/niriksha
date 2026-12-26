"""Which numbers, dates and words a drafted sentence may contain. No database."""

from __future__ import annotations

import unittest
from datetime import date, datetime, time

from pydantic import TypeAdapter, ValidationError

from app.investigation.answer_models import CallFacts, Claim
from app.investigation.answer_text import Allowed, judges
from app.investigation.query_models import IST

NUMBER = "+919000000002"


class WordingTests(unittest.TestCase):
    def test_values_are_recognised_in_usual_notations(self) -> None:
        allowed = Allowed([NUMBER, datetime(2026, 3, 2, 21, 5, 7, tzinfo=IST), 6, "TWR 12"], ["CDR_2025.csv"])
        allowed.add_duration(1725)
        for text in ("6 calls", "+91 90000 00002", "90000-00002", "09000000002", "9000000002 6 times", "2026-03-02", "02/03/2026", "2.3.2026",
                     "2 March 2026", "2nd Mar", "March 2, 2026", "on 2026-03-02 at 21:05:07", "9:05 pm", "21:05", "28 min 45 s", "1,725 s",
                     "tower TWR 12", "CDR_2025.csv:L44 says 6", "௬ calls", "no value at all", "2026-03-02T21:05:07"):
            with self.subTest(text):
                self.assertTrue(allowed.covers(text))

    def test_every_other_value_is_noticed(self) -> None:
        allowed = Allowed([NUMBER, datetime(2026, 3, 2, 21, 5, 7, tzinfo=IST), 6], ["CDR_2025.csv"])
        for text in ("7 calls", "16 calls", "6.5 calls", "66", "+919000000003", "9000000002 7 times", "90000000021", "2026-03-03", "2025-03-02",
                     "3 March", "2 April 2026", "2026-13-02", "9:05 am", "21:06", "21:05:08", "௭ calls", "7calls", "x7", "2025", "½", "6²", "Ⅶ", "2 calls",
                     "CDR_2024.csv", "L44"):
            with self.subTest(text):
                self.assertFalse(allowed.covers(text))
        self.assertTrue(Allowed([date(2026, 3, 2), time(5, 0)]).covers("2026-03-02 05:00"))

    def test_words_that_judge_or_guess(self) -> None:
        for text in ("He is guilty", "This proves contact", "a Fraudster", "probably the same person", "the gang", "SUSPICIOUS", "because of the loan"):
            self.assertTrue(judges(text), text)
        for text in ("6 calls were recorded", "Tower GANGAVALLI", "The first call was outgoing", "Improved list"):
            self.assertFalse(judges(text), text)


class ModelTests(unittest.TestCase):
    def test_facts_cannot_be_empty_or_null(self) -> None:
        for facts in ({}, {"duration_seconds": None}, {"imei": "1", "imsi": None}, {"duration_seconds": "5"}, {"duration_seconds": True},
                      {"duration_seconds": -1}, {"note": "x"}, {"started_at": "2026-03-02"}):
            with self.subTest(facts), self.assertRaises(ValidationError):
                CallFacts(**facts)
        self.assertEqual(CallFacts(calling_number="90000 00002").stated(), {"calling_number": NUMBER})

    def test_values_must_fit_the_metric(self) -> None:
        claim: TypeAdapter = TypeAdapter(Claim)  # type: ignore[type-arg]

        def parse(metric: str, value: object, **wanted: object) -> object:
            return claim.validate_python({"kind": "CALCULATED_SUMMARY", "text": "x", "filter": wanted, "metric": metric, "value": value})

        for metric, value in (("CALLS", 6), ("TOP_CONTACT", NUMBER), ("BUSIEST_DAY", "2026-03-02"), ("FIRST_CALL_AT", "2026-03-02T00:40")):
            parse(metric, value, number=NUMBER)
            for wrong in ("many", -1, None, 1.5, True):
                with self.subTest(metric=metric, wrong=wrong), self.assertRaises(ValidationError):
                    parse(metric, wrong, number=NUMBER)
        with self.assertRaises(ValidationError):
            parse("CONTACTS", 1)
        with self.assertRaises(ValidationError):
            claim.validate_python({"kind": "OBSERVED_FACT", "text": "a fact without fields"})


if __name__ == "__main__":
    unittest.main()
