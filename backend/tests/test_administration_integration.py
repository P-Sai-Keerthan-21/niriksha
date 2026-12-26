"""Audit log and anonymised export for administrators. Synthetic data only."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import unittest
from pathlib import Path

from tests import test_auth_integration as base
from tests.test_analysis_integration import BANK, CAF, IPDR
from tests.test_cdr_import_integration import ImportTests, cdr
from tests.test_query_integration import A, B, call

setUpModule = base.setUpModule


class AdministrationTests(ImportTests):
    def test_audit_is_listed_filtered_and_checked(self) -> None:
        page = self.expect(200, self.admin, "GET", "/admin/audit?limit=5")
        self.assertEqual(len(page["events"]), 5)
        self.assertGreater(page["total"], 5)
        seqs = [e["seq"] for e in page["events"]]
        self.assertEqual(seqs, sorted(seqs, reverse=True))
        created = self.expect(200, self.admin, "GET", "/admin/audit?action=CASE_CREATED")
        self.assertEqual({e["action"] for e in created["events"]}, {"CASE_CREATED"})
        self.assertIn(self.case, {e["case_id"] for e in created["events"]})
        check = self.expect(200, self.admin, "GET", "/admin/audit/verify")
        self.assertEqual((check["intact"], check["first_problem"]), (True, None))

    def test_audit_export_can_be_checked_on_its_own(self) -> None:
        export = self.expect(200, self.admin, "POST", "/admin/audit/export")
        content = Path(export["path"]).read_bytes()
        self.assertEqual(hashlib.sha256(content).hexdigest(), export["sha256"])
        rows = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
        self.assertEqual((len(rows), export["intact"]), (export["events"], True))
        for before, after in zip(rows, rows[1:], strict=False):
            self.assertEqual(before["entry_hash"], after["prev_hash"])
        self.assertEqual(rows[-1]["action"], "AUDIT_EXPORTED")

    def test_only_administrators_may_use_it(self) -> None:
        for method, path in (("GET", "/admin/audit"), ("GET", "/admin/audit/verify"), ("POST", "/admin/audit/export"), ("POST", "/admin/anonymised-export")):
            with self.subTest(path):
                self.expect(403, self.io, method, path)

    def test_anonymised_export_names_nobody(self) -> None:
        for name, content in (("a.csv", cdr(call(A, B, "2026-03-02 10:00:00"))), ("b.csv", IPDR), ("c.csv", CAF), ("d.csv", BANK)):
            self.import_file(name, content)
        first, second = (self.expect(200, self.admin, "POST", "/admin/anonymised-export") for _ in range(2))
        text = Path(first["path"]).read_text(encoding="utf-8")
        secrets = {A, B, A[3:], B[3:], self.case, "2026-03"}
        for table, columns in (("caf_records", "phone, subscriber_name, address, email, id_number, imei, alternate_phone"),
                               ("bank_records", "account_number, description, reference, counterparty_account, counterparty_name"),
                               ("ipdr_records", "subscriber, host(public_ip), host(private_ip), host(destination_ip), imei, imsi")):
            for row in self.sql(f"SELECT {columns} FROM app.{table} WHERE case_id = %s", self.case):
                secrets |= {str(value) for value in row if value is not None and len(str(value)) > 3}
        for secret in secrets:
            self.assertNotIn(secret.lower(), text.lower(), "something identifying was left")
        records = [json.loads(line) for line in text.splitlines()]
        self.assertEqual({r["type"] for r in records}, {"CDR", "IPDR", "CAF", "BANK_STATEMENT"})
        self.assertEqual(sum(first["records"].values()), len(records))
        codes = lambda path: {r["calling"] for r in map(json.loads, Path(path).read_text().splitlines()) if r["type"] == "CDR"}  # noqa: E731
        payments = [r for r in records if r["type"] == "BANK_STATEMENT"]
        self.assertEqual(sorted(p["credit_rupees"] or p["debit_rupees"] for p in payments), [510, 15000, 30000, 50000], "two digits of an amount are kept")
        self.assertTrue(all(r["started_at"][14:19] in ("00:00", "15:00", "30:00", "45:00") for r in records if "started_at" in r))
        self.assertFalse(codes(first["path"]) & codes(second["path"]), "two exports must not be linkable")

    def test_cases_in_an_export_cannot_be_connected(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, "2026-03-02 10:00:00")))
        self.case = self.new_case()
        self.import_file("a.csv", cdr(call(A, B, "2026-03-02 10:00:00")))
        export = self.expect(200, self.admin, "POST", "/admin/anonymised-export")
        calls = [json.loads(line) for line in Path(export["path"]).read_text().splitlines()]
        self.assertGreaterEqual(len(calls), 2)
        self.assertEqual(len({c["calling"] for c in calls if c["type"] == "CDR"}), len({c["case"] for c in calls if c["type"] == "CDR"}))

    def test_the_database_itself_refuses_an_investigator(self) -> None:
        from uuid import UUID

        from psycopg import errors

        from app.db.session import user_transaction
        for statement in ("SELECT * FROM app.anonymised_records(repeat('x', 40))", "SELECT app.first_broken_audit_event()"):
            with self.subTest(statement), self.assertRaises(errors.InsufficientPrivilege), user_transaction(base.POOL, UUID(self.user_id)) as db:
                db.execute(statement)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
