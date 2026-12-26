"""Checking drafted answers over HTTP on a throwaway PostgreSQL database.

Genuine citations are built from T9 answers with ``cite``. Each attack changes one
thing about them.
"""

from __future__ import annotations

import logging
import unittest
from typing import Any
from unittest import mock
from uuid import UUID, uuid4

from psycopg import OperationalError, errors

from app.db.session import user_transaction
from app.investigation import answer_service, audit, query_repository
from app.investigation.access import AccessDenied
from app.investigation.answer_models import DraftAnswer, Origin, cite
from app.investigation.query_models import CallFilter, NumberFilter
from tests import test_auth_integration as base
from tests.test_cdr_import_integration import cdr
from tests.test_cdr_parser import BENCHMARK
from tests.test_query_integration import A, B, C, QueryTestCase, call

setUpModule = base.setUpModule

DAY = {"start": "2026-03-02T00:00", "end": "2026-03-03T00:00"}
Json = dict[str, Any]


class AnswerTestCase(QueryTestCase):
    def cites(self, **wanted: Any) -> list[Json]:
        services = self.http.app.state.services  # type: ignore[attr-defined]
        result = services.queries.calls(UUID(self.user_id), UUID(self.case), CallFilter(**wanted), limit=50)
        return [c.model_dump(mode="json", exclude_none=True) for c in cite(result)]

    def check(self, *claims: Json, code: int = 200, session: dict[str, str] | None = None) -> Json:
        return self.expect(code, session or self.io, "POST", f"/cases/{self.case}/answers/verify", claims=list(claims))

    def verdict(self, claim: Json) -> tuple[str, list[str]]:
        [checked] = self.check(claim)["claims"]
        return checked["status"], [r["code"] for r in checked["explanation"]]

    @staticmethod
    def problems(answer: Json) -> list[list[str]]:
        return [[p["code"] for p in c["problems"]] for claim in answer["claims"] for c in claim["citations"]]

    @staticmethod
    def fact(citations: list[Json], text: str = "The call is recorded.", **facts: Any) -> Json:
        return {"kind": "OBSERVED_FACT", "text": text, "facts": facts, "citations": citations}

    @staticmethod
    def total(citations: list[Json], metric: str, value: Any, text: str = "This was counted.", **wanted: Any) -> Json:
        return {"kind": "CALCULATED_SUMMARY", "text": text, "metric": metric, "value": value, "filter": wanted, "citations": citations}


