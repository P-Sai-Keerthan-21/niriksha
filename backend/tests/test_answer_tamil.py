"""Tamil statements: the same values as in English, and nothing left in English."""

from __future__ import annotations

import re
import unittest
from datetime import datetime, time

from app.investigation.answer_models import CallFacts, Metric
from app.investigation.answer_text import describe_calculation, describe_facts
from app.investigation.query_models import IST, CallFilter, Direction, Kind

A, B = "+919000000001", "+919000000002"
FULL = CallFilter(number=A, contact=B, direction=Direction.INCOMING, kind=Kind.VOICE, start=datetime(2026, 3, 2, tzinfo=IST),
                  end=datetime(2026, 3, 4, tzinfo=IST), daily_from=time(13), daily_to=time(15))


def values(text: str) -> list[str]:
    return re.findall(r"\+?\d(?:[\d:-]*\d)?", text)


class TamilStatementTests(unittest.TestCase):
    def test_every_metric_has_a_tamil_name(self) -> None:
        samples = {Metric.FIRST_CALL_AT: datetime(2026, 3, 2, 9, tzinfo=IST), Metric.LAST_CALL_AT: datetime(2026, 3, 2, 9, tzinfo=IST),
                   Metric.TOP_CONTACT: B, Metric.BUSIEST_DAY: datetime(2026, 3, 2).date()}
        for metric in Metric:
            for wanted in (CallFilter(), CallFilter(number=A), FULL):
                with self.subTest(metric, wanted=wanted):
                    english = describe_calculation(metric, samples.get(metric, 6), wanted)
                    tamil = describe_calculation(metric, samples.get(metric, 6), wanted, "ta")
                    self.assertEqual(sorted(values(tamil)), sorted(values(english)), "no value may change")
                    self.assertNotRegex(tamil.replace("IST", "").replace("SMS", ""), "[A-Za-z]")
                    self.assertRegex(tamil, "[\u0b80-\u0bff]")

    def test_every_field_has_a_tamil_name(self) -> None:
        facts = CallFacts(calling_number=A, called_number=B, started_at=datetime(2026, 3, 2, 9, tzinfo=IST), duration_seconds=60, call_type="SMS_IN",
                          imei="1" * 15, imsi="2" * 15, cell_id="C1", tower_location="Anna Nagar").stated()
        english, tamil = describe_facts(facts, ["x.csv:L4"]), describe_facts(facts, ["x.csv:L4"], "ta")
        self.assertEqual(sorted(values(tamil)), sorted(values(english)))
        self.assertIn("x.csv:L4", tamil)
        self.assertIn("Anna Nagar", tamil, "text of the evidence is never translated")
        rest = re.sub(r"x\.csv:L4|Anna Nagar|SMS|IST|IMEI|IMSI|C1", "", tamil)
        self.assertNotRegex(rest, "[A-Za-z]")

    def test_english_is_unchanged(self) -> None:
        self.assertEqual(describe_calculation(Metric.CALLS, 6, CallFilter(number=A)), f"In the imported records, number of calls: 6. Searched: number {A}.")


if __name__ == "__main__":
    unittest.main()
