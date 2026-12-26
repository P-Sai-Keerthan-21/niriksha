"""Questions about imported calls, over HTTP on a throwaway PostgreSQL database.

Expected values come from the benchmark document or from a separate count in
Python over the generated rows, never from the SQL under test.
"""

from __future__ import annotations

import logging
import random
import unittest
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from unittest import mock
from uuid import UUID, uuid4

from psycopg.errors import QueryCanceled

from app.db.session import user_transaction
from app.investigation import query_repository
from app.investigation.access import AccessDenied
from app.investigation.query_models import CallFilter, NumberFilter, Period
from app.investigation.query_service import QueryService
from tests import test_auth_integration as base
from tests.test_cdr_import_integration import ImportTests, cdr
from tests.test_cdr_parser import BENCHMARK, changed

setUpModule = base.setUpModule

A, B, C = "+919000000001", "+919000000002", "+919000000003"


def call(caller: str, called: str, at: str, seconds: object = 60, kind: str = "Voice-OUT", **more: str) -> str:
    return changed(calling_number=caller, called_number=called, call_datetime=at, duration_sec=str(seconds), call_type=kind, **more)


class QueryTestCase(ImportTests):
    def ask(self, query: str, code: int = 200, /, page: str = "", session: dict[str, str] | None = None, **body: object) -> dict:  # type: ignore[type-arg]
        method = "GET" if query == "import-quality" else "POST"
        response = self.http.request(method, f"/cases/{self.case}/queries/{query}{page}", headers=session or self.io,
                                     json=None if method == "GET" else body)
        self.assertEqual(response.status_code, code, response.text)
        return response.json()

    def one(self, query: str, **body: object) -> dict:  # type: ignore[type-arg]
        [result] = self.ask(query, **body)["results"]
        return result

    @staticmethod
    def codes(answer: dict) -> dict[str, int | None]:  # type: ignore[type-arg]
        return {item["code"]: item["count"] for item in answer["limitations"]}

    @staticmethod
    def lines(answer: dict) -> list[int]:  # type: ignore[type-arg]
        return [r["source_row"] for c in answer["results"] for r in c["records"]]


