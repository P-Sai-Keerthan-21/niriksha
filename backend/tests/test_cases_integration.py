"""Prototype steps 1 to 6 over HTTP: login, case, folder, scan, inventory, confirm."""

from __future__ import annotations

import hashlib
import re
import tempfile
import threading
import unittest
from pathlib import Path
from uuid import uuid4

from tests import test_auth_integration as base
from tests.test_file_types import BANK, CDR, SAMPLES

setUpModule = base.setUpModule  # the same throwaway database set-up

NEW_CASE = {"crime_number": "SYN-7/2026", "incident_date": "2026-12-01", "station": "Synthetic Station",
            "district": "Synthetic District", "description": "செயற்கை வழக்கு"}


class CaseTestCase(base.AuthTestCase):
    def setUp(self) -> None:
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.name, self.user_id = self.new_user()
        self.io = self.login(self.name, base.SECOND)

    def new_case(self, **changes: str) -> str:
        return self.expect(201, self.io, "POST", "/cases", **{**NEW_CASE, **changes})["id"]

    def link(self, case: str) -> dict:  # type: ignore[type-arg]
        return self.expect(200, self.io, "POST", f"/cases/{case}/folder", path=str(self.folder))

    def inventory(self, case: str) -> dict[str, dict]:  # type: ignore[type-arg]
        return {e["relative_path"]: e for e in self.expect(200, self.io, "GET", f"/cases/{case}/evidence")}

    def snapshot(self) -> dict[str, tuple[bytes, int]]:
        return {str(p): (p.read_bytes(), p.stat().st_mtime_ns) for p in self.folder.rglob("*") if p.is_file()}


