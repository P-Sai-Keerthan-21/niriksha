"""Decides, without any language model, what a drafted answer may claim (ENH-001).

It stands between retrieved results and any answer shown to an officer. Citations
are looked up, summaries are calculated again by the query service, and every value
returned as fact comes from the database. If anything fails, there is no answer.
Rules: docs/planning/CITATION_VERIFICATION.md.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

import psycopg
from psycopg_pool import ConnectionPool

from app.investigation import answer_text as wording
from app.investigation import query_repository as queries
from app.investigation.access import AccessDenied, CaseContext
from app.investigation.answer_models import (
    CalculatedClaim,
    CheckedCitation,
    CheckedClaim,
    Citation,
    ClaimKind,
    ClaimStatus,
    DraftAnswer,
    ExecutedQuery,
    GroundedAnswer,
    Metric,
    ObservedClaim,
    OpinionClaim,
    Origin,
    Outcome,
    Reason,
    SourceLine,
)
from app.investigation.case_operations import CaseOperations
from app.investigation.query_models import (
    CallFilter,
    Direction,
    Kind,
    Limitation,
    NumberFilter,
    QueryResult,
)
from app.investigation.query_service import NOT_PROOF, ONLY_IMPORTED, QueryService

_ACTION = "ANSWER_CHECKED"
_OPINIONS = frozenset({ClaimKind.HYPOTHESIS, ClaimKind.INVESTIGATOR_CONCLUSION})
# A claim gets the worst status that any check gave it.
_SEVERITY = list(ClaimStatus)
_MISSING = frozenset({
    "NO_IMPORTED_CALLS", "NOTHING_FOUND", "PERIOD_NOT_COVERED", "REJECTED_LINES",
    "FILES_NOT_IMPORTED", "CALL_TYPE_MISSING", "DURATION_MISSING"})

_REASONS = {
    # citations
    "WRONG_CASE": "The citation names another case.",
    "RECORD_NOT_FOUND": "This case has no such record.",
    "EVIDENCE_MISMATCH": "The record does not come from the cited evidence file.",
    "IMPORT_MISMATCH": "The record does not come from the cited import.",
    "FILENAME_MISMATCH": "The evidence file has another name.",
    "HASH_MISMATCH": "The hash is not the one recorded for this version of the file.",
    "SOURCE_ROW_MISMATCH": "The record stands in another line of the file.",
    "QUOTE_MISMATCH": "The line does not contain the quoted value.",
    # claims
    "INVALID_CITATION": "At least one citation is not genuine, so the claim is rejected.",
    "NO_CITATION": "The claim cites no record.",
    "SUPPORTED": "Every stated value stands in every cited line.",
    "RECALCULATED": "The same value was calculated again from the imported records.",
    "OPINION": "The citations are genuine, but records cannot verify an opinion.",
    "ONLY_AN_INVESTIGATOR_CONCLUDES": "A conclusion must come from an investigator, not from AI.",
    "JUDGEMENT_IN_FACT": "The wording judges, guesses or explains. Call records show neither "
                         "intent nor guilt. State it as a hypothesis.",
    "TEXT_NOT_SUPPORTED": "The wording contains a number, date or time that was not checked.",
    "VALUE_NOT_IN_RECORD": "The cited lines do not contain every stated value.",
    "REPLACED_EVIDENCE": "A cited line belongs to a version of the file that was replaced.",
    "CITATIONS_DISAGREE": "Some cited lines contain the stated values and others do not.",
    "CONTRADICTORY_RECORDS": "Other records of the same call give another duration, or swap caller "
                             "and called party.",
    "DIRECTION_UNCERTAIN": "In some files the caller column and the call type disagree.",
    "DIFFERENT_RESULT": "The imported records give a different result.",
    "TIE": "Several results share the first place.",
    "UNRELATED_CITATION": "Some cited lines do not belong to this result.",
    "NO_RELATED_CITATION": "No cited line belongs to this result.",
    "NO_DATA": "No imported record can answer this.",
    "PERIOD_NOT_COVERED": "The imported records do not cover the whole period, so finding nothing "
                          "shows nothing.",
    "INCOMPLETE_DATA": "Some lines could not be imported and may contain what was not found.",
    "EVIDENCE_CHANGED": "The imported files changed during the check. Ask again.",
    "EVIDENCE_NOT_FOUND": "This case has no such evidence file.",
}


def _reason(code: str, detail: str = "") -> Reason:
    return Reason(code=code, text=f"{_REASONS[code]} {detail}".strip())


@dataclass
class _Calculation:
    """A summary calculated again by the query service."""

    value: int | datetime | date | str | None
    tied: list[Any]
    support: CallFilter  # finds exactly the calls behind the value
    result: QueryResult[Any]


@dataclass
class _Verdict:
    claim: ObservedClaim | CalculatedClaim | OpinionClaim
    citations: list[CheckedCitation]
    status: ClaimStatus = ClaimStatus.VERIFIED
    reasons: list[Reason] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    def note(self, status: ClaimStatus, code: str, detail: str = "") -> None:
        self.status = max(self.status, status, key=_SEVERITY.index)
        self.reasons.append(_reason(code, detail))

    def finish(self) -> CheckedClaim:
        if self.status is not ClaimStatus.VERIFIED:
            # A sentence written by code is reserved for what is fully checked.
            self.details |= {"statement": None, "statement_ta": None}
        return CheckedClaim(
            kind=ClaimKind(self.claim.kind), status=self.status, text=self.claim.text,
            explanation=self.reasons, citations=self.citations,
            **{"statement": None, "statement_ta": None, **self.details})


@dataclass
class _Evidence:
    """What the database says about the cited lines, read in one transaction."""

    db: psycopg.Connection
    case: CaseContext
    runs: list[queries.CurrentRun]
    records: dict[UUID, dict[str, Any]]

    def run_ids(self, evidence_id: UUID | None = None) -> list[UUID]:
        return [r.run_id for r in self.runs if evidence_id in (None, r.evidence_id)]

    def lines(self, citations: Iterable[Citation]) -> list[dict[str, Any]]:
        return list({c.record_id: self.records[c.record_id] for c in citations}.values())


class AnswerService(CaseOperations):
    def __init__(
        self, pool: ConnectionPool, query_service: QueryService, computer_name: str | None = None
    ) -> None:
        super().__init__(pool, computer_name)
        self._queries = query_service

    def verify(
        self, user_id: UUID, case_id: UUID, draft: DraftAnswer, *, origin: Origin
    ) -> GroundedAnswer:
        """Check every claim. Refused as a whole if the user may not open the case."""
        with self._case(user_id, case_id, _ACTION):
            pass  # refuse before doing any work
        # Each query is one of the officer's questions, with its own audit event. They
        # run before the citations are read, so a file replaced meanwhile is noticed.
        calculations: dict[int, _Calculation | None] = {}
        cache: dict[tuple[str, str], QueryResult[Any]] = {}
        for index, claim in enumerate(draft.claims):
            if isinstance(claim, CalculatedClaim):
                try:
                    calculations[index] = self._calculate(user_id, case_id, claim, cache)
                except AccessDenied:  # the filter names a file that is not in this case
                    calculations[index] = None

        with self._case(user_id, case_id, _ACTION) as (db, case):
            queries.use_indian_time(db)
            cited = {c.record_id for claim in draft.claims for c in claim.citations}
            evidence = _Evidence(
                db, case, queries.current_runs(db, case),
                {row["record_id"]: row for row in queries.record_sources(db, case, list(cited))})
            checked = []
            for index, claim in enumerate(draft.claims):
                verdict = _Verdict(claim, [_check_citation(c, evidence) for c in claim.citations])
                if not all(c.is_valid for c in verdict.citations):
                    # Nothing else is checked: it could only make a forged source look better.
                    verdict.note(ClaimStatus.INVALID_CITATION, "INVALID_CITATION")
                elif isinstance(claim, ObservedClaim):
                    _check_observed(claim, verdict, evidence)
                elif isinstance(claim, CalculatedClaim):
                    _check_calculated(claim, calculations[index], verdict, evidence)
                else:
                    _check_opinion(claim, verdict, evidence, origin)
                checked.append(verdict.finish())
            waiting = queries.count_files_waiting(db, case)
            answer = _assemble(case_id, origin, checked, list(cache.values()), waiting)
            self._audit(
                db, _ACTION, case_id, "case", case_id, origin=origin,
                answer_outcome=answer.outcome, claim_count=len(checked),
                verified_count=answer.status_counts[ClaimStatus.VERIFIED],
                invalid_citation_count=sum(
                    not c.is_valid for claim in checked for c in claim.citations),
                evidence_ids={c.source.evidence_id for claim in checked for c in claim.citations
                              if c.source})
        return answer

    def _calculate(
        self, user_id: UUID, case_id: UUID, claim: CalculatedClaim,
        cache: dict[tuple[str, str], QueryResult[Any]],
    ) -> _Calculation:
        wanted, metric = claim.filter, claim.metric

        def ask(name: str) -> QueryResult[Any]:
            key = (name, wanted.model_dump_json())
            if key not in cache:
                service = self._queries
                match name:
                    case "summary":
                        number = NumberFilter(**wanted.model_dump())
                        cache[key] = service.number_summary(user_id, case_id, number)
                    case "contacts":
                        number = NumberFilter(**wanted.model_dump())
                        cache[key] = service.contacts(user_id, case_id, number, limit=500)
                    case "days":
                        cache[key] = service.days(
                            user_id, case_id, wanted, busiest_first=True, limit=500)
                    case _:
                        cache[key] = service.calls(user_id, case_id, wanted, limit=1)
            return cache[key]

        if metric in (Metric.TOP_CONTACT, Metric.BUSIEST_DAY):
            top = metric is Metric.TOP_CONTACT
            result = ask("contacts" if top else "days")
            tied = [r for r in result.results if r.calls == result.results[0].calls]
            values = [r.contact if top else r.day for r in tied]
            # Judge the claimed value if it shares the first place.
            place = values.index(claim.typed_value()) if claim.typed_value() in values else 0
            return _Calculation(
                values[place] if values else None, values,
                tied[place].supporting_filter if tied else wanted, result)
        if wanted.number is None:
            result = ask("days" if metric is Metric.ACTIVE_DAYS else "calls")
            return _Calculation(result.result_count, [], wanted, result)

        result = ask("summary")
        [summary] = result.results
        if metric in (Metric.FIRST_CALL_AT, Metric.LAST_CALL_AT):
            call = summary.first_call if metric is Metric.FIRST_CALL_AT else summary.last_call
            if call is None:
                return _Calculation(None, [], wanted, result)
            moment = call.started_at
            return _Calculation(moment, [], wanted.but(
                start=moment, end=moment + timedelta(microseconds=1)), result)
        support = {
            Metric.INCOMING: {"direction": Direction.INCOMING},
            Metric.OUTGOING: {"direction": Direction.OUTGOING},
            Metric.VOICE: {"kind": Kind.VOICE}, Metric.SMS: {"kind": Kind.SMS},
        }.get(metric, {})
        value = (len(result.evidence_sources) if metric is Metric.FILES
                 else getattr(summary, metric.value.lower()))
        return _Calculation(value, [], wanted.but(**support), result)


def _check_citation(citation: Citation, evidence: _Evidence) -> CheckedCitation:
    """Compare every part with the stored record. A right format proves nothing."""
    row = evidence.records.get(citation.record_id)
    if citation.case_id != evidence.case.case_id:
        problems = ["WRONG_CASE"]
    elif row is None:
        # Also the answer for a record of another case, which must not be disclosed.
        problems = ["RECORD_NOT_FOUND"]
    else:
        quoted = citation.quoted.stated() if citation.quoted else {}
        checks = {
            "EVIDENCE_MISMATCH": citation.evidence_id == row["evidence_id"],
            "IMPORT_MISMATCH": citation.run_id == row["run_id"],
            "FILENAME_MISMATCH": citation.original_filename == row["original_filename"],
            "HASH_MISMATCH": citation.evidence_sha256 == row["source_sha256"],
            "SOURCE_ROW_MISMATCH": citation.source_row == row["source_row"],
            "QUOTE_MISMATCH": all(row[name] == value for name, value in quoted.items()),
        }
        problems = [code for code, fits in checks.items() if not fits]
    if problems or row is None:
        return CheckedCitation(
            is_valid=False, problems=[_reason(code) for code in problems], source=None)
    return CheckedCitation(is_valid=True, problems=[], source=SourceLine(
        reference=f"case:{evidence.case.case_id}/file:{row['evidence_id']}"
                  f"/cdr_records:{row['record_id']}",
        label=f"{row['original_filename']}:L{row['source_row']}",
        evidence_sha256=row["source_sha256"],
        **{name: row[name] for name in ("evidence_id", "run_id", "record_id",
                                        "original_filename", "source_row", "is_current")}))


def _check_observed(claim: ObservedClaim, verdict: _Verdict, evidence: _Evidence) -> None:
    facts, lines = claim.facts.stated(), evidence.lines(claim.citations)
    if not lines:
        verdict.note(ClaimStatus.UNSUPPORTED, "NO_CITATION")
        return
    complete = [line for line in lines if all(line[n] == v for n, v in facts.items())]
    wrong = {n for line in lines for n, v in facts.items() if line[n] not in (v, None)}
    absent = {n for line in lines for n in facts if line[n] is None}
    if len(complete) == len(lines):
        verdict.reasons.append(_reason("SUPPORTED"))
    elif complete:
        verdict.note(ClaimStatus.PARTIALLY_SUPPORTED, "CITATIONS_DISAGREE", _names(wrong | absent))
    elif wrong or absent == set(facts):
        # A value that the lines contradict is false, however many others are right.
        verdict.note(ClaimStatus.UNSUPPORTED, "VALUE_NOT_IN_RECORD", _names(wrong | absent))
    else:
        verdict.note(ClaimStatus.PARTIALLY_SUPPORTED, "VALUE_NOT_IN_RECORD", _names(absent))

    _check_versions(lines, verdict)
    found = queries.conflicts_at(evidence.db, evidence.case, evidence.run_ids(),
                                 [line["started_at"] for line in lines])
    ids = {line["record_id"] for line in lines}
    if ("duration_seconds" in facts and ids & found.duration) or (
            facts.keys() & {"calling_number", "called_number"} and ids & found.direction):
        verdict.note(ClaimStatus.PARTIALLY_SUPPORTED, "CONTRADICTORY_RECORDS")

    allowed = wording.Allowed(facts.values(), [line["original_filename"] for line in lines])
    if "duration_seconds" in facts:
        allowed.add_duration(facts["duration_seconds"])
    _check_wording(claim.text, allowed, verdict)
    labels = [c.source.label for c in verdict.citations if c.source]
    labels = list(dict.fromkeys(labels))
    verdict.details["statement"] = wording.describe_facts(facts, labels)
    verdict.details["statement_ta"] = wording.describe_facts(facts, labels, "ta")


def _check_calculated(
    claim: CalculatedClaim, calculation: _Calculation | None, verdict: _Verdict,
    evidence: _Evidence,
) -> None:
    if calculation is None:
        verdict.note(ClaimStatus.INVALID_CITATION, "EVIDENCE_NOT_FOUND")
        return
    result, value, claimed = calculation.result, calculation.value, claim.typed_value()
    runs = evidence.run_ids(claim.filter.evidence_id)
    if result.searched.files != len(runs) or not {
            source.run_id for source in result.evidence_sources} <= set(runs):
        verdict.note(ClaimStatus.UNSUPPORTED, "EVIDENCE_CHANGED")
        return
    codes = {limitation.code for limitation in result.limitations}
    verdict.details = {
        "calculated_value": value.isoformat() if isinstance(value, date) else value,
        "supporting_filter": calculation.support,
        "measure": wording.metric_name(claim.metric),
        "measure_ta": wording.metric_name(claim.metric, "ta"),
    }

    if value is None or "NO_IMPORTED_CALLS" in codes:
        verdict.note(ClaimStatus.UNSUPPORTED, "NO_DATA")
        return
    if value != claimed:
        verdict.note(ClaimStatus.UNSUPPORTED, "DIFFERENT_RESULT")
    else:
        verdict.reasons.append(_reason("RECALCULATED"))
    if len(calculation.tied) > 1:
        verdict.note(ClaimStatus.PARTIALLY_SUPPORTED, "TIE")

    lines = evidence.lines(claim.citations)
    related = queries.records_matching(
        evidence.db, evidence.case, runs, calculation.support,
        {line["record_id"]: line["started_at"] for line in lines}) if lines else set()
    if value == 0:
        # Nothing can be cited for an absence. It only holds as far as the data reaches.
        if "PERIOD_NOT_COVERED" in codes:
            verdict.note(ClaimStatus.UNSUPPORTED, "PERIOD_NOT_COVERED")
        if "REJECTED_LINES" in codes:
            verdict.note(ClaimStatus.PARTIALLY_SUPPORTED, "INCOMPLETE_DATA")
    elif not lines:
        verdict.note(ClaimStatus.UNSUPPORTED, "NO_CITATION")
    elif not related:
        verdict.note(ClaimStatus.UNSUPPORTED, "NO_RELATED_CITATION")
    if lines and len(related) < len(lines) and (related or value == 0):
        verdict.note(ClaimStatus.PARTIALLY_SUPPORTED, "UNRELATED_CITATION")
    _check_versions(lines, verdict)

    if "DIRECTION_UNCERTAIN" in codes and (
            claim.metric in (Metric.INCOMING, Metric.OUTGOING) or claim.filter.direction):
        verdict.note(ClaimStatus.PARTIALLY_SUPPORTED, "DIRECTION_UNCERTAIN")
    if value and claim.metric in _DISTORTED_BY_CONFLICTS and queries.has_conflicts(
            evidence.db, evidence.case, runs, claim.filter):
        verdict.note(ClaimStatus.PARTIALLY_SUPPORTED, "CONTRADICTORY_RECORDS")

    allowed = wording.Allowed([claimed, *wording.filter_values(claim.filter)],
                              [line["original_filename"] for line in lines])
    if claim.metric is Metric.TOTAL_DURATION_SECONDS:
        allowed.add_duration(int(claim.value))
    _check_wording(claim.text, allowed, verdict)
    verdict.details["statement"] = wording.describe_calculation(claim.metric, value, claim.filter)
    verdict.details["statement_ta"] = wording.describe_calculation(
        claim.metric, value, claim.filter, "ta")


def _check_opinion(
    claim: OpinionClaim, verdict: _Verdict, evidence: _Evidence, origin: Origin
) -> None:
    verdict.note(ClaimStatus.NOT_VERIFIABLE, "OPINION")
    if claim.kind is ClaimKind.INVESTIGATOR_CONCLUSION and origin is not Origin.INVESTIGATOR:
        verdict.note(ClaimStatus.UNSUPPORTED, "ONLY_AN_INVESTIGATOR_CONCLUDES")
    lines = evidence.lines(claim.citations)
    if not lines:
        verdict.note(ClaimStatus.UNSUPPORTED, "NO_CITATION")
    # An opinion is never "partially supported", which would sound like a fact.
    _check_versions(lines, verdict, ClaimStatus.NOT_VERIFIABLE)
    allowed = wording.Allowed(
        [line[name] for line in lines for name in _QUOTABLE if line[name] is not None],
        [line["original_filename"] for line in lines])
    if not allowed.covers(claim.text):
        verdict.note(ClaimStatus.UNSUPPORTED, "TEXT_NOT_SUPPORTED")


# Contradicting records of one call are counted as separate calls.
_DISTORTED_BY_CONFLICTS = frozenset({
    Metric.CALLS, Metric.INCOMING, Metric.OUTGOING, Metric.VOICE, Metric.TOTAL_DURATION_SECONDS,
    Metric.TOP_CONTACT, Metric.BUSIEST_DAY})
_QUOTABLE = ("calling_number", "called_number", "started_at", "duration_seconds", "imei", "imsi",
             "cell_id", "tower_location")


def _check_versions(
    lines: list[dict[str, Any]], verdict: _Verdict,
    status: ClaimStatus = ClaimStatus.PARTIALLY_SUPPORTED,
) -> None:
    if not all(line["is_current"] for line in lines):
        verdict.note(status, "REPLACED_EVIDENCE")


def _check_wording(text: str, allowed: wording.Allowed, verdict: _Verdict) -> None:
    if wording.judges(text):
        verdict.note(ClaimStatus.UNSUPPORTED, "JUDGEMENT_IN_FACT")
    if not allowed.covers(text):
        verdict.note(ClaimStatus.PARTIALLY_SUPPORTED, "TEXT_NOT_SUPPORTED")


def _names(fields: Iterable[str]) -> str:
    return "Fields: " + ", ".join(sorted(wording.field_name(name) for name in fields)) + "."


def _assemble(
    case_id: UUID, origin: Origin, claims: list[CheckedClaim], results: list[QueryResult[Any]],
    files_waiting: int,
) -> GroundedAnswer:
    counts = Counter(claim.status for claim in claims)
    factual = [claim.status for claim in claims if claim.kind not in _OPINIONS]
    if factual and all(status is ClaimStatus.VERIFIED for status in factual):
        outcome, refusal = Outcome.ANSWERED, None
    elif {ClaimStatus.VERIFIED, ClaimStatus.PARTIALLY_SUPPORTED} & set(factual):
        outcome, refusal = Outcome.PARTLY_ANSWERED, None
    else:
        outcome = Outcome.REFUSED
        refusal = Reason(code="NOT_SUPPORTED_BY_EVIDENCE", text=(
            "The imported evidence does not support an answer to this question.")) if claims else (
            Reason(code="NO_CLAIMS", text="The imported evidence gave nothing to answer with."))

    limitations = {item.code: item for item in (ONLY_IMPORTED, NOT_PROOF)}
    unique = {item.model_dump_json(): item for r in results for item in r.limitations}
    notes = [*limitations.values(),
             *(item for item in unique.values() if item.code not in limitations)]
    if files_waiting:
        notes.append(Limitation(
            code="FILES_NOT_IMPORTED", count=files_waiting,
            text="Some confirmed call record files are not imported yet."))
    return GroundedAnswer(
        case_id=case_id, origin=origin, outcome=outcome, refusal=refusal,
        summary=[c.statement for c in claims if c.status is ClaimStatus.VERIFIED and c.statement],
        claims=claims, status_counts={status: counts[status] for status in ClaimStatus},
        missing_evidence=[item for item in notes if item.code in _MISSING],
        limitations=[item for item in notes if item.code not in _MISSING],
        queries=[ExecutedQuery(
            query=r.query, filter=r.filter, result_count=r.result_count, call_count=r.call_count,
            record_count=r.record_count, searched=r.searched, evidence_sources=r.evidence_sources)
            for r in results])
