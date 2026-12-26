"""Deterministic questions about the imported calls of one case (FR-8.1, FR-8.2).

No language model is involved. Each public method is a fixed question with checked
parameters, so it can later be offered to the model as a tool without giving it SQL.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from typing import Any
from uuid import UUID

import psycopg

from app.investigation import import_repository as imports
from app.investigation import query_repository as queries
from app.investigation import repositories as repo
from app.investigation.access import AccessDenied, CaseContext
from app.investigation.case_operations import CaseOperations, found
from app.investigation.models import EvidenceCategory
from app.investigation.query_models import (
    IST,
    MAX_OFFSET,
    MAX_PAGE,
    Call,
    CallFilter,
    Contact,
    Day,
    EvidenceSource,
    ImportQuality,
    Limitation,
    NumberFilter,
    NumberSummary,
    Period,
    QueryResult,
    QueryType,
    RecordSource,
    Searched,
    SharedNumber,
)

MAX_LOOKUP = 100
_ACTION = "CASE_QUERIED"

NOT_PROOF = Limitation(
    code="NOT_PROOF",
    text="Contact between numbers does not show why it happened or who was speaking. "
         "It is a lead to verify, not evidence of an offence.")
ONLY_IMPORTED = Limitation(
    code="ONLY_IMPORTED_FILES",
    text="Only call records imported in this case were searched. Calls may be missing from them.")


@dataclass
class _Question:
    """One authorised question: its transaction, and the files it may use."""

    query: QueryType
    db: psycopg.Connection
    case: CaseContext
    filter: Period | None
    runs: list[queries.CurrentRun]
    searched: Searched
    limitations: list[Limitation] = field(default_factory=lambda: [ONLY_IMPORTED])

    @property
    def run_ids(self) -> list[UUID]:
        return [run.run_id for run in self.runs]

    def note(self, code: str, text: str, count: int | None = None,
             evidence_ids: Sequence[UUID] = ()) -> None:
        self.limitations.append(
            Limitation(code=code, text=text, count=count, evidence_ids=list(evidence_ids)))


class QueryService(CaseOperations):
    def number_summary(
        self, user_id: UUID, case_id: UUID, wanted: NumberFilter
    ) -> QueryResult[NumberSummary]:
        """How many calls, in which direction, the first and the last."""
        with self._question(user_id, case_id, QueryType.NUMBER_SUMMARY, wanted) as q:
            page = queries.number_summary(q.db, q.case, q.run_ids, wanted)
            return self._answer_calls(q, page, NumberSummary, 1, 0,
                                      "Counts the calls of one number, with the first and last call.")

    def contacts(
        self, user_id: UUID, case_id: UUID, wanted: NumberFilter, *, limit: int = 100,
        offset: int = 0,
    ) -> QueryResult[Contact]:
        """The other numbers, most calls first."""
        with self._question(user_id, case_id, QueryType.CONTACTS, wanted) as q:
            limit, offset = _bounded(limit, offset)
            page = queries.contacts(q.db, q.case, q.run_ids, wanted, limit, offset)
            q.limitations.append(NOT_PROOF)
            for item in page.items:
                item["supporting_filter"] = _plain(wanted).but(contact=item["contact"])
            return self._answer_calls(q, page, Contact, limit, offset,
                                      "Lists the numbers in contact with one number, most calls first.")

    def calls(
        self, user_id: UUID, case_id: UUID, wanted: CallFilter, *, limit: int = 100,
        offset: int = 0,
    ) -> QueryResult[Call]:
        """The calls themselves, oldest first, each with its lines in the evidence."""
        with self._question(user_id, case_id, QueryType.CALLS, wanted) as q:
            limit, offset = _bounded(limit, offset)
            page = queries.calls(q.db, q.case, q.run_ids, wanted, limit, offset)
            return self._answer_calls(q, page, Call, limit, offset,
                                      "Lists calls, oldest first, with their lines in the evidence.")

    def days(
        self, user_id: UUID, case_id: UUID, wanted: CallFilter, *, busiest_first: bool = False,
        limit: int = 100, offset: int = 0,
    ) -> QueryResult[Day]:
        """Calls per calendar day in Indian time. Days without calls are not listed."""
        with self._question(user_id, case_id, QueryType.DAYS, wanted) as q:
            limit, offset = _bounded(limit, offset)
            page = queries.days(q.db, q.case, q.run_ids, wanted, busiest_first, limit, offset)
            for item in page.items:
                if wanted.number is None:
                    item |= {"incoming": None, "outgoing": None, "self_calls": None}
                midnight = datetime.combine(datetime.fromisoformat(item["day"]), time(), IST)
                item["supporting_filter"] = _plain(wanted).but(
                    start=max(filter(None, (midnight, wanted.start))),
                    end=min(filter(None, (midnight + timedelta(days=1), wanted.end))))
            return self._answer_calls(q, page, Day, limit, offset,
                                      "Counts calls per calendar day in Indian time.")

    def shared_numbers(
        self, user_id: UUID, case_id: UUID, wanted: Period, *, limit: int = 100, offset: int = 0
    ) -> QueryResult[SharedNumber]:
        """Numbers that occur in two or more evidence files of this case."""
        with self._question(user_id, case_id, QueryType.SHARED_NUMBERS, wanted) as q:
            limit, offset = _bounded(limit, offset)
            items, total, used = queries.shared_numbers(
                q.db, q.case, q.run_ids, wanted, limit, offset)
            q.limitations.append(NOT_PROOF)
            q.note("SERVICE_NUMBERS_INCLUDED", "Service numbers, such as those of an operator or a "
                                               "bank, also occur in many files.")
            files = {str(run.run_id): run for run in q.runs}
            for item in items:
                for file in item["files"]:
                    run = files[file["run_id"]]
                    file["evidence_id"] = run.evidence_id
                    file["original_filename"] = run.original_filename
                    file["supporting_filter"] = CallFilter(
                        number=item["number"], evidence_id=run.evidence_id, start=wanted.start,
                        end=wanted.end)
            return self._answer(
                q, [SharedNumber.model_validate(i) for i in items], total, limit, offset,
                "Lists numbers that occur in two or more evidence files of this case.",
                {str(run): None for run in used})

    def import_quality(self, user_id: UUID, case_id: UUID) -> QueryResult[ImportQuality]:
        """How complete the searchable data is. Details per file: the import summaries."""
        with self._question(user_id, case_id, QueryType.IMPORT_QUALITY, None) as q:
            attempts = [a for a in imports.list_summaries(q.db, q.case)
                        if a.record_type == EvidenceCategory.CDR]
            used = [a for a in attempts if a.status == "SUCCEEDED" and a.superseded_by is None]
            reasons: Counter[str] = Counter()
            warnings: Counter[str] = Counter()
            for attempt in used:
                reasons.update(attempt.reject_reasons)
                warnings.update(attempt.warnings)
            quality = ImportQuality(
                files_in_use=len(used),
                files_replaced=sum(a.superseded_by is not None for a in attempts),
                failed_attempts=sum(a.status == "FAILED" for a in attempts),
                files_waiting=queries.count_files_waiting(q.db, q.case),
                rows_read=sum(a.rows_read for a in used),
                rows_imported=sum(a.rows_imported for a in used),
                rows_rejected=sum(a.rows_rejected for a in used),
                rows_duplicate=sum(a.rows_duplicate for a in used),
                reject_reasons=dict(reasons), warnings=dict(warnings))
            return self._answer(
                q, [quality], 1, 1, 0,
                "Adds up the import results of the files that are searched.",
                {str(a.id): a.rows_imported for a in used}, records=quality.rows_imported)

    def record_sources(
        self, user_id: UUID, case_id: UUID, record_ids: Sequence[UUID]
    ) -> QueryResult[RecordSource]:
        """Where given records stand in the evidence, with the original text of each cell.

        If any of them is not a record of this case, the whole request is refused.
        """
        wanted = set(record_ids)
        with self._question(user_id, case_id, QueryType.RECORD_SOURCES, None) as q:
            rows = queries.record_sources(q.db, q.case, list(wanted)[: MAX_LOOKUP + 1])
            if len(rows) != len(wanted) or len(wanted) > MAX_LOOKUP:
                raise AccessDenied
            replaced = [row["evidence_id"] for row in rows if not row["is_current"]]
            if replaced:
                q.note("REPLACED_RECORDS", "Some records come from an earlier version of a file. "
                                           "Searches no longer use them.", len(replaced),
                       sorted(set(replaced)))
            sources = {
                row["run_id"]: EvidenceSource(
                    **{k: row[k] for k in ("evidence_id", "run_id", "original_filename",
                                           "relative_path", "source_sha256")},
                    records=sum(other["run_id"] == row["run_id"] for other in rows))
                for row in rows}
            answer = self._answer(
                q, [RecordSource.model_validate(row) for row in rows], len(rows), MAX_LOOKUP, 0,
                "Shows the original lines of given records.", {}, records=len(rows))
            return answer.model_copy(update={"evidence_sources": list(sources.values())})

    # ----- helpers --------------------------------------------------------

    @contextmanager
    def _question(
        self, user_id: UUID, case_id: UUID, query: QueryType, wanted: Period | None
    ) -> Iterator[_Question]:
        with self._case(user_id, case_id, _ACTION) as (db, case):
            queries.use_indian_time(db)
            evidence_id = wanted.evidence_id if isinstance(wanted, CallFilter) else None
            if evidence_id is not None:
                found(repo.get_evidence(db, case, evidence_id))
            runs = queries.current_runs(db, case, evidence_id)
            first, last = queries.covered_period(db, case, [run.run_id for run in runs])
            yield _Question(query, db, case, wanted, runs,
                            Searched(files=len(runs), first_call_at=first, last_call_at=last))

    def _answer_calls(
        self, q: _Question, page: queries.Page, model: type[Any], limit: int, offset: int,
        description: str,
    ) -> QueryResult[Any]:
        wanted = q.filter
        assert isinstance(wanted, CallFilter)
        if page.record_count > page.call_count:
            q.note("SAME_CALL_IN_SEVERAL_FILES", "Calls that several files contain were counted once.",
                   page.record_count - page.call_count)
        if page.unknown_kind:
            q.note("CALL_TYPE_MISSING", "For some calls the files give no type that is recognised, "
                                        "so they may be voice calls or messages.", page.unknown_kind)
        if page.without_duration:
            q.note("DURATION_MISSING", "Some calls have no duration, as is normal for messages. "
                                       "Total durations leave them out.", page.without_duration)
        if wanted.number:
            unclear = set(queries.runs_with_unclear_direction(q.db, q.case, q.run_ids, wanted.number))
            if unclear:
                q.note("DIRECTION_UNCERTAIN",
                       "In some files the caller column and the call type disagree. Directions here "
                       "follow the columns; check them against the original lines.", len(unclear),
                       [run.evidence_id for run in q.runs if run.run_id in unclear])
        return self._answer(
            q, [model.model_validate(item) for item in page.items], page.item_count, limit, offset,
            description, dict(page.records_by_run), calls=page.call_count, records=page.record_count)

    def _answer(
        self, q: _Question, results: list[Any], total: int, limit: int, offset: int,
        description: str, records_by_run: dict[str, int | None], *, calls: int | None = None,
        records: int | None = None,
    ) -> QueryResult[Any]:
        self._note_gaps(q, nothing_found=(total if calls is None else calls) == 0)
        self._audit(q.db, _ACTION, q.case.case_id, "case", q.case.case_id, query_type=q.query,
                    result_count=total, source_count=len(records_by_run),
                    evidence_ids=[run.evidence_id for run in q.runs
                                  if str(run.run_id) in records_by_run])
        wanted = q.filter
        return QueryResult(
            query=q.query, description=description, case_id=q.case.case_id,
            filter=None if wanted is None else CallFilter(**wanted.model_dump()),
            result_count=total, call_count=calls, record_count=records, limit=limit, offset=offset,
            has_more=offset + len(results) < total, results=results,
            evidence_sources=[
                EvidenceSource(
                    evidence_id=run.evidence_id, run_id=run.run_id,
                    original_filename=run.original_filename, relative_path=run.relative_path,
                    source_sha256=run.source_sha256, records=records_by_run[str(run.run_id)])
                for run in q.runs if str(run.run_id) in records_by_run],
            searched=q.searched, limitations=q.limitations)

    @staticmethod
    def _note_gaps(q: _Question, nothing_found: bool) -> None:
        if not q.runs:
            q.note("NO_IMPORTED_CALLS", "No call records are imported for this search.")
        elif nothing_found:
            q.note("NOTHING_FOUND", "No imported record matches. This does not show that no call "
                                    "took place.")
        rejected = [run for run in q.runs if run.rows_rejected]
        if rejected:
            q.note("REJECTED_LINES", "Some lines of these files could not be imported and were not "
                                     "searched.", sum(run.rows_rejected for run in rejected),
                   [run.evidence_id for run in rejected])
        first, last = q.searched.first_call_at, q.searched.last_call_at
        start, end = (q.filter.start, q.filter.end) if q.filter else (None, None)
        if first and last and (
            (start and start.date() < first.date())
            or (end and (end - timedelta(microseconds=1)).date() > last.date())
        ):
            q.note("PERIOD_NOT_COVERED", "Part of the period lies before the first or after the last "
                                         "imported call.")


def _bounded(limit: int, offset: int) -> tuple[int, int]:
    return max(1, min(limit, MAX_PAGE)), max(0, min(offset, MAX_OFFSET))


def _plain(wanted: CallFilter) -> CallFilter:
    return CallFilter(**wanted.model_dump())
