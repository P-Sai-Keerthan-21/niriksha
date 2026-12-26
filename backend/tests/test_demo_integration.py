"""The demonstration dataset against its own answer key, from the folder to the report."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any

from scripts import make_demo_data

from tests import test_auth_integration as base
from tests.test_cases_integration import CaseTestCase

setUpModule = base.setUpModule


class DemoTests(CaseTestCase):
    def load(self, folder: Path, crime_number: str) -> tuple[str, dict[str, list[int]]]:
        case = self.new_case(crime_number=crime_number, incident_date="2026-03-12")
        self.expect(200, self.io, "POST", f"/cases/{case}/folder", path=str(folder))
        files = self.expect(200, self.io, "GET", f"/cases/{case}/evidence")
        ready = [f["id"] for f in files if f["category"] in ("CDR", "IPDR", "CAF", "BANK_STATEMENT")]
        self.expect(204, self.io, "POST", f"/cases/{case}/evidence/confirm", evidence_ids=ready)
        counts = {}
        for evidence in ready:
            run = self.expect(200, self.io, "POST", f"/cases/{case}/evidence/{evidence}/import", replace_earlier_version=False)
            self.assertEqual(run["status"], "SUCCEEDED", run)
            counts[run["original_filename"]] = [run["rows_imported"], run["rows_rejected"]]
        return case, counts

    def test_everything_planted_is_found(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            target = Path(raw)
            expected: Any = make_demo_data.main(target)
            before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in target.rglob("*") if p.is_file()}
            a, counts = self.load(target / "CASE_A", "SYN-101/2026")
            b, counts_b = self.load(target / "CASE_B", "SYN-102/2026")
            key = expected["case_a"]
            self.assertEqual((counts, counts_b), (key["files"], expected["case_b"]["files"]))

            caller = key["caller"]
            profile = self.expect(200, self.io, "POST", f"/cases/{a}/profile", number=caller["number"])
            self.assertEqual((profile["calls"]["calls"], profile["calls"]["outgoing"], profile["calls"]["unique_contacts"]),
                             (caller["calls"], caller["outgoing"], caller["contacts"]))
            [top] = self.expect(200, self.io, "POST", f"/cases/{a}/queries/contacts", number=caller["number"])["results"][:1]
            self.assertEqual((top["contact"], top["calls"]), tuple(caller["top_contact"]))
            self.assertEqual(profile["subscribers"][0]["subscriber_name"], "Synthetic Caller")

            leads = self.expect(200, self.io, "POST", f"/cases/{a}/indicators", rules={})["leads"]
            found: dict[str, set[str]] = {}
            for lead in leads:
                self.assertTrue(lead["records"], "every lead names its records")
                found.setdefault(lead["type"], set()).add(lead["subject"])
            for kind, subjects in key["leads"].items():
                self.assertEqual(found[kind], set(subjects), kind)
            self.assertIn("CALL_NEAR_PAYMENT", found)

            links: dict[str, set[str]] = {}
            for link in self.expect(200, self.io, "GET", f"/cases/{a}/links"):
                self.assertEqual([c["crime_number"] for c in link["other_cases"]], ["SYN-102/2026"])
                links.setdefault(link["entity_type"], set()).add(link["value"])
            for kind, values in key["links_with_case_b"].items():
                self.assertLessEqual(set(values), links[kind], kind)

            for language in ("en", "ta"):
                report = self.expect(201, self.io, "POST", f"/cases/{a}/documents", template="CASE_REPORT", language=language)
                text = self.expect(200, self.io, "GET", f"/cases/{a}/documents/{report['id']}/preview")["text"]
                for name in key["files"]:
                    self.assertIn(name, text)
            scan = expected["scan"]
            [picture] = [f for f in self.expect(200, self.io, "GET", f"/cases/{a}/evidence") if f["processing_status"] == "NEEDS_OCR"]
            self.assertEqual(picture["original_filename"], scan["file"])
            read = self.expect(200, self.io, "POST", f"/cases/{a}/evidence/{picture['id']}/ocr")
            if not read["finished"]:
                self.expect(200, self.io, "POST", f"/cases/{a}/evidence/{picture['id']}/ocr/review", corrections=[])
            self.expect(204, self.io, "POST", f"/cases/{a}/evidence/confirm", evidence_ids=[picture["id"]])
            run = self.expect(200, self.io, "POST", f"/cases/{a}/evidence/{picture['id']}/import", replace_earlier_version=False)
            self.assertEqual((run["status"], run["rows_imported"], run["rows_rejected"]), ("SUCCEEDED", scan["rows"], 0), run)
            paid = self.expect(200, self.io, "POST", f"/cases/{a}/transactions", account=scan["account"])
            self.assertEqual((paid["credit_paise"], paid["debit_paise"]), (scan["credit_paise"], scan["debit_paise"]))
            after = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in target.rglob("*") if p.is_file()}
            self.assertEqual(after, before, "the evidence was changed")


if __name__ == "__main__":
    unittest.main()