class BenchmarkTests(QueryTestCase):
    """Q1 to Q5 of BENCHMARK_CDR_SYNTHETIC_v0.md: the value and every cited line."""

    def setUp(self) -> None:
        super().setUp()
        self.imported = self.import_file("SYN_CDR_A.csv", BENCHMARK.read_bytes())

    def test_the_five_answerable_questions(self) -> None:
        q1 = {"number": A, "start": "2026-03-02T00:00", "end": "2026-03-03T00:00"}
        self.assertEqual(self.one("number-summary", **q1)["calls"], 6)
        self.assertEqual(self.lines(self.ask("calls", **q1)), [4, 5, 6, 7, 8, 9])

        q2 = self.ask("contacts", number=A)
        self.assertEqual([(r["contact"], r["calls"]) for r in q2["results"][:2]], [(B, 9), (C, 3)])
        self.assertEqual(self.lines(self.ask("calls", **q2["results"][0]["supporting_filter"])), [4, 6, 7, 9, 10, 12, 14, 16, 19])

        q3 = self.one("number-summary", number=A, start="2026-03-03T00:00", end="2026-03-04T00:00")
        self.assertEqual([(c["started_at"], c["direction"], c["calling_number"], c["called_number"], c["duration_seconds"],
                           c["records"][0]["source_row"]) for c in (q3["first_call"], q3["last_call"])],
                         [("2026-03-03T00:40:00+05:30", "INCOMING", B, A, 90, 10),
                          ("2026-03-03T21:45:00+05:30", "OUTGOING", A, "+919000000006", 180, 15)])

        self.assertEqual(self.lines(self.ask("calls", daily_from="00:00", daily_to="05:00")), [10, 11, 16])
        self.assertEqual(self.lines(self.ask("calls", daily_from="23:00", daily_to="01:00")), [9, 10], "across midnight")

        q5 = self.one("number-summary", number=A, contact=B)
        self.assertEqual((q5["total_duration_seconds"], q5["calls"]), (1725, 9))

    def test_summary_and_envelope(self) -> None:
        answer = self.ask("number-summary", number="90000 00001")
        evidence, run = self.imported["evidence_id"], self.imported["id"]
        [result] = answer.pop("results")
        first, last = result.pop("first_call"), result.pop("last_call")
        self.assertEqual(result, {"calls": 16, "incoming": 6, "outgoing": 10, "self_calls": 0, "voice": 16, "sms": 0,
                                  "unknown_kind": 0, "total_duration_seconds": 2240, "contacts": 5, "active_days": 3})
        self.assertEqual((first["records"][0]["source_row"], last["records"][0]["source_row"]), (4, 19))
        self.assertEqual(self.codes(answer), {"ONLY_IMPORTED_FILES": None})
        for key in ("limitations", "description"):
            answer.pop(key)
        self.assertEqual({k: v for k, v in answer.pop("filter").items() if v}, {"number": A})
        self.assertEqual(answer, {
            "query": "NUMBER_SUMMARY", "case_id": self.case, "basis": "OBSERVED_RECORDS", "result_count": 1,
            "call_count": 16, "record_count": 16, "limit": 1, "offset": 0, "has_more": False,
            "evidence_sources": [{"evidence_id": evidence, "run_id": run, "original_filename": "SYN_CDR_A.csv",
                                  "relative_path": "SYN_CDR_A.csv", "source_sha256": self.imported["source_sha256"], "records": 16}],
            "searched": {"files": 1, "first_call_at": "2026-03-02T09:10:00+05:30", "last_call_at": "2026-03-04T19:05:00+05:30"}})

    def test_every_reference_leads_to_the_original_line(self) -> None:
        lines = BENCHMARK.read_text(encoding="utf-8").splitlines()
        found = self.ask("calls", number=A)["results"]
        ids = [r["record_id"] for c in found for r in c["records"]]
        sources = self.ask("record-sources", record_ids=ids)
        self.assertEqual((sources["result_count"], sources["evidence_sources"][0]["records"]), (16, 16))
        for source, original in zip(sources["results"], found, strict=True):
            self.assertEqual(",".join(source["source_values"]), lines[source["source_row"] - 1])
            self.assertEqual(",".join(source["source_columns"]), lines[2])
            self.assertEqual((source["evidence_id"], source["source_sha256"], source["is_current"]),
                             (self.imported["evidence_id"], self.imported["source_sha256"], True))
            self.assertEqual((source["calling_number"], source["started_at"]), (original["calling_number"], original["started_at"]))

    def test_empty_results_are_explained_and_invent_nothing(self) -> None:
        answer = self.ask("number-summary", number="+919111111111")
        self.assertEqual({v for v in answer["results"][0].values() if v is not None}, {0})
        self.assertEqual((answer["evidence_sources"], self.codes(answer)), ([], {"ONLY_IMPORTED_FILES": None, "NOTHING_FOUND": None}))
        for query in ("contacts", "calls", "days"):
            answer = self.ask(query, number="+919111111111")
            self.assertEqual((answer["results"], answer["result_count"], answer["has_more"]), ([], 0, False))
        later = self.ask("calls", start="2026-03-05T00:00", end="2026-03-06T00:00")
        self.assertIn("PERIOD_NOT_COVERED", self.codes(later))
        self.assertNotIn("PERIOD_NOT_COVERED", self.codes(self.ask("calls", start="2026-03-02T00:00", end="2026-03-05T00:00")))
        self.case = self.new_case()
        self.assertIn("NO_IMPORTED_CALLS", self.codes(self.ask("calls")))
        self.assertEqual(self.ask("shared-numbers")["results"], [])
        self.assertEqual(self.one("import-quality")["rows_read"], 0)

    def test_time_limits_include_the_start_and_exclude_the_end(self) -> None:
        self.assertEqual(self.lines(self.ask("calls", start="2026-03-02T09:10:00", end="2026-03-02T09:45:00")), [4])
        self.assertEqual(self.lines(self.ask("calls", start="2026-03-02T03:40:00Z", end="2026-03-02T04:15:01Z")), [4, 5])

    def test_invalid_parameters_are_refused_without_repeating_them(self) -> None:
        for body, field in (
            ({"number": "SECRET"}, "number"), ({"number": "12"}, "number"), ({"number": ["1234"]}, "number"),
            ({"number": A, "contact": "x"}, "contact"), ({"contact": B}, "contact"), ({"direction": "INCOMING"}, "direction"),
            ({"number": A, "direction": "SIDEWAYS"}, "direction"), ({"kind": "EMAIL"}, "kind"),
            ({"start": "2026-03-02"}, "start"), ({"start": 5}, "start"), ({"start": "2026-13-02T00:00"}, "start"),
            ({"start": "0001-01-01T00:00"}, "start"), ({"start": "2026-03-02T00:00", "end": "2026-03-02T00:00"}, "end"),
            ({"daily_from": "23:00"}, "daily_to"), ({"daily_from": "01:00", "daily_to": "01:00"}, "daily_to"),
            ({"daily_from": "25:00", "daily_to": "01:00"}, "daily_from"), ({"evidence_id": "1"}, "evidence_id"),
            ({"nummber": A}, "nummber"), ({"sql": "SELECT 1"}, "sql"),
        ):
            with self.subTest(body):
                answer = self.ask("calls", 422, **body)
                self.assertIn(field, answer["detail"])
                self.assertNotIn("SECRET", str(answer))
        self.ask("number-summary", 422)
        self.ask("contacts", 422, start="2026-03-02T00:00")
        for page in ("?limit=0", "?limit=501", "?offset=-1", "?offset=1000001"):
            self.ask("calls", 422, page=page)
        self.ask("record-sources", 422, record_ids=[])
        self.ask("record-sources", 422, record_ids=[str(uuid4())] * 101)

    def test_injection_attempts_reach_no_sql(self) -> None:
        before = self.stored()
        for text in ("' OR '1'='1", "+919000000001' OR 1=1 --", "1); DROP TABLE app.cdr_records; --", "%(number)s", "{where}", "123\x00"):
            for field in ("number", "kind", "start", "daily_from", "evidence_id"):
                self.ask("calls", 422, **{field: text})
            self.ask("record-sources", 422, record_ids=[text])
            self.ask("days", 422, page=f"?busiest_first={'1;x'}", number=A)
        self.assertEqual(self.stored(), before)

    def test_queries_are_audited_without_numbers_and_nothing_is_logged(self) -> None:
        with self.assertLogs(level=logging.DEBUG) as logs:
            logging.getLogger("tn.test").info("start")
            self.ask("contacts", number=A)
            self.ask("calls", 422, number="90000000XX")
        self.assertNotRegex("\n".join(logs.output), "900000|SYN_CDR")
        self.assertEqual(self.sql("SELECT outcome, metadata FROM app.audit_events WHERE case_id = %s AND action = 'CASE_QUERIED'", self.case),
                         [("SUCCESS", {"query_type": "CONTACTS", "result_count": 5, "source_count": 1, "evidence_ids": [self.sql(
                             "SELECT id::text FROM app.evidence WHERE case_id = %s", self.case)[0][0]]})])

    def test_a_query_that_takes_too_long_gives_a_safe_answer(self) -> None:
        with mock.patch.object(query_repository, "calls", side_effect=QueryCanceled(f"secret {A}")):
            answer = self.ask("calls", 503)
        self.assertEqual(answer["code"], "too_slow")
        self.assertNotIn(A, str(answer))


