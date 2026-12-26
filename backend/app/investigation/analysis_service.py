"""Questions that connect all records of a case. No language model is involved.

Everything is calculated by the database, and everything found names its lines in the
evidence (FR-2.4, FR-8.1, FR-8.3 to 8.6, FR-9.1 to 9.3).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import psycopg

from app.investigation import analysis_repository as analysis
from app.investigation import analysis_text as text
from app.investigation import query_repository as queries
from app.investigation import repositories as repo
from app.investigation.access import AccessDenied, CaseContext, accessible_case_ids
from app.investigation.analysis_models import (
    MAX_RECORDS,
    CallProfile,
    CaseMatch,
    CaseSummary,
    ContactCount,
    DayEvents,
    Event,
    Lead,
    LeadRequest,
    Leads,
    LeadType,
    LinkedCase,
    Payment,
    PaymentRequest,
    Payments,
    Profile,
    ProfileRequest,
    Reference,
    Rules,
    SessionProfile,
    SourceLineView,
    SourceRequest,
    Step,
    Subscriber,
    SummaryFile,
    Timeline,
    TimelineRequest,
)
from app.investigation.case_operations import CaseOperations
from app.investigation.legal import LegalAnswer, suggest
from app.investigation.models import EvidenceCategory
from app.investigation.query_models import CallFilter, Limitation, Period
from app.investigation.query_service import NOT_PROOF

CDR, IPDR, CAF, BANK = (EvidenceCategory.CDR, EvidenceCategory.IPDR, EvidenceCategory.CAF,
                        EvidenceCategory.BANK_STATEMENT)
ONLY_IMPORTED = Limitation(
    code="ONLY_IMPORTED_FILES",
    text="Only records imported in this case were searched. Others may be missing.")
Finder = Callable[
    [psycopg.Connection, CaseContext, list[UUID], Period, Rules], list[dict[str, Any]]]
_FINDERS: dict[LeadType, tuple[Finder, EvidenceCategory]] = {
    LeadType.NIGHT_ACTIVITY: (analysis.night_activity, CDR),
    LeadType.ACTIVITY_SPIKE: (analysis.activity_spikes, CDR),
    LeadType.CALL_FORWARDING: (analysis.call_forwarding, CDR),
    LeadType.RAPID_CREDIT_DEBIT: (analysis.rapid_credit_debit, BANK),
    LeadType.ROUND_AMOUNTS: (analysis.round_amounts, BANK),
    LeadType.CALL_NEAR_PAYMENT: (analysis.calls_near_payments, BANK),
    LeadType.SHARED_IP: (analysis.shared_addresses, IPDR),
}
_TOP = 5


@dataclass
class _Work:
    db: psycopg.Connection
    case: CaseContext
    user_id: UUID
    runs: list[UUID]

    def references(self, kind: EvidenceCategory, ids: Iterable[UUID]) -> dict[UUID, Reference]:
        found = analysis.references(self.db, kind, ids)
        return {key: Reference(**row) for key, row in found.items()}

    def listed(self, kind: EvidenceCategory, ids: list[UUID]) -> list[Reference]:
        found = self.references(kind, ids)
        return [found[i] for i in ids]


class AnalysisService(CaseOperations):
    def profile(self, user_id: UUID, case_id: UUID, wanted: ProfileRequest) -> Profile:
        """What the records of this case say about one number (FR-8.1)."""
        with self._work(user_id, case_id, "PROFILE_VIEWED") as w:
            calls = CallFilter(number=wanted.number, start=wanted.start, end=wanted.end)
            [summary] = queries.number_summary(w.db, w.case, w.runs, calls).items
            contacts = queries.contacts(w.db, w.case, w.runs, calls, 100_000, 0).items
            forms = analysis.subscribers(w.db, w.case, w.runs, wanted.number)
            paid, totals = analysis.payments(
                w.db, w.case, w.runs,
                PaymentRequest(start=wanted.start, end=wanted.end, limit=MAX_RECORDS),
                mentions=wanted.number)
            matches = self._matches(w, wanted.number)
            sources = w.references(CAF, [f["id"] for f in forms])
            notes = [ONLY_IMPORTED, NOT_PROOF]
            if paid:
                notes.append(text.TEXT_MATCH)
            self._audit(w.db, "PROFILE_VIEWED", case_id, "case", case_id,
                        link_count=len(matches), result_count=summary["calls"])
            return Profile(
                number=wanted.number,
                calls=CallProfile(
                    first_at=summary["first_call"] and summary["first_call"]["started_at"],
                    last_at=summary["last_call"] and summary["last_call"]["started_at"],
                    unique_contacts=summary["contacts"],
                    repeat_contacts=sum(c["calls"] > 1 for c in contacts),
                    top_contacts=[ContactCount(contact=c["contact"], calls=c["calls"])
                                  for c in contacts[:_TOP]],
                    **{k: summary[k] for k in ("calls", "incoming", "outgoing", "sms",
                                               "total_duration_seconds", "active_days")}),
                subscribers=[Subscriber(source=sources[f["id"]], **_pick(f, Subscriber))
                             for f in forms],
                sessions=SessionProfile(**analysis.session_profile(
                    w.db, w.case, w.runs, wanted.number, wanted)),
                payments=self._payments(w, paid), payment_count=totals["total"],
                other_cases=[other for match in matches for other in match.other_cases],
                limitations=notes)

    def links(self, user_id: UUID, case_id: UUID) -> list[CaseMatch]:
        """Numbers, devices, accounts, names and addresses that another case also has."""
        with self._work(user_id, case_id, "CASE_LINKS_VIEWED") as w:
            matches = self._matches(w)
            self._audit(w.db, "CASE_LINKS_VIEWED", case_id, "case", case_id,
                        link_count=len(matches))
            return matches

    def timeline(self, user_id: UUID, case_id: UUID, wanted: TimelineRequest) -> Timeline:
        with self._work(user_id, case_id, "TIMELINE_VIEWED") as w:
            rows, by_day = analysis.timeline(w.db, w.case, w.runs, wanted)
            total = sum(day["count"] for day in by_day)
            kinds = {"CALL": CDR, "SMS": CDR, "SESSION": IPDR, "PAYMENT": BANK}
            sources: dict[UUID, Reference] = {}
            for kind in {kinds[row["kind"]] for row in rows}:
                sources |= w.references(kind, [r["id"] for r in rows if kinds[r["kind"]] is kind])
            notes = [ONLY_IMPORTED]
            if any(not row["has_time"] for row in rows):
                notes.append(text.DAY_ONLY)
            if wanted.number and any(row["kind"] == "PAYMENT" for row in rows):
                notes.append(text.TEXT_MATCH)
            self._audit(w.db, "TIMELINE_VIEWED", case_id, "case", case_id, result_count=total)
            return Timeline(
                events=[Event(at=r["at"], kind=r["kind"], has_time=r["has_time"],
                              details=r["details"], source=sources[r["id"]]) for r in rows],
                total=total, by_day=[DayEvents(**day) for day in by_day], limitations=notes)

    def payments(self, user_id: UUID, case_id: UUID, wanted: PaymentRequest) -> Payments:
        with self._work(user_id, case_id, "PAYMENTS_VIEWED") as w:
            rows, totals = analysis.payments(w.db, w.case, w.runs, wanted)
            self._audit(w.db, "PAYMENTS_VIEWED", case_id, "case", case_id,
                        result_count=totals["total"])
            return Payments(results=self._payments(w, rows), limitations=[ONLY_IMPORTED], **totals)

    def sources(
        self, user_id: UUID, case_id: UUID, wanted: SourceRequest
    ) -> list[SourceLineView]:
        """The original lines of records. One unknown record refuses the whole request."""
        with self._work(user_id, case_id, "SOURCES_VIEWED") as w:
            ids = list(set(wanted.record_ids))
            if wanted.record_type not in analysis.RECORD_TABLES:
                raise AccessDenied
            rows = analysis.source_lines(w.db, w.case, wanted.record_type, ids)
            if len(rows) != len(ids):
                raise AccessDenied
            self._audit(w.db, "SOURCES_VIEWED", case_id, "case", case_id, result_count=len(rows),
                        evidence_ids=[row["evidence_id"] for row in rows])
            return [SourceLineView(**row) for row in rows]

    def leads(self, user_id: UUID, case_id: UUID, wanted: LeadRequest) -> Leads:
        with self._work(user_id, case_id, "LEADS_VIEWED") as w:
            found = self._leads(w, wanted)
            notes = [text.LEADS_ONLY, ONLY_IMPORTED]
            if any(lead.type is LeadType.SHARED_IP for lead in found):
                notes.append(text.SHARED_ADDRESS)
            self._audit(w.db, "LEADS_VIEWED", case_id, "case", case_id, result_count=len(found))
            return Leads(leads=found, rules=wanted.rules, limitations=notes)

    def next_steps(self, user_id: UUID, case_id: UUID) -> list[Step]:
        with self._work(user_id, case_id, "NEXT_STEPS_VIEWED") as w:
            steps = self._steps(w, self._matches(w))
            self._audit(w.db, "NEXT_STEPS_VIEWED", case_id, "case", case_id,
                        result_count=len(steps))
            return steps

    def summary(self, user_id: UUID, case_id: UUID) -> CaseSummary:
        """Every evidence file, the main findings and what is missing (FR-9.3)."""
        with self._work(user_id, case_id, "SUMMARY_VIEWED") as w:
            matches = self._matches(w)
            files = [SummaryFile(**row) for row in analysis.files(w.db, w.case)]
            self._audit(w.db, "SUMMARY_VIEWED", case_id, "case", case_id,
                        source_count=len(files))
            return CaseSummary(
                files=files, leads=self._leads(w, LeadRequest()), links=matches,
                next_steps=self._steps(w, matches),
                limitations=[text.LEADS_ONLY, ONLY_IMPORTED],
                **analysis.covered(w.db, w.case, w.runs))

    def legal(self, user_id: UUID, case_id: UUID) -> LegalAnswer:
        """Only for an explicit request. Every suggestion names the facts behind it."""
        summary = self.summary(user_id, case_id)
        with self._case(user_id, case_id, "LEGAL_REFERENCES_VIEWED") as (db, case):
            answer = suggest(repo.get_case(db, case).incident_date, summary)
            self._audit(db, "LEGAL_REFERENCES_VIEWED", case_id, "case", case_id,
                        result_count=len(answer.suggestions))
            return answer

    # ----- helpers --------------------------------------------------------

    @contextmanager
    def _work(self, user_id: UUID, case_id: UUID, action: str) -> Iterator[_Work]:
        with self._case(user_id, case_id, action) as (db, case):
            queries.use_indian_time(db)
            yield _Work(db, case, user_id, analysis.runs_in_use(db, [case_id]))

    @staticmethod
    def _payments(w: _Work, rows: list[dict[str, Any]]) -> list[Payment]:
        sources = w.references(BANK, [row["id"] for row in rows])
        return [Payment(source=sources[row["id"]], **_pick(row, Payment)) for row in rows]

    @staticmethod
    def _matches(w: _Work, value: str | None = None) -> list[CaseMatch]:
        others = [c for c in accessible_case_ids(w.db, w.user_id) if c != w.case.case_id]
        rows = analysis.matches_in_other_cases(
            w.db, w.runs, analysis.runs_in_use(w.db, others), value)
        sources: dict[UUID, Reference] = {}
        for kind in analysis.RECORD_TABLES:
            ids = [row[f"{side}_id"] for row in rows for side in ("own", "other")
                   if row[f"{side}_type"] == kind]
            if ids:
                sources |= w.references(kind, ids)
        matches: dict[tuple[str, str], CaseMatch] = {}
        for row in rows:
            match = matches.setdefault(
                (row["entity_type"], row["value"]),
                CaseMatch(entity_type=row["entity_type"], value=row["value"],
                          source=sources[row["own_id"]], other_cases=[]))
            match.other_cases.append(LinkedCase(
                case_id=row["other_case"], crime_number=row["crime_number"],
                source=sources[row["other_id"]]))
        return list(matches.values())

    @staticmethod
    def _leads(w: _Work, wanted: LeadRequest) -> list[Lead]:
        leads = []
        for kind in dict.fromkeys(wanted.types):
            finder, record_type = _FINDERS[kind]
            rows = finder(w.db, w.case, w.runs, wanted, wanted.rules)
            sources = w.references(record_type, {i for row in rows for i in row["ids"]})
            sources |= w.references(CDR, {i for row in rows for i in row.get("more_ids", ())})
            for row in rows:
                subject = row["subject"] or "-"
                english, tamil = text.lead(kind, subject, row["facts"], wanted.rules)
                leads.append(Lead(
                    type=kind, subject=subject, facts=row["facts"], text_en=english,
                    text_ta=tamil, record_count=row["record_count"],
                    records=[sources[i] for i in (*row["ids"], *row.get("more_ids", ()))]))
        return leads

    @staticmethod
    def _steps(w: _Work, matches: list[CaseMatch]) -> list[Step]:
        steps: list[Step] = []

        def add(code: str, subject: str, template: str | None, records: list[Reference],
                evidence_ids: Iterable[UUID] = (), **words: object) -> None:
            english, tamil = text.step(code, subject=subject, **words)
            steps.append(Step(
                code=code, subject=subject, text_en=english, text_ta=tamil, template=template,
                records=records,
                evidence_ids=list(dict.fromkeys(evidence_ids or (r.evidence_id for r in records)))))

        for row in analysis.files(w.db, w.case):
            if row["processing_status"] in ("REGISTERED", "CONFIRMED") and (
                    row["category"] in analysis.RECORD_TABLES):
                add("IMPORT_FILE", row["original_filename"], None, [], [row["evidence_id"]])
        for row in analysis.contacts_without(w.db, w.case, w.runs, _TOP):
            records = w.listed(CDR, row["ids"])
            if not row["has_form"]:
                add("REQUEST_SUBSCRIBER_DETAILS", row["number"], "LETTER_TELECOM", records,
                    calls=row["calls"])
            if not row["has_own_file"]:
                add("REQUEST_CALL_RECORDS", row["number"], "LETTER_TELECOM", records,
                    calls=row["calls"])
        for row in analysis.largest_recipients(w.db, w.case, w.runs, _TOP):
            add("TRACE_RECIPIENT_ACCOUNT", row["subject"], "LETTER_BANK",
                w.listed(BANK, row["ids"]), amount=text.rupees(row["paise"]),
                payments=row["payments"])
        for row in analysis.addresses_without_subscriber(w.db, w.case, w.runs, _TOP):
            add("IDENTIFY_IP_USER", row["subject"], "LETTER_TELECOM", w.listed(IPDR, row["ids"]),
                sessions=row["sessions"])
        for row in analysis.forms_with_address(w.db, w.case, w.runs, _TOP):
            add("VERIFY_ADDRESS", row["subject"], None, w.listed(CAF, row["ids"]))
        for match in matches[:_TOP]:
            for other in match.other_cases[:1]:
                add("COMPARE_WITH_CASE", match.value, None, [match.source, other.source],
                    case=other.crime_number)
        return steps


def _pick(row: dict[str, Any], model: type[Any]) -> dict[str, Any]:
    return {name: row[name] for name in model.model_fields if name != "source"}