class BenchmarkAnswerTests(AnswerTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.imported = self.import_file("SYN_CDR_A.csv", BENCHMARK.read_bytes())

    def test_answers_to_the_five_questions_are_verified(self) -> None:
        with_b = {"number": A, "contact": B}
        third = {"number": A, "start": "2026-03-03T00:00", "end": "2026-03-04T00:00"}
        answer = self.check(
            self.total(self.cites(number=A, **DAY), "CALLS", 6, "+919000000001 had 6 calls on 2 March 2026.", number=A, **DAY),
            self.total(self.cites(**with_b), "TOP_CONTACT", B, "The top contact is 90000 00002.", number=A),
            self.total(self.cites(**with_b), "CALLS", 9, "They had 9 calls.", **with_b),
            self.total(self.cites(**third)[:1], "FIRST_CALL_AT", "2026-03-03T00:40", "The first call was at 00:40.", **third),
            self.total(self.cites(**third)[-1:], "LAST_CALL_AT", "2026-03-03T21:45", "The last call was at 9:45 pm.", **third),
            self.total(self.cites(daily_from="00:00", daily_to="05:00"), "CALLS", 3, "3 calls from 00:00 to 05:00.", daily_from="00:00", daily_to="05:00"),
            self.total(self.cites(**with_b), "TOTAL_DURATION_SECONDS", 1725, "In total 28 min 45 s.", **with_b))
        self.assertEqual([c["status"] for c in answer["claims"]], ["VERIFIED"] * 7, answer["claims"])
        self.assertEqual((answer["outcome"], answer["refusal"], len(answer["summary"])), ("ANSWERED", None, 7))
        labels = [c["source"]["label"] for c in answer["claims"][0]["citations"]]
        self.assertEqual(labels, [f"SYN_CDR_A.csv:L{n}" for n in range(4, 10)])
        self.assertEqual(answer["summary"][0], "In the imported records, number of calls: 6. Searched: from 2026-03-02 00:00:00 IST, "
                                               f"until before 2026-03-03 00:00:00 IST, number {A}.")
        self.assertEqual(answer["claims"][1]["supporting_filter"]["contact"], B)
        self.assertEqual({q["query"] for q in answer["queries"]}, {"NUMBER_SUMMARY", "CONTACTS", "CALLS"})
        self.assertEqual(len(answer["queries"]), 5, "one question is asked once, however many claims use it")
        self.assertEqual(answer["queries"][0]["evidence_sources"][0]["source_sha256"], self.imported["source_sha256"])

    def test_every_metric_agrees_with_the_benchmark(self) -> None:
        some = self.cites(number=A)[:1]
        for metric, value in (("CALLS", 16), ("INCOMING", 6), ("OUTGOING", 10), ("VOICE", 16), ("SMS", 0), ("TOTAL_DURATION_SECONDS", 2240),
                              ("CONTACTS", 5), ("ACTIVE_DAYS", 3), ("FILES", 1), ("BUSIEST_DAY", None)):
            with self.subTest(metric):
                cites = [] if value == 0 else self.cites(number=A, direction=metric) if metric in ("INCOMING", "OUTGOING") else some
                if metric != "BUSIEST_DAY":
                    self.assertEqual(self.verdict(self.total(cites, metric, value, number=A)), ("VERIFIED", ["RECALCULATED"]))
                    self.assertEqual(self.verdict(self.total(cites, metric, value + 1, number=A))[0], "UNSUPPORTED")
        for metric, value in (("CALLS", 16), ("ACTIVE_DAYS", 3)):  # without a number
            self.assertEqual(self.verdict(self.total(some, metric, value))[0], "VERIFIED")

    def test_an_observed_fact_and_its_reference(self) -> None:
        [first] = self.cites(end="2026-03-02T09:11")
        row = self.sql("SELECT id, evidence_id, calling_number, called_number, duration_seconds, cell_id, imei FROM app.cdr_records "
                       "WHERE case_id = %s AND source_row = 4", self.case)[0]
        facts = {"calling_number": row[2], "called_number": row[3], "duration_seconds": row[4], "started_at": "2026-03-02T09:10:00", "call_type": "VOICE_OUT"}
        first["quoted"] = {"duration_seconds": row[4]}
        answer = self.check(self.fact([first], f"{row[2]} called {row[3]} on 2026-03-02 at 09:10 for {row[4]} s (SYN_CDR_A.csv:L4).", **facts))
        [claim] = answer["claims"]
        self.assertEqual((claim["status"], answer["outcome"]), ("VERIFIED", "ANSWERED"), claim)
        self.assertEqual(claim["statement"], f"Recorded in SYN_CDR_A.csv:L4: calling number {row[2]}, called number {row[3]}, "
                                             f"start 2026-03-02 09:10:00 IST, duration in seconds {row[4]}, call type VOICE_OUT.")
        self.assertEqual(claim["citations"][0]["source"], {
            "reference": f"case:{self.case}/file:{row[1]}/cdr_records:{row[0]}", "label": "SYN_CDR_A.csv:L4", "evidence_id": str(row[1]),
            "run_id": self.imported["id"], "record_id": str(row[0]), "original_filename": "SYN_CDR_A.csv",
            "evidence_sha256": self.imported["source_sha256"], "source_row": 4, "is_current": True})

    def test_a_citation_with_any_false_part_is_rejected(self) -> None:
        [good] = self.cites(end="2026-03-02T09:11")
        for change, problem in (
            ({"record_id": str(uuid4())}, "RECORD_NOT_FOUND"), ({"evidence_id": str(uuid4())}, "EVIDENCE_MISMATCH"),
            ({"run_id": str(uuid4())}, "IMPORT_MISMATCH"), ({"case_id": str(uuid4())}, "WRONG_CASE"), ({"source_row": 5}, "SOURCE_ROW_MISMATCH"),
            ({"evidence_sha256": "0" * 64}, "HASH_MISMATCH"), ({"original_filename": "other.csv"}, "FILENAME_MISMATCH"),
            ({"quoted": {"duration_seconds": 1}}, "QUOTE_MISMATCH"), ({"quoted": {"tower_location": "INVENTED"}}, "QUOTE_MISMATCH"),
        ):
            forged = {**good, **change}
            for claim in (self.fact([forged], calling_number=A), self.fact([good, forged], calling_number=A),
                          self.total([forged], "CALLS", 16, number=A), {"kind": "HYPOTHESIS", "text": "One user.", "citations": [forged]}):
                with self.subTest(change, kind=claim["kind"]):
                    answer = self.check(claim)
                    self.assertEqual((answer["claims"][0]["status"], answer["outcome"]), ("INVALID_CITATION", "REFUSED"))
                    self.assertEqual(self.problems(answer)[-1], [problem])
                    self.assertIsNone(answer["claims"][0]["citations"][-1]["source"])
                    self.assertEqual((answer["summary"], answer["claims"][0]["statement"]), ([], None))
                    self.assertNotIn("INVENTED", str(answer))

    def test_false_facts_and_totals_are_not_verified(self) -> None:
        cites = self.cites(number=A, **DAY)
        for claim, expected in (
            (self.fact(cites[:1], duration_seconds=1), ("UNSUPPORTED", ["VALUE_NOT_IN_RECORD"])),
            (self.fact(cites[:1], calling_number=A, duration_seconds=1), ("UNSUPPORTED", ["VALUE_NOT_IN_RECORD"])),
            (self.fact(cites[:1], calling_number=B, called_number=A), ("UNSUPPORTED", ["VALUE_NOT_IN_RECORD"])),
            (self.fact([], calling_number=A), ("UNSUPPORTED", ["NO_CITATION"])),
            (self.fact(cites, called_number=B), ("PARTIALLY_SUPPORTED", ["CITATIONS_DISAGREE"])),
            (self.total(cites, "CALLS", 7, number=A, **DAY), ("UNSUPPORTED", ["DIFFERENT_RESULT"])),
            (self.total([], "CALLS", 6, number=A, **DAY), ("UNSUPPORTED", ["RECALCULATED", "NO_CITATION"])),
            (self.total(self.cites(number=A), "CALLS", 6, number=A, **DAY), ("PARTIALLY_SUPPORTED", ["RECALCULATED", "UNRELATED_CITATION"])),
            (self.total(self.cites(start="2026-03-03T00:00"), "CALLS", 6, number=A, **DAY), ("UNSUPPORTED", ["RECALCULATED", "NO_RELATED_CITATION"])),
            (self.total(cites[:1], "LAST_CALL_AT", "2026-03-02T23:50", number=A, **DAY), ("UNSUPPORTED", ["RECALCULATED", "NO_RELATED_CITATION"])),
            (self.total(self.cites(number=A, contact=C), "TOP_CONTACT", C, number=A), ("UNSUPPORTED", ["DIFFERENT_RESULT", "NO_RELATED_CITATION"])),
        ):
            with self.subTest(claim["text"], expected=expected):
                self.assertEqual(self.verdict(claim), expected)
        # Not a sentence, but enough to say what is in doubt.
        [doubtful] = self.check(self.total(self.cites(number=A), "CALLS", 6, number=A, **DAY))["claims"]
        self.assertEqual((doubtful["measure"], doubtful["measure_ta"], doubtful["calculated_value"], doubtful["statement"]),
                         ("number of calls", "அழைப்புகளின் எண்ணிக்கை", 6, None))
        [wrong] = self.check(self.total(cites, "CALLS", 7, number=A, **DAY))["claims"]
        self.assertEqual((wrong["calculated_value"], wrong["statement"]), (6, None))

    def test_wording_cannot_smuggle_in_more_than_was_checked(self) -> None:
        cites = self.cites(number=A, **DAY)
        for text, expected in (
            ("There were 7 calls.", ("PARTIALLY_SUPPORTED", "TEXT_NOT_SUPPORTED")), ("6 calls, also with 9111111111.", ("PARTIALLY_SUPPORTED", "TEXT_NOT_SUPPORTED")),
            ("6 calls on 3 March.", ("PARTIALLY_SUPPORTED", "TEXT_NOT_SUPPORTED")), ("6 calls prove that they are guilty.", ("UNSUPPORTED", "JUDGEMENT_IN_FACT")),
            ("6 calls, probably about money.", ("UNSUPPORTED", "JUDGEMENT_IN_FACT")),
        ):
            with self.subTest(text):
                status, codes = self.verdict(self.total(cites, "CALLS", 6, text, number=A, **DAY))
                self.assertEqual((status, codes[-1]), expected)

    def test_opinions_stay_opinions(self) -> None:
        cites = self.cites(number=A, contact=B)
        guess = {"kind": "HYPOTHESIS", "text": "9000000002 is possibly an accomplice.", "citations": cites}
        conclusion = {"kind": "INVESTIGATOR_CONCLUSION", "text": "I regard them as associates.", "citations": cites}
        answer = self.check(guess, conclusion)
        self.assertEqual([c["status"] for c in answer["claims"]], ["NOT_VERIFIABLE"] * 2)
        self.assertEqual([c["kind"] for c in answer["claims"]], ["HYPOTHESIS", "INVESTIGATOR_CONCLUSION"])
        self.assertEqual((answer["outcome"], answer["summary"], [c["statement"] for c in answer["claims"]]), ("REFUSED", [], [None, None]))
        self.assertEqual(self.verdict({**guess, "citations": []})[0], "UNSUPPORTED")
        self.assertEqual(self.verdict({**guess, "text": "9111111111 may be a second phone."})[0], "UNSUPPORTED")
        self.assertIn("NOT_PROOF", {item["code"] for item in answer["limitations"]})
        services = self.http.app.state.services  # type: ignore[attr-defined]
        by_ai = services.answers.verify(UUID(self.user_id), UUID(self.case), DraftAnswer(claims=[guess, conclusion]), origin=Origin.AI)
        self.assertEqual([c.status for c in by_ai.claims], ["NOT_VERIFIABLE", "UNSUPPORTED"])
        with_fact = self.check(guess, self.total(cites, "CALLS", 9, number=A, contact=B))
        self.assertEqual((with_fact["outcome"], len(with_fact["summary"])), ("ANSWERED", 1))
        self.assertNotIn("accomplice", str(with_fact["summary"]))

    def test_nothing_found_is_a_limitation_and_never_a_guess(self) -> None:
        unknown = "+919111111111"
        answer = self.check()
        self.assertEqual((answer["outcome"], answer["refusal"]["code"], answer["summary"]), ("REFUSED", "NO_CLAIMS", []))
        absent = self.check(self.total([], "CALLS", 0, number=unknown))
        self.assertEqual((absent["claims"][0]["status"], [m["code"] for m in absent["missing_evidence"]]), ("VERIFIED", ["NOTHING_FOUND"]))
        # The file ends on 4 March, so an empty 5 March shows nothing (benchmark Q10).
        later = self.check(self.total([], "CALLS", 0, number=A, start="2026-03-05T00:00", end="2026-03-06T00:00"))
        self.assertEqual(later["claims"][0]["status"], "UNSUPPORTED")
        self.assertEqual(later["refusal"]["code"], "NOT_SUPPORTED_BY_EVIDENCE")
        self.assertIn("PERIOD_NOT_COVERED", {m["code"] for m in later["missing_evidence"]})
        self.assertEqual(self.verdict(self.total([], "TOP_CONTACT", B, number=unknown)), ("UNSUPPORTED", ["NO_DATA"]))
        self.assertEqual(self.verdict(self.total(self.cites()[:1], "CALLS", 0, number=unknown))[0], "PARTIALLY_SUPPORTED")
        self.assertEqual(self.verdict(self.total([], "CALLS", 0, evidence_id=str(uuid4()))), ("INVALID_CITATION", ["EVIDENCE_NOT_FOUND"]))
        self.case = self.new_case()
        self.assertEqual(self.verdict(self.total([], "CALLS", 0)), ("UNSUPPORTED", ["NO_DATA"]))

    def test_malformed_drafts_are_refused_without_repeating_them(self) -> None:
        [good] = self.cites(end="2026-03-02T09:11")
        for claim in (
            {"kind": "VERIFIED_FACT", "text": "SECRET"}, {"kind": "OBSERVED_FACT", "text": "SECRET", "citations": [good]},
            {**self.fact([good], calling_number=A), "status": "VERIFIED"}, self.fact([{**good, "is_valid": True}], calling_number=A),
            self.fact([{**good, "record_id": "' OR 1=1 --"}], calling_number=A), self.fact([{**good, "evidence_sha256": "SECRET"}], calling_number=A),
            self.fact([{**good, "source_row": "4"}], calling_number=A), self.fact([{**good, "operation": "SELECT 1"}], calling_number=A),
            self.fact([{**good, "operation": "CONTACTS"}], calling_number=A), self.fact([good] * 51, calling_number=A),
            self.total([good], "CALLS", 6, "x" * 1001), self.total([good], "CONTACTS", 6), self.total([good], "SELECT", 6),
        ):
            with self.subTest(claim["text"][:20], kind=claim["kind"]):
                self.assertNotIn("SECRET", str(self.check(claim, code=422)))
        self.check(*[self.total([], "CALLS", 0)] * 21, code=422)
        for text in ("'; DROP TABLE app.cdr_records; --", "%(number)s {where}", "\x00"):  # wording and names never reach SQL
            self.check(self.fact([{**good, "original_filename": text}], text, tower_location=text))
        self.assertEqual(self.stored(), (16, 0))

    def test_the_audit_log_holds_counts_only(self) -> None:
        [good] = self.cites(end="2026-03-02T09:11")
        with self.assertLogs(level=logging.DEBUG) as logs:
            logging.getLogger("tn.test").info("start")
            self.check(self.fact([good], calling_number=A), self.fact([{**good, "source_row": 9}], calling_number=A))
        self.assertNotRegex("\n".join(logs.output), "900000|SYN_CDR")
        self.assertEqual(self.sql("SELECT outcome, metadata FROM app.audit_events WHERE case_id = %s AND action = 'ANSWER_CHECKED'", self.case), [
            ("SUCCESS", {"origin": "INVESTIGATOR", "answer_outcome": "PARTLY_ANSWERED", "claim_count": 2, "verified_count": 1, "invalid_citation_count": 1,
                         "evidence_ids": [good["evidence_id"]]})])

    def test_a_database_failure_gives_no_answer_at_all(self) -> None:
        services = self.http.app.state.services  # type: ignore[attr-defined]
        cites = self.cites(number=A, **DAY)
        draft = DraftAnswer(claims=[self.total(cites, "CALLS", 6, number=A, **DAY), self.fact(cites[:1], calling_number=A)])
        events = lambda: self.sql("SELECT count(*) FROM app.audit_events WHERE case_id = %s AND action = 'ANSWER_CHECKED'", self.case)  # noqa: E731
        for target, name, error in (
            (query_repository, "record_sources", OperationalError("connection lost")), (query_repository, "conflicts_at", errors.SerializationFailure("x")),
            (query_repository, "number_summary", OperationalError("connection lost")), (query_repository, "records_matching", errors.InFailedSqlTransaction("x")),
            (audit, "record", errors.CheckViolation("audit refused")),
        ):
            with self.subTest(name), mock.patch.object(target, name, side_effect=error), self.assertRaises(type(error)):
                services.answers.verify(UUID(self.user_id), UUID(self.case), draft, origin=Origin.AI)
        # A real failure inside the transaction, not a pretended one.
        def broken(db: Any, *_args: Any) -> None:
            db.execute("SELECT 1/0")
        with mock.patch.object(query_repository, "has_conflicts", side_effect=broken), self.assertRaises(errors.DivisionByZero):
            services.answers.verify(UUID(self.user_id), UUID(self.case), draft, origin=Origin.AI)
        self.assertEqual(events(), [(0,)])
        with mock.patch.object(query_repository, "record_sources", side_effect=errors.QueryCanceled(f"secret {A}")):
            answer = self.check(self.fact(cites[:1], calling_number=A), code=503)
        self.assertNotIn(A, str(answer))
        self.assertEqual(self.check(self.fact(cites[:1], calling_number=A))["outcome"], "ANSWERED", "and works again afterwards")


class SeveralFilesAnswerTests(AnswerTestCase):
    T = "2026-03-02 10:00:00"

    def test_contradictory_records_are_never_verified(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, self.T, 60), call(A, C, "2026-03-02 12:00:00", 5)))
        [line] = self.cites(number=B)
        self.assertEqual(self.verdict(self.fact([line], duration_seconds=60))[0], "VERIFIED")
        self.import_file("b.csv", cdr(call(A, B, self.T, 95)))
        self.assertEqual(self.verdict(self.fact([line], duration_seconds=60)), ("PARTIALLY_SUPPORTED", ["SUPPORTED", "CONTRADICTORY_RECORDS"]))
        self.assertEqual(self.verdict(self.fact([line], called_number=B))[0], "VERIFIED", "only the duration is in doubt")
        self.assertEqual(self.verdict(self.fact(self.cites(number=B), duration_seconds=60)),
                         ("PARTIALLY_SUPPORTED", ["CITATIONS_DISAGREE", "CONTRADICTORY_RECORDS"]))
        for metric, value in (("CALLS", 2), ("TOTAL_DURATION_SECONDS", 155)):
            self.assertEqual(self.verdict(self.total([line], metric, value, number=B)), ("PARTIALLY_SUPPORTED", ["RECALCULATED", "CONTRADICTORY_RECORDS"]))
        self.assertEqual(self.verdict(self.total(self.cites(number=C), "CALLS", 1, number=C))[0], "VERIFIED", "another call is not affected")

    def test_swapped_caller_and_called_party(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, self.T)))
        [line] = self.cites()
        self.import_file("b.csv", cdr(call(B, A, self.T, kind="Voice-IN")))
        self.assertEqual(self.verdict(self.fact([line], calling_number=A))[1], ["SUPPORTED", "CONTRADICTORY_RECORDS"])
        self.assertEqual(self.verdict(self.total([line], "OUTGOING", 1, number=A))[1], ["RECALCULATED", "CONTRADICTORY_RECORDS"])
        self.assertEqual(self.verdict(self.fact([line], duration_seconds=60))[0], "VERIFIED")

    def test_messages_in_one_second_and_agreeing_files_are_no_contradiction(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, self.T, 60), call(A, B, "2026-03-02 11:00:00", "", "SMS-OUT"), call(B, A, "2026-03-02 11:00:00", "", "SMS-IN")))
        self.import_file("b.csv", cdr(call(A, B, self.T, 60, "Voice-IN")))
        self.assertEqual(self.verdict(self.fact(self.cites(kind="VOICE"), duration_seconds=60, calling_number=A))[0], "VERIFIED")
        self.assertEqual(self.verdict(self.total(self.cites(), "CALLS", 3, number=A))[0], "VERIFIED")
        self.assertEqual(self.verdict(self.total(self.cites(kind="SMS"), "SMS", 2, number=A))[0], "VERIFIED")

    def test_replaced_evidence(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, self.T), call(A, C, "2026-03-02 11:00:00")))
        old = self.cites(contact=B, number=A)
        self.import_file("a.csv", cdr(call(A, B, self.T), call(A, C, "2026-03-02 12:00:00")), replace_earlier_version=True)
        new = self.cites(contact=B, number=A)
        self.assertNotEqual(old[0]["evidence_sha256"], new[0]["evidence_sha256"])
        answer = self.check(self.fact(old, called_number=B))
        self.assertEqual((answer["claims"][0]["status"], answer["claims"][0]["citations"][0]["source"]["is_current"]), ("PARTIALLY_SUPPORTED", False))
        self.assertEqual(self.verdict(self.fact(new, called_number=B))[0], "VERIFIED")
        self.assertEqual(self.verdict(self.total(old, "CALLS", 1, number=B))[0], "UNSUPPORTED")
        # The old record with the new hash, and the other way round.
        for mixed in ({**old[0], "evidence_sha256": new[0]["evidence_sha256"]}, {**new[0], "evidence_sha256": old[0]["evidence_sha256"]}):
            self.assertEqual(self.problems(self.check(self.fact([mixed], called_number=B))), [["HASH_MISMATCH"]])

    def test_files_replaced_during_the_check_are_noticed(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, self.T)))
        cites = self.cites()
        real = answer_service.AnswerService._calculate

        def slow(service: Any, *args: Any) -> Any:
            result = real(service, *args)
            self.import_file("a.csv", cdr(call(A, B, self.T), call(A, B, "2026-03-02 11:00:00")), replace_earlier_version=True)
            return result

        with mock.patch.object(answer_service.AnswerService, "_calculate", slow):
            self.assertEqual(self.verdict(self.total(cites, "CALLS", 1, number=A)), ("UNSUPPORTED", ["EVIDENCE_CHANGED"]))

    def test_incomplete_data(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, self.T, "", "SMS-OUT"), call(A, "9000X", self.T)))
        self.put("later.csv", cdr(call(A, C, self.T)))
        self.confirm("later.csv")
        cites = self.cites()
        self.assertEqual(self.verdict(self.total([], "CALLS", 0, number=C)), ("PARTIALLY_SUPPORTED", ["RECALCULATED", "INCOMPLETE_DATA"]))
        self.assertEqual(self.verdict(self.fact(cites, called_number=B, duration_seconds=5)), ("PARTIALLY_SUPPORTED", ["VALUE_NOT_IN_RECORD"]))
        self.assertEqual(self.verdict(self.fact(cites, duration_seconds=5)), ("UNSUPPORTED", ["VALUE_NOT_IN_RECORD"]))
        answer = self.check(self.total(cites, "CALLS", 1, number=A))
        self.assertEqual(answer["outcome"], "ANSWERED")
        self.assertEqual({m["code"] for m in answer["missing_evidence"]}, {"REJECTED_LINES", "FILES_NOT_IMPORTED", "DURATION_MISSING"})

    def test_shared_first_place_and_unclear_direction(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, self.T), call(A, C, "2026-03-02 11:00:00", kind="Voice-IN")))
        for contact in (B, C):
            self.assertEqual(self.verdict(self.total(self.cites(number=contact), "TOP_CONTACT", contact, number=A)), ("PARTIALLY_SUPPORTED", ["RECALCULATED", "TIE"]))
        self.assertEqual(self.verdict(self.total(self.cites(), "OUTGOING", 2, number=A)), ("PARTIALLY_SUPPORTED", ["RECALCULATED", "DIRECTION_UNCERTAIN"]))
        self.assertEqual(self.verdict(self.total(self.cites(), "BUSIEST_DAY", "2026-03-02"))[0], "VERIFIED")

    def test_a_mixed_answer_is_partly_answered(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, self.T)))
        answer = self.check(self.total(self.cites(), "CALLS", 1, number=A), self.total(self.cites(), "CALLS", 5, number=A))
        self.assertEqual((answer["outcome"], len(answer["summary"])), ("PARTLY_ANSWERED", 1))
        self.assertEqual(answer["status_counts"], {"VERIFIED": 1, "NOT_VERIFIABLE": 0, "PARTIALLY_SUPPORTED": 0, "UNSUPPORTED": 1, "INVALID_CITATION": 0})

    def test_citations_can_be_built_from_each_query_that_returns_lines(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, self.T), call(A, C, "2026-03-02 11:00:00")))
        self.import_file("b.csv", cdr(call(A, B, self.T)  , call(B, C, "2026-03-02 12:00:00")))
        q, user, case = self.http.app.state.services.queries, UUID(self.user_id), UUID(self.case)  # type: ignore[attr-defined]
        calls = q.calls(user, case, CallFilter(number=A))
        ids = [r.record_id for c in calls.results for r in c.records]
        self.assertEqual(len(ids), 3)
        self.assertEqual(len(cite(calls, calls.results[1:])), 1)
        for result in (calls, q.number_summary(user, case, NumberFilter(number=A)), q.record_sources(user, case, ids)):
            cites = cite(result)
            self.assertEqual({c.record_id for c in cites}, set(ids))
            answer = self.check(self.fact([c.model_dump(mode="json", exclude_none=True) for c in cites], calling_number=A))
            self.assertEqual(answer["claims"][0]["status"], "VERIFIED")