class SeveralFilesTests(QueryTestCase):
    def test_the_same_call_in_two_files_counts_once_and_keeps_both_lines(self) -> None:
        shared = "2026-03-02 10:00:00"
        first = self.import_file("a.csv", cdr(call(A, B, shared, cell_id="1"), call(A, C, "2026-03-02 11:00:00")))
        second = self.import_file("b.csv", cdr(call(A, B, shared, kind="Voice-IN", cell_id="2"), call(C, B, "2026-03-02 12:00:00")))
        answer = self.ask("calls", number=A)
        self.assertEqual((answer["call_count"], answer["record_count"]), (2, 3))
        self.assertEqual(self.codes(answer)["SAME_CALL_IN_SEVERAL_FILES"], 1)
        self.assertEqual([(r["original_filename"], r["source_row"], r["call_type"], r["cell_id"]) for r in answer["results"][0]["records"]],
                         [("a.csv", 3, "VOICE_OUT", "1"), ("b.csv", 3, "VOICE_IN", "2")])
        self.assertEqual({s["evidence_id"]: s["records"] for s in answer["evidence_sources"]},
                         {first["evidence_id"]: 2, second["evidence_id"]: 1})
        self.assertEqual(self.one("number-summary", number=A)["calls"], 2)
        self.assertEqual(self.ask("contacts", number=A)["results"][0]["calls"], 1)
        only = self.ask("calls", evidence_id=second["evidence_id"])
        self.assertEqual((only["call_count"], only["record_count"], only["searched"]["files"]), (2, 2, 1))

    def test_repeats_inside_one_file_are_separate_calls(self) -> None:
        # Two messages in the same second: the file has two different lines.
        twice = [call(A, B, "2026-03-02 10:00:00", "", "SMS-OUT", tower_location=t) for t in ("X", "Y")]
        self.import_file("a.csv", cdr(*twice))
        self.import_file("b.csv", cdr(twice[0], call(A, C, "2026-03-02 10:00:01")))
        result = self.ask("number-summary", number=A)
        self.assertEqual((result["call_count"], result["record_count"], result["results"][0]["sms"]), (3, 4, 2))
        self.assertEqual(self.codes(result)["DURATION_MISSING"], 2)

    def test_replaced_files_are_not_searched_but_old_references_still_work(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, "2026-03-02 10:00:00"), call(A, C, "2026-03-02 11:00:00")))
        old = self.ask("calls", number=C)["results"][0]["records"][0]["record_id"]
        self.import_file("a.csv", cdr(call(A, B, "2026-03-02 10:00:00")), replace_earlier_version=True)
        self.assertEqual(self.ask("calls", number=C)["results"], [])
        self.assertEqual(self.ask("calls", number=A)["record_count"], 1)
        source = self.ask("record-sources", record_ids=[old])
        self.assertEqual((source["results"][0]["is_current"], self.codes(source)["REPLACED_RECORDS"]), (False, 1))

    def test_numbers_in_several_files(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, "2026-03-02 10:00:00"), call(A, C, "2026-03-02 11:00:00"), call(A, A, "2026-03-02 12:00:00")))
        self.import_file("b.csv", cdr(call(C, "+919000000009", "2026-03-03 10:00:00"), call("+919000000009", C, "2026-03-04 10:00:00")))
        self.import_file("c.csv", cdr(call(C, A, "2026-03-05 10:00:00")))
        answer = self.ask("shared-numbers")
        self.assertEqual([(r["number"], r["file_count"], r["records"], [(f["original_filename"], f["records"], f["first_source_row"]) for f in r["files"]])
                          for r in answer["results"]],
                         [(C, 3, 4, [("a.csv", 1, 4), ("b.csv", 2, 3), ("c.csv", 1, 3)]), (A, 2, 4, [("a.csv", 3, 3), ("c.csv", 1, 3)])])
        self.assertEqual((answer["result_count"], len(answer["evidence_sources"])), (2, 3))
        self.assertIn("NOT_PROOF", self.codes(answer))
        for result in answer["results"]:
            for file in result["files"]:
                support = self.ask("calls", **file["supporting_filter"])
                self.assertEqual(support["record_count"], file["records"])
                self.assertEqual([s["evidence_id"] for s in support["evidence_sources"]], [file["evidence_id"]])
        page = self.ask("shared-numbers", page="?limit=1&offset=1")
        self.assertEqual(([r["number"] for r in page["results"]], page["result_count"], page["has_more"]), ([A], 2, False))
        early = self.ask("shared-numbers", end="2026-03-04T00:00")
        self.assertEqual([r["number"] for r in early["results"]], [C])

    def test_direction_warning_when_caller_column_and_type_disagree(self) -> None:
        fine = self.import_file("fine.csv", cdr(call(A, B, "2026-03-02 10:00:00"), call(B, A, "2026-03-02 11:00:00", kind="Voice-IN")))
        self.assertNotIn("DIRECTION_UNCERTAIN", self.codes(self.ask("number-summary", number=A)))
        self.assertNotIn("DIRECTION_UNCERTAIN", self.codes(self.ask("number-summary", number=B)))
        odd = self.import_file("odd.csv", cdr(call(A, B, "2026-03-03 10:00:00"), call(A, B, "2026-03-03 11:00:00", kind="Voice-IN")))
        for number in (A, B):
            [warning] = [w for w in self.ask("number-summary", number=number)["limitations"] if w["code"] == "DIRECTION_UNCERTAIN"]
            self.assertEqual(warning["evidence_ids"], [odd["evidence_id"]])
        self.assertNotEqual(fine["evidence_id"], odd["evidence_id"])

    def test_import_quality_adds_up_the_files_in_use(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, "2026-03-02 10:00:00"), call(A, "9000X", "2026-03-02 10:00:00"), ""))
        self.import_file("a.csv", cdr(*[call(A, B, "2026-03-02 10:00:00")] * 2, call(A, "9000X", "2026-03-02 10:00:00")), replace_earlier_version=True)
        self.import_file("b.csv", cdr(call(A, C, "x"), call(A, C, "2026-03-02 10:00:00")))
        self.import_file("bad.csv", cdr(call(A, B, "x")))
        self.put("waiting.csv", cdr(call(A, B, "2026-03-09 10:00:00")))
        self.confirm("waiting.csv")
        answer = self.ask("import-quality")
        self.assertEqual(answer["results"], [{
            "files_in_use": 2, "files_replaced": 1, "failed_attempts": 1, "files_waiting": 1, "rows_read": 5, "rows_imported": 2,
            "rows_rejected": 2, "rows_duplicate": 1, "reject_reasons": {"DUPLICATE_ROW": 1, "INVALID_PHONE_NUMBER": 1, "INVALID_TIMESTAMP": 1},
            "warnings": {}}])
        self.assertEqual((answer["record_count"], sum(s["records"] for s in answer["evidence_sources"])), (2, 2))
        self.assertEqual(self.codes(self.ask("calls"))["REJECTED_LINES"], 2)

    def test_every_answer_equals_a_separate_count_in_python(self) -> None:
        rng = random.Random(20261222)
        numbers = [f"+9190000000{n:02}" for n in range(8)]
        zero = datetime(2026, 3, 1, 22)
        pool = []
        for _ in range(500):
            a, b = rng.choice(numbers), rng.choice(numbers)
            sms = rng.random() < 0.3
            pool.append((a, b, zero + timedelta(minutes=rng.randrange(4000)), None if sms else rng.randrange(900), "SMS" if sms else "VOICE"))
        files = {name: rng.sample(pool, 250) for name in ("a.csv", "b.csv", "c.csv")}
        for name, rows in files.items():
            self.import_file(name, cdr(*(call(a, b, str(at), "" if s is None else s, "SMS-OUT" if k == "SMS" else "Voice-OUT", cell_id=str(i))
                                         for i, (a, b, at, s, k) in enumerate(rows))))
        # A call exists as often as in the file that has it most often.
        most: Counter = Counter()  # type: ignore[type-arg]
        for rows in files.values():
            most |= Counter(rows)
        everything = sorted(most.elements(), key=lambda c: (c[2], c[0], c[1]))
        filters: list[tuple[dict, object]] = [  # type: ignore[type-arg]
            ({}, lambda c: True),
            ({"kind": "SMS"}, lambda c: c[4] == "SMS"),
            ({"start": "2026-03-02T05:00", "end": "2026-03-03T17:30"}, lambda c: datetime(2026, 3, 2, 5) <= c[2] < datetime(2026, 3, 3, 17, 30)),
            ({"daily_from": "22:00", "daily_to": "05:00"}, lambda c: c[2].hour >= 22 or c[2].hour < 5),
        ]
        for wanted, keep in filters:
            for number in numbers[:4]:
                with self.subTest(wanted, number=number):
                    mine = [c for c in everything if keep(c) and number in c[:2]]  # type: ignore[operator]
                    lines = sum(keep(c) and number in c[:2] for rows in files.values() for c in rows)  # type: ignore[operator]
                    summary = self.ask("number-summary", number=number, **wanted)
                    got = summary["results"][0]
                    own = sum(c[0] == c[1] for c in mine)
                    self.assertEqual((summary["call_count"], summary["record_count"]), (len(mine), lines))
                    self.assertEqual(
                        (got["calls"], got["outgoing"], got["incoming"], got["self_calls"], got["sms"], got["total_duration_seconds"], got["active_days"]),
                        (len(mine), sum(c[0] == number for c in mine) - own, sum(c[1] == number for c in mine) - own, own,
                         sum(c[4] == "SMS" for c in mine), sum(c[3] or 0 for c in mine), len({c[2].date() for c in mine})))
                    per_contact = Counter(c[1] if c[0] == number else c[0] for c in mine)
                    listed = self.ask("contacts", number=number, **wanted)["results"]
                    self.assertEqual([(r["contact"], r["calls"]) for r in listed], sorted(per_contact.items(), key=lambda i: (-i[1], i[0])))
                    per_day = Counter(str(c[2].date()) for c in mine)
                    by_day = self.ask("days", number=number, **wanted)["results"]
                    self.assertEqual([(r["day"], r["calls"]) for r in by_day], sorted(per_day.items()))
                    busiest = self.ask("days", page="?busiest_first=true&limit=1", number=number, **wanted)["results"]
                    self.assertEqual(busiest[0]["calls"], max(per_day.values()))
            # Drill-down: a group's filter must return exactly that group.
            for row in (*listed[:3], *by_day):
                self.assertEqual(self.ask("calls", page="?limit=1", **row["supporting_filter"])["call_count"], row["calls"])
            # Pages: no call twice, none left out, in order.
            total = [c for c in everything if keep(c)]  # type: ignore[operator]
            pages = [self.ask("calls", page=f"?limit=97&offset={o}", **wanted) for o in range(0, len(total) + 97, 97)]
            calls = [c for p in pages for c in p["results"]]
            self.assertEqual([(c["calling_number"], c["called_number"], c["started_at"][:19]) for c in calls],
                             [(c[0], c[1], c[2].isoformat()) for c in total])
            records = [r["record_id"] for c in calls for r in c["records"]]
            self.assertEqual((len(records), len(set(records))), (pages[0]["record_count"],) * 2)
            self.assertEqual([p["has_more"] for p in pages], [o + 97 < len(total) for o in range(0, len(total) + 97, 97)])
        for direction, side in (("OUTGOING", 0), ("INCOMING", 1)):
            expected = sum(c[side] == A and c[0] != c[1] for c in everything)
            self.assertEqual(self.ask("calls", number=A, direction=direction)["call_count"], expected)
        self.assertEqual(self.ask("calls", number=A, direction="SELF")["call_count"], sum(c[:2] == (A, A) for c in everything))
        seen: dict[str, set[str]] = defaultdict(set)
        for name, rows in files.items():
            for c in rows:
                seen[c[0]].add(name)
                seen[c[1]].add(name)
        self.assertEqual({r["number"]: r["file_count"] for r in self.ask("shared-numbers")["results"]}, {n: len(f) for n, f in seen.items()})