class CaseRouteTests(CaseTestCase):
    def test_prototype_steps_two_to_six(self) -> None:
        for name, (content, *_rest) in SAMPLES.items():
            (self.folder / name).write_bytes(content)
        before = self.snapshot()
        case = self.new_case()
        result = self.link(case)
        self.assertEqual(result, {"new": len(SAMPLES), "unchanged": 0, "changed": [], "missing": [], "unreadable": []})
        inventory = self.inventory(case)
        self.assertEqual(set(inventory), set(SAMPLES))
        for name, (content, file_type, status, category, reason) in SAMPLES.items():
            row = inventory[name]
            with self.subTest(name):
                self.assertEqual((row["file_type"], row["processing_status"], row["category"], row["status_reason"]),
                                 (file_type, status, category, reason))
                self.assertEqual((row["sha256"], row["size_bytes"]), (hashlib.sha256(content).hexdigest(), len(content)))
        chosen = inventory["cdr.csv"]["id"]
        self.expect(204, self.io, "POST", f"/cases/{case}/evidence/confirm", evidence_ids=[chosen])
        self.launch()  # everything but the session survives a restart
        self.io = self.login(self.name, base.SECOND)
        after = self.inventory(case)
        self.assertEqual({n for n, e in after.items() if e["processing_status"] == "CONFIRMED"}, {"cdr.csv"})
        self.expect(409, self.io, "POST", f"/cases/{case}/folder", path=str(self.folder.parent))
        self.assertEqual(self.expect(200, self.io, "POST", f"/cases/{case}/evidence/{chosen}/verify"), {"matches_original": True})
        self.assertEqual(self.snapshot(), before, "the evidence folder must be untouched")

    def test_rescan_reports_new_changed_missing_and_unreadable_files(self) -> None:
        import _winapi

        for name in ("same.csv", "edited.csv", "removed.csv", "locked.csv"):
            (self.folder / name).write_text(CDR + name, encoding="utf-8")
        case = self.new_case()
        self.link(case)
        (self.folder / "edited.csv").write_text(BANK, encoding="utf-8")
        (self.folder / "removed.csv").unlink()
        (self.folder / "added.csv").write_text(BANK, encoding="utf-8")
        generic_read, open_existing = 0x80000000, 3
        handle = _winapi.CreateFile(str(self.folder / "locked.csv"), generic_read, 0, 0, open_existing, 0, 0)
        try:
            result = self.expect(200, self.io, "POST", f"/cases/{case}/scan")
        finally:
            _winapi.CloseHandle(handle)
        self.assertEqual(result, {"new": 2, "unchanged": 1, "changed": ["edited.csv"], "missing": ["removed.csv"],
                                  "unreadable": [{"relative_path": "locked.csv", "reason": "CANNOT_BE_READ"}]})
        rows = [e for e in self.expect(200, self.io, "GET", f"/cases/{case}/evidence") if e["relative_path"] == "edited.csv"]
        self.assertEqual(len(rows), 2, "the earlier version stays on record")

    def test_confirming_is_all_or_nothing_and_refuses_files_that_need_ocr(self) -> None:
        for name in ("cdr.csv", "scan.pdf", "empty.csv"):
            (self.folder / name).write_bytes(SAMPLES[name][0])
        case = self.new_case()
        self.link(case)
        rows = self.inventory(case)
        for other in ("scan.pdf", "empty.csv"):
            self.expect(409, self.io, "POST", f"/cases/{case}/evidence/confirm",
                        evidence_ids=[rows["cdr.csv"]["id"], rows[other]["id"]])
        self.expect(403, self.io, "POST", f"/cases/{case}/evidence/confirm", evidence_ids=[rows["cdr.csv"]["id"], str(uuid4())])
        self.assertEqual(self.inventory(case)["cdr.csv"]["processing_status"], "REGISTERED")
        self.expect(422, self.io, "POST", f"/cases/{case}/evidence/confirm", evidence_ids=[])

    def test_record_type_can_be_corrected(self) -> None:
        (self.folder / "x.csv").write_text(CDR, encoding="utf-8")
        case = self.new_case()
        self.link(case)
        evidence = self.inventory(case)["x.csv"]["id"]
        self.expect(204, self.io, "POST", f"/cases/{case}/evidence/{evidence}/category", category="IPDR")
        self.assertEqual(self.inventory(case)["x.csv"]["category"], "IPDR")
        self.assertEqual(self.expect(200, self.io, "POST", f"/cases/{case}/scan")["unchanged"], 1)
        self.assertEqual(self.inventory(case)["x.csv"]["category"], "IPDR", "a rescan must keep the correction")

    def test_every_case_route_refuses_strangers_and_administrators(self) -> None:
        (self.folder / "x.csv").write_text(CDR, encoding="utf-8")
        case = self.new_case()
        self.link(case)
        evidence = self.inventory(case)["x.csv"]["id"]
        other_name, other_id = self.new_user()
        stranger = self.login(other_name, base.SECOND)
        bodies = {"/status": {"status": "CLOSED"}, "/folder": {"path": str(self.folder)}, "/assignments": {"user_id": other_id},
                  "/confirm": {"evidence_ids": [evidence]}, "/category": {"category": "CAF"},
                  "/import": {"replace_earlier_version": False}, "/number-summary": {"number": "9000000001"},
                  "/contacts": {"number": "9000000001"}, "/calls": {"kind": "SMS"}, "/days": {"kind": "SMS"},
                  "/answers/verify": {"claims": []}, "/assistant/questions": {"question": "List calls"}, "/shared-numbers": {"start": "2026-01-01T00:00"}, "/record-sources": {"record_ids": [str(uuid4())]},
                  "/conversations": {"title": "x"}, "/conversations/{conversation_id}": {"title": "x"}, "/questions": {"question": "x"},
                  "/ocr/review": {"corrections": []}, "/feedback": {"message_id": str(uuid4()), "rating": "HELPFUL"}, "/cases/{case_id}": {"station": "x"},
                  "/profile": {"number": "9000000001"}, "/timeline": {"limit": 1}, "/transactions": {"limit": 1}, "/indicators": {"types": ["SHARED_IP"]},
                  "/sources": {"record_type": "CDR", "record_ids": [str(uuid4())]}, "/documents": {"template": "CASE_REPORT", "language": "en", "fields": {}}}
        paths = self.http.app.openapi()["paths"]  # type: ignore[attr-defined]
        routes = [(p, m) for p, item in paths.items() for m in item if "{case_id}" in p]
        self.assertGreaterEqual(len(routes), 25)
        for path, method in routes:
            ids = {"case_id": case, "evidence_id": evidence, "user_id": other_id}
            url = re.sub(r"\{(\w+)\}", lambda m: str(ids.get(m[1], uuid4())), path)
            body = next((b for end, b in bodies.items() if path.endswith(end)), {})
            for who, session in (("stranger", stranger), ("administrator", self.admin)):
                with self.subTest(path=path, method=method, who=who):
                    self.assertEqual(self.expect(403, session, method, url, **body)["code"], "not_permitted")
        self.expect(403, self.admin, "GET", "/cases")
        self.expect(403, self.admin, "POST", "/cases", **NEW_CASE)
        self.assertEqual(self.expect(200, stranger, "GET", "/cases"), [])

    def test_assignment_over_http(self) -> None:
        case = self.new_case()
        name, colleague = self.new_user()
        listed = self.expect(200, self.io, "GET", "/investigators")
        self.assertIn(colleague, {c["id"] for c in listed})
        self.assertNotIn(self.user_id, {c["id"] for c in listed})
        self.expect(204, self.io, "POST", f"/cases/{case}/assignments", user_id=colleague)
        session = self.login(name, base.SECOND)
        self.assertEqual([c["id"] for c in self.expect(200, session, "GET", "/cases")], [case])
        self.assertEqual([a["user_id"] for a in self.expect(200, session, "GET", f"/cases/{case}/assignments")], [colleague])
        self.expect(204, self.io, "POST", f"/cases/{case}/assignments/{colleague}/revoke")
        self.expect(403, session, "GET", f"/cases/{case}")

    def test_cases_are_listed_by_latest_activity(self) -> None:
        first, second = self.new_case(crime_number="SYN-1"), self.new_case(crime_number="SYN-2")
        order = lambda: [c["id"] for c in self.expect(200, self.io, "GET", "/cases")]  # noqa: E731
        self.assertEqual(order(), [second, first])
        before = self.expect(200, self.io, "GET", f"/cases/{first}")
        self.assertEqual(order(), [first, second], "opening a case is activity")
        after = self.expect(200, self.io, "GET", f"/cases/{first}")
        self.assertEqual(before["updated_at"], after["updated_at"], "but it does not edit the case")

    def test_invalid_requests_are_refused(self) -> None:
        for change in ({"crime_number": "   "}, {"incident_date": "yesterday"}, {"station": "x" * 201}):
            with self.subTest(change):
                self.expect(422, self.io, "POST", "/cases", **{**NEW_CASE, **change})
        case = self.new_case()
        for path in (r"\\server\share", "//server/share", r"\\?\C:\x", "relative", str(self.folder / "missing")):
            with self.subTest(path):
                self.expect(409, self.io, "POST", f"/cases/{case}/folder", path=path)
        self.expect(409, self.io, "POST", f"/cases/{case}/scan")
        self.expect(200, self.io, "GET", f"/cases/{case}")

    def test_parallel_work_on_one_case_does_not_deadlock(self) -> None:
        case = self.new_case()
        codes: list[int] = []

        def work(n: int) -> None:
            for step in range(8):
                if (n + step) % 2:
                    codes.append(self.call(self.io, "POST", f"/cases/{case}/status",
                                           status=("CLOSED", "OPEN")[step % 2]).status_code)
                else:
                    codes.append(self.call(self.io, "GET", f"/cases/{case}").status_code)

        threads = [threading.Thread(target=work, args=(n,)) for n in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
        self.assertEqual(len(codes), 48)
        self.assertLessEqual(set(codes), {200, 204, 409})

    def test_scan_is_audited_with_counts_and_without_file_names(self) -> None:
        (self.folder / "SECRET-NAME.csv").write_text(CDR, encoding="utf-8")
        case = self.new_case()
        self.link(case)
        with base.admin.owner_connection(base.OWNER, base.ACCESS.database) as db:
            events = db.execute("SELECT action, metadata, target_id::text FROM app.audit_events WHERE case_id = %s ORDER BY seq", (case,)).fetchall()
        self.assertEqual([e[0] for e in events], ["CASE_CREATED", "EVIDENCE_FOLDER_SET", "EVIDENCE_REGISTERED", "FOLDER_SCANNED"])
        self.assertEqual(events[-1][1]["new_count"], 1)
        self.assertIsNone(re.search("SECRET|9000000001", repr(events)))


if __name__ == "__main__":
    unittest.main()
