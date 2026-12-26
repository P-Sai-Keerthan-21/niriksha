"""CDR import over HTTP on a throwaway PostgreSQL database: prototype steps 7 and 8."""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import unittest
from pathlib import Path
from unittest import mock
from uuid import UUID, uuid4

from psycopg import errors

from app.db.session import user_transaction
from app.investigation import service
from tests import test_auth_integration as base
from tests.test_cases_integration import CaseTestCase
from tests.test_cdr_parser import BENCHMARK, HEADER, ROW, changed
from tests.test_file_types import BANK

setUpModule = base.setUpModule


def cdr(*rows: str, above: str = "IST") -> str:
    return "\n".join([above, HEADER, *rows]) + "\n"


def calls(count: int, second: int = 0) -> list[str]:
    return [changed(call_datetime=f"2026-03-02 {n // 3600:02}:{n // 60 % 60:02}:{n % 60:02}", duration_sec=str(second))
            for n in range(count)]


class ImportTests(CaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.case = self.new_case()

    def put(self, name: str, content: str | bytes) -> None:
        (self.folder / name).write_bytes(content if isinstance(content, bytes) else content.encode())

    def confirm(self, name: str) -> str:
        """Scan, confirm the newest version of the file and return its id."""
        linked = self.expect(200, self.io, "GET", f"/cases/{self.case}")["evidence_folder"]
        if linked:
            self.expect(200, self.io, "POST", f"/cases/{self.case}/scan")
        else:
            self.link(self.case)
        rows = [e for e in self.expect(200, self.io, "GET", f"/cases/{self.case}/evidence") if e["relative_path"] == name]
        evidence = max(rows, key=lambda e: e["ingested_at"])["id"]
        self.expect(204, self.io, "POST", f"/cases/{self.case}/evidence/confirm", evidence_ids=[evidence])
        return evidence

    def run_import(self, evidence: str, code: int = 200, **body: bool) -> dict:  # type: ignore[type-arg]
        # json={} on purpose: the body is required.
        response = self.http.post(f"/cases/{self.case}/evidence/{evidence}/import", headers=self.io, json=body)
        self.assertEqual(response.status_code, code, response.text)
        return response.json()

    def import_file(self, name: str, content: str | bytes, **body: bool) -> dict:  # type: ignore[type-arg]
        self.put(name, content)
        return self.run_import(self.confirm(name), **body)

    def listed(self, run: str, what: str = "calls") -> list[dict]:  # type: ignore[type-arg]
        return self.expect(200, self.io, "GET", f"/cases/{self.case}/imports/{run}/{what}?limit=500")

    def status(self, evidence: str) -> str:
        return next(e["processing_status"] for e in self.expect(200, self.io, "GET", f"/cases/{self.case}/evidence")
                    if e["id"] == evidence)

    def sql(self, statement: str, *values: object) -> list[tuple]:  # type: ignore[type-arg]
        with base.admin.owner_connection(base.OWNER, base.ACCESS.database) as db:
            return db.execute(statement, values).fetchall()  # type: ignore[arg-type]

    def stored(self) -> tuple[int, int]:
        return self.sql("SELECT (SELECT count(*) FROM app.cdr_records WHERE case_id = %s), "
                        "(SELECT count(*) FROM app.import_rejects WHERE case_id = %s)", self.case, self.case)[0]


class SummaryTests(ImportTests):
    def test_benchmark_is_stored_exactly_and_traces_back_to_its_lines(self) -> None:
        self.put("SYN_CDR_A.csv", BENCHMARK.read_bytes())
        evidence = self.confirm("SYN_CDR_A.csv")
        before = self.snapshot()
        summary = self.run_import(evidence)
        self.assertEqual(self.snapshot(), before, "the original must be untouched")
        self.assertEqual({k: summary[k] for k in summary if k not in ("id", "started_at", "finished_at")}, {
            "case_id": self.case, "evidence_id": evidence, "original_filename": "SYN_CDR_A.csv",
            "relative_path": "SYN_CDR_A.csv", "source_sha256": hashlib.sha256(BENCHMARK.read_bytes()).hexdigest(),
            "record_type": "CDR", "parser_version": "CDR_1", "imported_by": self.user_id, "status": "SUCCEEDED", "failure_code": None,
            "failure_fields": [], "header_row": 3, "rows_read": 16, "rows_imported": 16, "rows_rejected": 0,
            "rows_duplicate": 0, "warning_count": 0, "warnings": {}, "reject_reasons": {}, "sample_rejects": [],
            "superseded_by": None})
        self.assertLess(summary["started_at"], summary["finished_at"])
        self.assertEqual(self.status(evidence), "PROCESSED")
        lines = BENCHMARK.read_text(encoding="utf-8").splitlines()
        records = self.listed(summary["id"])
        self.assertEqual([r["source_row"] for r in records], list(range(4, 20)))
        for record in records:
            self.assertEqual(",".join(record["source_values"]), lines[record["source_row"] - 1])
            self.assertEqual(record["evidence_id"], evidence)
        # Q1 and Q5 of the benchmark, straight from the stored rows.
        subject = "+919000000001"
        self.assertEqual(self.sql(
            "SELECT count(*) FILTER (WHERE (started_at AT TIME ZONE 'Asia/Kolkata')::date = '2026-03-02'), "
            "sum(duration_seconds) FILTER (WHERE '+919000000002' IN (calling_number, called_number)) "
            "FROM app.cdr_records WHERE case_id = %s AND %s IN (calling_number, called_number)", self.case, subject), [(6, 1725)])

    def test_summary_counts_every_line_and_shows_no_content(self) -> None:
        good = calls(3)
        summary = self.import_file("a.csv", cdr(
            good[0], good[0], changed(call_datetime="SECRET"), changed(duration_sec="-1"), good[1], "",
            *[changed(called_number=f"90000XX{n}") for n in range(5)], changed(imei="1"), "Total 9"))
        self.assertEqual((summary["rows_read"], summary["rows_imported"], summary["rows_rejected"], summary["rows_duplicate"]), (12, 3, 8, 1))
        self.assertEqual(summary["reject_reasons"], {"DUPLICATE_ROW": 1, "INVALID_DURATION": 1, "INVALID_PHONE_NUMBER": 5,
                                                     "INVALID_TIMESTAMP": 1, "WRONG_COLUMN_COUNT": 1})
        self.assertEqual((summary["warnings"], summary["warning_count"]), ({"EMPTY_LINE": 1, "IMEI_INVALID": 1}, 2))
        self.assertEqual([(r["source_row"], r["reason"]) for r in summary["sample_rejects"]], [
            (4, "DUPLICATE_ROW"), (5, "INVALID_TIMESTAMP"), (6, "INVALID_DURATION"), (9, "INVALID_PHONE_NUMBER"),
            (10, "INVALID_PHONE_NUMBER"), (11, "INVALID_PHONE_NUMBER"), (15, "WRONG_COLUMN_COUNT")])
        rejects = self.listed(summary["id"], "rejects")
        self.assertEqual(len(rejects), 9)
        self.assertEqual(rejects[0], {"source_row": 4, "reason": "DUPLICATE_ROW", "field": None, "duplicate_of": 3})
        self.assertNotRegex(json.dumps([summary, rejects]), "SECRET|90000XX")
        self.assertEqual(self.sql("SELECT source_values->>2 FROM app.import_rejects WHERE run_id = %s AND source_row = 5",
                                  summary["id"]), [("SECRET",)], "the refused text itself is kept in the database")
        self.assertEqual(self.expect(200, self.io, "GET", f"/cases/{self.case}/imports"), [summary])
        page = self.expect(200, self.io, "GET", f"/cases/{self.case}/imports/{summary['id']}/rejects?limit=2&offset=1")
        self.assertEqual([r["source_row"] for r in page], [5, 6])
        self.expect(422, self.io, "GET", f"/cases/{self.case}/imports/{summary['id']}/calls?limit=501")

    def test_unusable_files_fail_with_a_code_and_can_be_confirmed_again(self) -> None:
        missing = cdr(ROW).replace("called_number", "remarks")
        for name, content, code, fields in (
            ("missing.csv", missing, "MISSING_COLUMN", ["called_number"]),
            ("header only.csv", cdr(), "NO_VALID_ROWS", []),
            ("order.csv", cdr(changed(call_datetime="03/04/2026 10:00:00"), changed(call_datetime="03/25/2026 10:00:00")), "DATE_ORDER_UNCLEAR", []),
            ("bytes.csv", cdr(ROW).encode() + b"\n" * 70_000 + b"\xe9 \x81\n", "ENCODING_NOT_SUPPORTED", []),
        ):
            with self.subTest(name):
                summary = self.import_file(name, content)
                self.assertEqual((summary["status"], summary["failure_code"], summary["failure_fields"], summary["rows_read"]),
                                 ("FAILED", code, fields, 0))
                self.assertEqual(self.status(summary["evidence_id"]), "FAILED")
        self.assertEqual(self.stored(), (0, 0), "a failed file leaves no records")
        summary = self.import_file("all bad.csv", cdr(changed(duration_sec="x")))
        self.assertEqual((summary["failure_code"], summary["rows_read"], summary["rows_rejected"]), ("NO_VALID_ROWS", 1, 1))
        self.assertEqual(self.stored(), (0, 1), "but its refused lines are kept")
        again = self.confirm("all bad.csv")
        self.run_import(again)
        self.assertEqual(len(self.expect(200, self.io, "GET", f"/cases/{self.case}/imports")), 6)

    def test_legacy_encoding_is_read_with_a_warning(self) -> None:
        summary = self.import_file("old.csv", cdr(changed(tower_location="CAFÉ")).encode("cp1252"))
        self.assertEqual(summary["warnings"], {"ENCODING_ASSUMED": 1})
        self.assertEqual(self.listed(summary["id"])[0]["tower_location"], "CAFÉ")

    def test_import_is_audited_once_with_counts_only_and_nothing_is_logged(self) -> None:
        with self.assertLogs(level=logging.DEBUG) as logs:
            logging.getLogger("tn.test").info("start")
            summary = self.import_file("SECRETNAME.csv", cdr(*calls(3), changed(duration_sec="x")))
            self.import_file("bad.csv", "Subject 9000000001\n" + cdr(ROW).replace("duration_sec", "z"))
        self.assertNotRegex("\n".join(logs.output), r"900000000|SECRETNAME|SYN-TOWER")
        events = self.sql("SELECT outcome, metadata, target_id::text FROM app.audit_events "
                          "WHERE case_id = %s AND action = 'EVIDENCE_IMPORTED' ORDER BY seq", self.case)
        self.assertEqual(events[0], ("SUCCESS", {
            "to_status": "PROCESSED", "parser_version": "CDR_1", "read_count": 4, "imported_count": 3, "rejected_count": 1,
            "duplicate_count": 0, "warning_count": 0, "replaced_earlier": False}, summary["evidence_id"]))
        self.assertEqual((len(events), events[1][0], events[1][1]["failure_code"]), (2, "FAILED", "MISSING_COLUMN"))


class RepeatTests(ImportTests):
    def test_only_confirmed_files_with_known_records_are_imported(self) -> None:
        self.put("a.csv", cdr(ROW))
        self.put("other.csv", "colour,shape,size\nred,round,1\nblue,square,2\n")
        self.link(self.case)
        self.run_import(self.inventory(self.case)["a.csv"]["id"], 409)
        self.assertIn("bank statements", self.run_import(self.confirm("other.csv"), 409)["detail"])
        self.run_import(str(uuid4()), 403)
        self.assertEqual(self.expect(200, self.io, "GET", f"/cases/{self.case}/imports"), [])

    def test_the_same_content_is_never_imported_twice(self) -> None:
        summary = self.import_file("a.csv", cdr(*calls(3)))
        self.run_import(summary["evidence_id"], 409)
        self.expect(409, self.io, "POST", f"/cases/{self.case}/evidence/confirm", evidence_ids=[summary["evidence_id"]])
        self.put("copy.csv", cdr(*calls(3)))
        copy = self.confirm("copy.csv")
        self.assertEqual(self.run_import(copy, 409)["code"], "conflict")
        self.assertEqual((self.stored(), self.status(copy)), ((3, 0), "CONFIRMED"))
        self.case = self.new_case()  # another case is independent
        self.assertEqual(self.import_file("a.csv", cdr(*calls(3)))["rows_imported"], 3)

    def test_a_changed_file_replaces_the_earlier_version_only_when_asked(self) -> None:
        first = self.import_file("a.csv", cdr(*calls(3)))
        self.put("a.csv", cdr(*calls(4)))
        second = self.confirm("a.csv")
        self.assertEqual(self.run_import(second, 409)["code"], "earlier_version_imported")
        summary = self.run_import(second, replace_earlier_version=True)
        self.assertEqual((summary["rows_imported"], summary["warnings"]), (4, {}))
        old = self.expect(200, self.io, "GET", f"/cases/{self.case}/imports/{first['id']}")
        self.assertEqual((old["superseded_by"], old["rows_imported"]), (summary["id"], 3))
        self.assertEqual(len(self.listed(first["id"])), 3, "the earlier records stay on file")
        # A replacement that fails must leave the earlier version in force.
        failed = self.import_file("a.csv", cdr(changed(duration_sec="x")), replace_earlier_version=True)
        self.assertEqual(failed["status"], "FAILED")
        self.assertIsNone(self.expect(200, self.io, "GET", f"/cases/{self.case}/imports/{summary['id']}")["superseded_by"])

    def test_calls_that_another_file_also_contains_are_reported(self) -> None:
        self.import_file("a.csv", cdr(*calls(3)))
        summary = self.import_file("b.csv", cdr(*calls(5)[2:]))
        self.assertEqual((summary["rows_imported"], summary["warnings"]), (3, {"CALL_ALSO_IN_OTHER_FILE": 1}))

    def test_a_file_changed_before_or_during_the_import_leaves_nothing(self) -> None:
        self.put("a.csv", cdr(*calls(5)))
        evidence = self.confirm("a.csv")
        self.put("a.csv", cdr(*calls(6)))
        self.assertEqual(self.run_import(evidence)["failure_code"], "EVIDENCE_CHANGED")

        self.put("b.csv", cdr(*calls(5)))
        evidence = self.confirm("b.csv")
        real, counted = service.imports.insert_records, []

        def edit_after_check(path: Path, sha256: str) -> str:
            encoding = check(path, sha256)
            self.put("b.csv", cdr(*calls(6)))
            return encoding

        def insert(*args: object) -> None:
            real(*args)  # type: ignore[arg-type]
            counted.append(len(args[-1]))  # type: ignore[arg-type]

        check = service.check_file
        with mock.patch.object(service, "check_file", edit_after_check), \
                mock.patch.object(service.imports, "insert_records", insert), mock.patch.object(service, "IMPORT_BATCH", 2):
            self.assertEqual(self.run_import(evidence)["failure_code"], "EVIDENCE_CHANGED")
        self.assertGreater(sum(counted), 0, "rows were written before the change was noticed")
        self.assertEqual(self.stored(), (0, 0))

    def test_missing_file_changes_nothing(self) -> None:
        self.put("a.csv", cdr(ROW))
        evidence = self.confirm("a.csv")
        (self.folder / "a.csv").unlink()
        self.assertEqual(self.run_import(evidence, 409)["code"], "evidence_unavailable")
        self.assertEqual(self.status(evidence), "CONFIRMED")

    def test_an_interrupted_import_rolls_back_and_can_be_repeated(self) -> None:
        self.put("a.csv", cdr(*calls(9)))
        evidence = self.confirm("a.csv")
        real, counted = service.imports.insert_records, []

        def crash(*args: object) -> None:
            real(*args)  # type: ignore[arg-type]
            counted.append(1)
            if len(counted) == 3:
                raise ZeroDivisionError

        with mock.patch.object(service.imports, "insert_records", crash), mock.patch.object(service, "IMPORT_BATCH", 2), \
                self.assertRaises(ZeroDivisionError):
            self.run_import(evidence)
        self.assertEqual((self.stored(), self.status(evidence)), ((0, 0), "CONFIRMED"))
        self.assertEqual(self.expect(200, self.io, "GET", f"/cases/{self.case}/imports"), [])
        self.assertEqual(self.run_import(evidence)["rows_imported"], 9)

    def test_parallel_imports_store_the_file_once(self) -> None:
        self.put("a.csv", cdr(*calls(200)))
        self.put("copy.csv", cdr(*calls(200)))
        ids = [self.confirm("a.csv"), self.confirm("copy.csv")] * 3
        codes: list[int] = []
        barrier = threading.Barrier(len(ids))

        def work(evidence: str) -> None:
            barrier.wait()
            codes.append(self.http.post(f"/cases/{self.case}/evidence/{evidence}/import", headers=self.io, json={}).status_code)

        threads = [threading.Thread(target=work, args=(i,)) for i in ids]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
        self.assertEqual(sorted(codes), [200] + [409] * 5)
        self.assertEqual(self.stored(), (200, 0))

    def test_a_file_in_use_by_an_import_is_reported_as_busy(self) -> None:
        self.put("a.csv", cdr(ROW))
        evidence = self.confirm("a.csv")
        with base.admin.owner_connection(base.OWNER, base.ACCESS.database) as db, db.transaction():
            db.execute("SELECT 1 FROM app.evidence WHERE id = %s FOR UPDATE", (evidence,))
            self.assertIn("right now", self.run_import(evidence, 409)["detail"])


class IsolationTests(ImportTests):
    def test_other_officers_and_other_cases_reach_nothing(self) -> None:
        summary = self.import_file("a.csv", cdr(*calls(2), "x"))
        name, _ = self.new_user()
        mine, run, evidence = self.case, summary["id"], summary["evidence_id"]
        other_case = self.new_case()
        self.link(other_case)
        stranger = self.login(name, base.SECOND)
        for session, case in ((stranger, mine), (self.admin, mine), (self.io, other_case)):
            for path in (f"imports/{run}", f"imports/{run}/calls", f"imports/{run}/rejects"):
                self.expect(403, session, "GET", f"/cases/{case}/{path}")
            self.expect(403, session, "POST", f"/cases/{case}/evidence/{evidence}/import", replace_earlier_version=False)
        stranger_id = UUID(self.expect(200, stranger, "GET", "/auth/session")["user_id"])
        for user in (stranger_id, None):
            with user_transaction(base.POOL, user) as db:  # without any help from the service
                for table in ("import_runs", "cdr_records", "import_rejects"):
                    self.assertEqual(db.execute(f"SELECT count(*) FROM app.{table}").fetchone(), (0,))  # type: ignore[arg-type]

    def test_a_completed_import_cannot_be_altered_by_the_application(self) -> None:
        summary = self.import_file("a.csv", cdr(*calls(2)))
        run, user = summary["id"], UUID(self.user_id)
        key = "case_id, evidence_id, run_id"
        for error, statement in (
            (errors.InsufficientPrivilege, "DELETE FROM app.cdr_records"),
            (errors.InsufficientPrivilege, "UPDATE app.cdr_records SET duration_seconds = 1"),
            (errors.InsufficientPrivilege, "DELETE FROM app.import_rejects"),
            (errors.InsufficientPrivilege, "UPDATE app.import_rejects SET reason = 'NOTHING'"),
            (errors.InsufficientPrivilege, "DELETE FROM app.import_runs"),
            (errors.InsufficientPrivilege, f"UPDATE app.import_runs SET source_sha256 = '{'0' * 64}'"),
            (errors.CheckViolation, "UPDATE app.import_runs SET rows_read = 3, rows_rejected = 1"),
            (errors.CheckViolation, "UPDATE app.import_runs SET warnings = '{\"X\": 1}'"),
            (errors.InsufficientPrivilege, f"INSERT INTO app.cdr_records ({key}, source_row, calling_number, called_number, started_at, "
             f"source_values) SELECT {key}, 99, '123', '456', now(), '[]' FROM app.cdr_records LIMIT 1"),
            (errors.InsufficientPrivilege, "INSERT INTO app.import_rejects (run_id, case_id, source_row, reason, source_values) "
             "SELECT id, case_id, 99, 'NOTHING', '[]' FROM app.import_runs"),
        ):
            with self.subTest(statement[:60]), self.assertRaises(error), user_transaction(base.POOL, user) as db:
                db.execute(statement)  # type: ignore[arg-type]
        self.assertEqual(self.expect(200, self.io, "GET", f"/cases/{self.case}/imports/{run}"), summary)

    def test_the_database_refuses_counts_that_do_not_match(self) -> None:
        self.put("a.csv", cdr(ROW))
        evidence = self.confirm("a.csv")
        with self.assertRaises(errors.CheckViolation), user_transaction(base.POOL, UUID(self.user_id)) as db:
            run = db.execute("INSERT INTO app.import_runs (case_id, evidence_id, source_sha256, parser_version, imported_by, started_at) "
                             "SELECT case_id, id, sha256, 'CDR_1', ingested_by, now() FROM app.evidence WHERE id = %s RETURNING id",
                             (evidence,)).fetchone()
            db.execute("UPDATE app.import_runs SET status = 'SUCCEEDED', finished_at = now(), rows_read = 1, rows_imported = 1 "
                       "WHERE id = %s", run)


if __name__ == "__main__":
    unittest.main()