class IsolationTests(QueryTestCase):
    def test_nobody_else_learns_anything_and_other_cases_are_never_mixed_in(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, "2026-03-02 10:00:00")))
        mine = self.case
        record = self.ask("calls")["results"][0]["records"][0]
        name, stranger_id = self.new_user()
        stranger = self.login(name, base.SECOND)
        bodies: dict[str, dict] = {"number-summary": {"number": A}, "contacts": {"number": A}, "calls": {}, "days": {}, "shared-numbers": {},  # type: ignore[type-arg]
                                   "import-quality": {}, "record-sources": {"record_ids": [record["record_id"]]}}
        routes = {p.rsplit("/", 1)[1] for p in self.http.app.openapi()["paths"] if "/queries/" in p}  # type: ignore[attr-defined]
        self.assertEqual(routes, set(bodies), "a new query needs an entry here")
        for query, body in bodies.items():
            for session in (stranger, self.admin):
                self.assertEqual(self.ask(query, 403, session=session, **body)["code"], "not_permitted")
        self.assertEqual(self.sql("SELECT count(*) FROM app.audit_events WHERE action = 'CASE_QUERIED' AND outcome = 'DENIED' "
                                  "AND actor_id = %s", stranger_id), [(len(bodies),)])
        # A second case of the same officer, with other calls of the same number.
        self.case = self.new_case()
        self.import_file("b.csv", cdr(call(A, C, "2026-03-03 10:00:00")))
        self.assertEqual([r["contact"] for r in self.ask("contacts", number=A)["results"]], [C])
        self.assertEqual(self.ask("shared-numbers")["results"], [], "other cases do not count as other files")
        self.ask("record-sources", 403, record_ids=[record["record_id"]])
        self.ask("calls", 403, evidence_id=record["evidence_id"])
        own = self.ask("calls")["results"][0]["records"][0]["record_id"]
        self.ask("record-sources", 403, record_ids=[own, record["record_id"]])
        self.assertNotEqual(self.case, mine)

    def test_row_level_security_still_protects_a_query_that_skips_the_check(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, "2026-03-02 10:00:00")))
        _, stranger_id = self.new_user()
        service = QueryService(base.POOL, "test")
        owner, stranger, case = UUID(self.user_id), UUID(stranger_id), UUID(self.case)
        self.assertEqual(service.calls(owner, case, CallFilter()).call_count, 1)
        forged = service._case(owner, case, "CASE_QUERIED")
        with forged as (_, context):
            pass
        with mock.patch("app.investigation.case_operations.authorise_case", return_value=context):
            self.assertEqual(service.calls(owner, case, CallFilter()).call_count, 1)
            with user_transaction(base.POOL, stranger) as db:
                runs = [UUID(str(r[0])) for r in self.sql("SELECT id FROM app.import_runs WHERE case_id = %s", self.case)]
                self.assertEqual(query_repository.current_runs(db, context), [])
                self.assertEqual(query_repository.calls(db, context, runs, CallFilter(), 10, 0).call_count, 0)
                self.assertEqual(query_repository.shared_numbers(db, context, runs, Period(), 10, 0)[0], [])
        with self.assertRaises(AccessDenied):
            service.contacts(stranger, case, NumberFilter(number=A))

    def test_an_assigned_colleague_can_ask_until_the_assignment_ends(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, "2026-03-02 10:00:00")))
        name, colleague = self.new_user()
        session = self.login(name, base.SECOND)
        self.expect(204, self.io, "POST", f"/cases/{self.case}/assignments", user_id=colleague)
        self.assertEqual(self.ask("calls", session=session)["call_count"], 1)
        self.expect(204, self.io, "POST", f"/cases/{self.case}/assignments/{colleague}/revoke")
        self.ask("calls", 403, session=session)


del ImportTests


if __name__ == "__main__":
    unittest.main()