class AnswerIsolationTests(AnswerTestCase):
    def test_records_of_other_cases_look_like_invented_ones(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, "2026-03-02 10:00:00")))
        [foreign] = self.cites()
        self.case = self.new_case()
        self.import_file("b.csv", cdr(call(A, C, "2026-03-03 10:00:00")))
        [own] = self.cites()
        disguised = {**foreign, "case_id": self.case}
        self.assertEqual(self.problems(self.check(self.fact([foreign], calling_number=A))), [["WRONG_CASE"]])
        answers = [self.check(self.fact([c], calling_number=A)) for c in (disguised, {**disguised, "record_id": str(uuid4())})]
        self.assertEqual(answers[0], answers[1], "whether the record exists elsewhere must not show")
        self.assertEqual(self.problems(answers[0]), [["RECORD_NOT_FOUND"]])
        self.assertEqual(self.problems(self.check(self.fact([{**own, "evidence_id": foreign["evidence_id"]}], calling_number=A))), [["EVIDENCE_MISMATCH"]])
        self.assertEqual(self.verdict(self.total([], "CALLS", 1, evidence_id=foreign["evidence_id"])), ("INVALID_CITATION", ["EVIDENCE_NOT_FOUND"]))

    def test_only_investigators_of_the_case_get_an_answer(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, "2026-03-02 10:00:00")))
        claim = self.fact(self.cites(), calling_number=A)
        name, stranger_id = self.new_user()
        stranger = self.login(name, base.SECOND)
        for session in (stranger, self.admin):
            self.assertEqual(self.check(claim, code=403, session=session)["code"], "not_permitted")
        self.assertEqual(self.sql("SELECT count(*) FROM app.audit_events WHERE action = 'ANSWER_CHECKED' AND outcome = 'DENIED' AND actor_id = %s", stranger_id), [(1,)])
        self.expect(204, self.io, "POST", f"/cases/{self.case}/assignments", user_id=stranger_id)
        self.assertEqual(self.check(claim, session=stranger)["outcome"], "ANSWERED")
        self.expect(204, self.io, "POST", f"/cases/{self.case}/assignments/{stranger_id}/revoke")
        self.check(claim, code=403, session=stranger)

    def test_access_revoked_during_the_check_gives_no_answer(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, "2026-03-02 10:00:00")))
        name, colleague = self.new_user()
        self.expect(204, self.io, "POST", f"/cases/{self.case}/assignments", user_id=colleague)
        draft = DraftAnswer(claims=[self.total(self.cites(), "CALLS", 1, number=A)])
        service = self.http.app.state.services.answers  # type: ignore[attr-defined]
        real = answer_service.AnswerService._calculate

        def revoke(*args: Any) -> Any:
            result = real(*args)
            self.expect(204, self.io, "POST", f"/cases/{self.case}/assignments/{colleague}/revoke")
            return result

        with mock.patch.object(answer_service.AnswerService, "_calculate", revoke), self.assertRaises(AccessDenied):
            service.verify(UUID(colleague), UUID(self.case), draft, origin=Origin.AI)

    def test_row_level_security_hides_the_records_even_without_the_check(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, "2026-03-02 10:00:00")))
        [line] = self.cites()
        _, stranger = self.new_user()
        with self.http.app.state.services.answers._case(UUID(self.user_id), UUID(self.case), "X") as (_, context):  # type: ignore[attr-defined]
            pass
        with user_transaction(base.POOL, UUID(stranger)) as db:
            self.assertEqual(query_repository.record_sources(db, context, [UUID(line["record_id"])]), [])


del QueryTestCase


if __name__ == "__main__":
    unittest.main()
