"""Case operations: authorise, change, audit, in one transaction each.

``user_id`` must come from an authenticated session, never from request data.
"""

from __future__ import annotations

import dataclasses
import itertools
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import psycopg
from psycopg_pool import ConnectionPool

from app.db.paths import app_folder
from app.db.session import user_transaction
from app.investigation import audit
from app.investigation import import_repository as imports
from app.investigation import repositories as repo
from app.investigation.access import (
    AccessDenied,
    CaseContext,
    accessible_case_ids,
    require_role,
)
from app.investigation.case_operations import CaseOperations, found
from app.investigation.entity_values import normalize
from app.investigation.evidence_files import (
    EvidenceFileError,
    identify_file,
    list_files,
    locate_file,
)
from app.investigation.file_types import detect
from app.investigation.models import (
    EVIDENCE_TRANSITIONS,
    FINDING_TRANSITIONS,
    Assignment,
    AuditEvent,
    CallRecord,
    Case,
    CaseLink,
    CaseStatus,
    Colleague,
    Evidence,
    EvidenceCategory,
    FileType,
    Finding,
    FindingStatus,
    ImportSummary,
    NewCase,
    NewFinding,
    NewOccurrence,
    Occurrence,
    ProcessingStatus,
    RejectedLine,
    Role,
    ScanResult,
    SourceReference,
    UnreadableFile,
)
from app.ocr.store import pages_left_out, stored_lines
from app.parsers.registry import PARSERS, parser_for
from app.parsers.source_file import ImportFileError, check_file
from app.parsers.table_file import RejectedRow
from app.parsers.table_source import TableLines, open_table
from app.progress import Activity, Progress, Running, Step, Work

MAX_ROWS = 500
IMPORT_BATCH = 2_000
_SCANNED = frozenset({FileType.PDF_SCANNED, FileType.IMAGE})  # read from the stored text
_READABLE = frozenset(
    {FileType.CSV, FileType.TEXT, FileType.EXCEL, FileType.PDF_TEXT}) | _SCANNED


class Conflict(Exception):
    """The request does not fit the current state. Safe to show; contains no case data."""

    code = "conflict"


class EarlierVersionImported(Conflict):
    """A choice for the investigator: replace the earlier version's records, or stop."""

    code = "earlier_version_imported"


class InvestigationService(CaseOperations):
    def __init__(
        self, pool: ConnectionPool, computer_name: str | None = None,
        progress: Progress | None = None,
    ) -> None:
        super().__init__(pool, computer_name)
        self._progress = progress or Progress()

    def activity(self, user_id: UUID, case_id: UUID) -> list[Activity]:
        with self._case(user_id, case_id, "ACTIVITY_READ"):
            return self._progress.list(user_id, case_id)

    # ----- cases ----------------------------------------------------------

    def create_case(self, user_id: UUID, new: NewCase) -> Case:
        with self._denials_audited(user_id, "CASE_CREATED"):
            with user_transaction(self._pool, user_id) as db:
                require_role(db, user_id, Role.INVESTIGATOR)
                case = repo.insert_case(db, user_id, new)
                self._audit(db, "CASE_CREATED", case.id, "case", case.id)
                return case

    def list_cases(self, user_id: UUID) -> list[Case]:
        with user_transaction(self._pool, user_id) as db:
            return repo.list_cases(db, accessible_case_ids(db, user_id))

    def open_case(self, user_id: UUID, case_id: UUID) -> Case:
        with self._case(user_id, case_id, "CASE_OPENED") as (db, case):
            self._audit(db, "CASE_OPENED", case_id, "case", case_id)
            return repo.get_case(db, case)

    def set_case_status(self, user_id: UUID, case_id: UUID, status: CaseStatus) -> None:
        action = "CASE_STATUS_CHANGED"
        with self._case(user_id, case_id, action, owner_only=True) as (db, case):
            before = repo.get_case(db, case).status
            if before == status:
                raise Conflict(f"case is already {status}")
            repo.set_case_status(db, case, status)
            self._audit(db, action, case_id, "case", case_id, from_status=before, to_status=status)

    def set_evidence_folder(self, user_id: UUID, case_id: UUID, folder: Path) -> None:
        # Network paths are refused before they are touched: opening one would
        # contact another computer (FR-14.2). A connected drive has a letter.
        if folder.drive.startswith("\\\\"):
            raise Conflict("choose a folder on this computer or a connected drive")
        if not folder.is_absolute() or not folder.is_dir():
            raise Conflict("evidence folder must be an existing folder")
        # Generated documents would otherwise be found as evidence (FR-12.6).
        own, chosen = app_folder().resolve(), folder.resolve()
        if own.is_relative_to(chosen) or chosen.is_relative_to(own):
            raise Conflict("this folder holds the program's own files; choose the evidence folder")
        action = "EVIDENCE_FOLDER_SET"
        with self._case(user_id, case_id, action, owner_only=True) as (db, case):
            if not repo.set_evidence_folder(db, case, str(folder)):
                raise Conflict("this case already has an evidence folder")
            self._audit(db, action, case_id, "case", case_id)

    def assign_investigator(self, user_id: UUID, case_id: UUID, investigator_id: UUID) -> None:
        action = "CASE_ASSIGNED"
        with self._case(user_id, case_id, action, owner_only=True) as (db, case):
            if investigator_id == user_id:
                raise Conflict("the case owner already has access")
            try:
                require_role(db, investigator_id, Role.INVESTIGATOR)
            except AccessDenied:
                raise Conflict("cases can only be assigned to an active investigator") from None
            with _unique("this investigator is already assigned"), db.transaction():
                repo.insert_assignment(db, case, investigator_id)
            self._audit(db, action, case_id, "user", investigator_id)

    def revoke_assignment(self, user_id: UUID, case_id: UUID, investigator_id: UUID) -> None:
        action = "CASE_ASSIGNMENT_REVOKED"
        with self._case(user_id, case_id, action, owner_only=True) as (db, case):
            if not repo.revoke_assignment(db, case, investigator_id):
                raise Conflict("this investigator is not assigned")
            self._audit(db, action, case_id, "user", investigator_id)

    def list_assignments(self, user_id: UUID, case_id: UUID) -> list[Assignment]:
        with self._case(user_id, case_id, "CASE_ASSIGNMENTS_LISTED") as (db, case):
            return repo.list_assignments(db, case)

    def list_colleagues(self, user_id: UUID) -> list[Colleague]:
        with self._denials_audited(user_id, "INVESTIGATORS_LISTED"):
            with user_transaction(self._pool, user_id) as db:
                require_role(db, user_id, Role.INVESTIGATOR)
                return repo.list_colleagues(db, user_id)

    # ----- evidence -------------------------------------------------------

    def scan_folder(self, user_id: UUID, case_id: UUID) -> ScanResult:
        """Register every new or changed file in the case folder (FR-3.1, FR-4.1).

        Nothing is parsed. One bad file never stops the others (FR-3.5).
        """
        action = "FOLDER_SCANNED"
        folder = self.evidence_folder(user_id, case_id, action)
        known: dict[str, set[str]] = {}
        for item in self.list_evidence(user_id, case_id):
            known.setdefault(item.relative_path, set()).add(item.sha256)

        found = list_files(folder)
        new, unchanged = [], 0
        changed: list[str] = []
        unreadable: list[UnreadableFile] = []
        with self._progress.of(user_id, case_id, Work.SCAN, Step.READING_FILES) as work:
            work.step(Step.READING_FILES, len(found))
            for relative_path in work.counted(found):
                if not _can_be_stored(relative_path):
                    shown = relative_path.encode("utf-8", "replace").decode("utf-8")
                    unreadable.append(UnreadableFile(shown, "NAME_NOT_SUPPORTED"))
                    continue
                try:
                    file = identify_file(folder, relative_path)
                    if file.sha256 in known.get(relative_path, ()):
                        unchanged += 1
                        continue
                    new.append((file, detect(folder / relative_path)))
                except (EvidenceFileError, OSError):
                    unreadable.append(UnreadableFile(relative_path, "CANNOT_BE_READ"))
                    continue
                if relative_path in known:
                    changed.append(relative_path)
        missing = sorted(known.keys() - set(found))

        with self._case(user_id, case_id, action) as (db, case):
            with _unique("the folder is already being scanned"), db.transaction():
                stored = [repo.insert_evidence(db, case, file, kind) for file, kind in new]
            for evidence in stored:
                self._audit_registration(db, evidence)
            self._audit(db, action, case_id, "case", case_id, new_count=len(new),
                        unchanged_count=unchanged, changed_count=len(changed),
                        missing_count=len(missing), unreadable_count=len(unreadable))
        return ScanResult(len(new), unchanged, changed, missing, unreadable)

    def confirm_evidence(self, user_id: UUID, case_id: UUID, evidence_ids: list[UUID]) -> None:
        """Choose files for parsing (FR-3.3). Either all are confirmed or none."""
        action = "EVIDENCE_CONFIRMED"
        with self._case(user_id, case_id, action) as (db, case):
            # In one order, so two overlapping requests cannot block each other.
            for evidence_id in sorted(set(evidence_ids)):
                evidence = found(repo.get_evidence(db, case, evidence_id, lock=True))
                if evidence.processing_status not in (
                    ProcessingStatus.REGISTERED, ProcessingStatus.FAILED
                ):
                    raise Conflict(
                        f"a file with status {evidence.processing_status} cannot be confirmed"
                    )
                repo.update_evidence(db, case, evidence_id, status=ProcessingStatus.CONFIRMED)
                self._audit(db, action, case_id, "evidence", evidence_id,
                            from_status=evidence.processing_status,
                            to_status=ProcessingStatus.CONFIRMED)

    def register_evidence(
        self, user_id: UUID, case_id: UUID, relative_path: str,
        category: EvidenceCategory | None = None, provenance_note: str | None = None,
    ) -> Evidence:
        """Register one file, optionally stating its record type instead of detecting it."""
        action = "EVIDENCE_REGISTERED"
        folder = self.evidence_folder(user_id, case_id, action)
        file = identify_file(folder, relative_path)  # can be slow, so outside a transaction
        kind = detect(folder / file.relative_path)
        if category is not None:
            kind = dataclasses.replace(kind, category=category)
        with self._case(user_id, case_id, action) as (db, case):
            with _unique("this exact file is already registered"), db.transaction():
                evidence = repo.insert_evidence(db, case, file, kind, provenance_note)
            self._audit_registration(db, evidence)
            return evidence

    def list_evidence(self, user_id: UUID, case_id: UUID) -> list[Evidence]:
        with self._case(user_id, case_id, "EVIDENCE_LISTED") as (db, case):
            return repo.list_evidence(db, case)

    def verify_evidence_integrity(self, user_id: UUID, case_id: UUID, evidence_id: UUID) -> bool:
        """Hash the original again. False if it changed, moved or cannot be read."""
        action = "EVIDENCE_INTEGRITY_CHECKED"
        folder = self.evidence_folder(user_id, case_id, action)
        with self._case(user_id, case_id, action) as (db, case):
            stored = found(repo.get_evidence(db, case, evidence_id))
        try:
            matches = identify_file(folder, stored.relative_path).sha256 == stored.sha256
        except EvidenceFileError:
            matches = False
        with self._case(user_id, case_id, action) as (db, _case):
            self._audit(db, action, case_id, "evidence", evidence_id, matches_original=matches)
        return matches

    def set_evidence_status(
        self, user_id: UUID, case_id: UUID, evidence_id: UUID, status: ProcessingStatus
    ) -> None:
        action = "EVIDENCE_STATUS_CHANGED"
        with self._case(user_id, case_id, action) as (db, case):
            before = found(repo.get_evidence(db, case, evidence_id, lock=True)).processing_status
            if status not in EVIDENCE_TRANSITIONS[ProcessingStatus(before)]:
                raise Conflict(f"evidence cannot change from {before} to {status}")
            repo.update_evidence(db, case, evidence_id, status=status)
            self._audit(db, action, case_id, "evidence", evidence_id,
                        from_status=before, to_status=status)

    def correct_evidence_category(
        self, user_id: UUID, case_id: UUID, evidence_id: UUID, category: EvidenceCategory
    ) -> None:
        action = "EVIDENCE_CATEGORY_CORRECTED"
        with self._case(user_id, case_id, action) as (db, case):
            evidence = found(repo.get_evidence(db, case, evidence_id, lock=True))
            if evidence.processing_status in (
                ProcessingStatus.PROCESSING, ProcessingStatus.PROCESSED
            ):
                raise Conflict("the category cannot change once processing has started")
            repo.update_evidence(db, case, evidence_id, category=category)
            self._audit(db, action, case_id, "evidence", evidence_id, category=category)

    # ----- imports --------------------------------------------------------

    def import_evidence(
        self, user_id: UUID, case_id: UUID, evidence_id: UUID, *,
        replace_earlier_version: bool = False,
    ) -> ImportSummary:
        """Parse one confirmed file into records of its type (FR-5.1 to FR-5.6).

        One transaction: either every record, the summary and the audit event
        exist, or none do. After a crash the file is still CONFIRMED and can
        simply be imported again. A file that cannot be imported gives a summary
        with status FAILED and a code.
        """
        action = "EVIDENCE_IMPORTED"
        started_at = datetime.now(UTC)
        folder = self.evidence_folder(user_id, case_id, action)
        with self._case(user_id, case_id, action) as (db, case):
            evidence = _importable(repo.get_evidence(db, case, evidence_id))
        try:
            try:
                path = locate_file(folder, evidence.relative_path)
                with self._progress.of(user_id, case_id, Work.IMPORT, Step.CHECKING_FILE,
                                       evidence_id) as work:
                    encoding = check_file(path, evidence.sha256)
                    work.step(Step.READING_ROWS)
                    with self._case(user_id, case_id, action) as (db, case):
                        run_id = self._import_records(
                            db, case, evidence_id, path, encoding, started_at,
                            replace_earlier_version, work)
            except OSError:
                raise EvidenceFileError("evidence file is missing or cannot be read") from None
        except ImportFileError as failure:
            with self._case(user_id, case_id, action) as (db, case):
                evidence = self._lock_for_import(db, case, evidence_id)
                run_id = imports.insert_run(
                    db, case, evidence, parser_for(_record_type(evidence)).parser_version,
                    _record_type(evidence), started_at)
                imports.finish_run(db, case, run_id, failure_code=failure.code,
                                   failure_fields=failure.fields)
                self._finish_evidence(db, case, evidence_id, run_id)
        return self.get_import(user_id, case_id, run_id)

    def _import_records(
        self, db: psycopg.Connection, case: CaseContext, evidence_id: UUID, path: Path,
        encoding: str, started_at: datetime, replace_earlier_version: bool, work: Running,
    ) -> UUID:
        evidence = self._lock_for_import(db, case, evidence_id)
        if imports.content_is_imported(db, case, evidence.sha256):
            raise Conflict("a file with exactly this content is already imported in this case")
        earlier = imports.current_runs_of_file(db, case, evidence.relative_path)
        if earlier and not replace_earlier_version:
            raise EarlierVersionImported("an earlier version of this file is already imported")

        record_type = _record_type(evidence)
        run_id = imports.insert_run(
            db, case, evidence, parser_for(record_type).parser_version, record_type, started_at)
        file_type = FileType(evidence.file_type)
        if file_type in _SCANNED:
            lines = TableLines((x for x in stored_lines(db, case, evidence_id)), Counter())
        else:
            lines = open_table(path, file_type, encoding, evidence.sha256)
        source = parser_for(record_type)(lines)
        warnings: Counter[str] = Counter()
        imported = rejected = duplicate = 0
        for batch in itertools.batched(source.rows(), IMPORT_BATCH):
            records = [row for row in batch if not isinstance(row, RejectedRow)]
            others = [row for row in batch if isinstance(row, RejectedRow)]
            imports.insert_records(db, case, evidence_id, run_id, record_type, records)
            imports.insert_rejects(db, case, run_id, others)
            for record in records:
                warnings.update(record.warnings)
            repeated = sum(row.duplicate_of is not None for row in others)
            imported += len(records)
            duplicate += repeated
            rejected += len(others) - repeated
            work.advance(len(batch))
        work.step(Step.SAVING)
        warnings += source.file_warnings
        if file_type in _SCANNED:
            warnings["READ_FROM_SCAN"] = 1
            warnings["PAGES_LEFT_OUT"] = pages_left_out(db, case, evidence_id)
            warnings += Counter()  # drops a zero
        if encoding == "cp1252" and file_type in (FileType.CSV, FileType.TEXT):
            warnings["ENCODING_ASSUMED"] = 1
        overlap = imports.count_records_in_other_files(db, case, run_id, record_type, earlier)
        if overlap:
            is_call = record_type == EvidenceCategory.CDR
            warnings["CALL_ALSO_IN_OTHER_FILE" if is_call else "RECORD_ALSO_IN_OTHER_FILE"] = overlap

        with _unique("a file with exactly this content is already imported in this case"):
            imports.finish_run(
                db, case, run_id, failure_code=None if imported else "NO_VALID_ROWS",
                header_row=source.header_row, source_columns=source.columns, imported=imported,
                rejected=rejected, duplicate=duplicate, warnings=dict(warnings))
        if imported:
            imports.supersede_runs(db, case, earlier, run_id)
        self._finish_evidence(db, case, evidence_id, run_id, replaced_earlier=bool(earlier))
        return run_id

    def _lock_for_import(
        self, db: psycopg.Connection, case: CaseContext, evidence_id: UUID
    ) -> Evidence:
        evidence = found(repo.get_evidence(db, case, evidence_id))
        try:
            imports.lock_file_versions(db, case, evidence.relative_path)
        except psycopg.errors.LockNotAvailable:
            raise Conflict("this file is being imported or changed right now") from None
        return _importable(repo.get_evidence(db, case, evidence_id))

    def _finish_evidence(
        self, db: psycopg.Connection, case: CaseContext, evidence_id: UUID, run_id: UUID,
        replaced_earlier: bool = False,
    ) -> None:
        """Move the file on and write the one audit event of this import."""
        [run] = imports.list_summaries(db, case, run_id)
        failed = run.failure_code is not None
        status = ProcessingStatus.FAILED if failed else ProcessingStatus.PROCESSED
        repo.update_evidence(db, case, evidence_id, status=status)
        details = {"failure_code": run.failure_code} if run.failure_code else {}
        self._audit(
            db, "EVIDENCE_IMPORTED", case.case_id, "evidence", evidence_id,
            outcome=audit.Outcome.FAILED if failed else audit.Outcome.SUCCESS,
            to_status=status, parser_version=run.parser_version, read_count=run.rows_read,
            imported_count=run.rows_imported, rejected_count=run.rows_rejected,
            duplicate_count=run.rows_duplicate, warning_count=run.warning_count,
            replaced_earlier=replaced_earlier and not failed, **details,
        )

    def list_imports(self, user_id: UUID, case_id: UUID) -> list[ImportSummary]:
        with self._case(user_id, case_id, "IMPORTS_LISTED") as (db, case):
            return imports.list_summaries(db, case)

    def get_import(self, user_id: UUID, case_id: UUID, run_id: UUID) -> ImportSummary:
        with self._case(user_id, case_id, "IMPORTS_LISTED") as (db, case):
            return found(next(iter(imports.list_summaries(db, case, run_id)), None))

    def list_import_rejects(
        self, user_id: UUID, case_id: UUID, run_id: UUID, *, limit: int = MAX_ROWS, offset: int = 0
    ) -> list[RejectedLine]:
        with self._case(user_id, case_id, "IMPORTS_LISTED") as (db, case):
            found(imports.run_exists(db, case, run_id) or None)
            return imports.list_rejects(db, case, run_id, min(limit, MAX_ROWS), offset)

    def list_imported_calls(
        self, user_id: UUID, case_id: UUID, run_id: UUID, *, limit: int = MAX_ROWS, offset: int = 0
    ) -> list[CallRecord]:
        """One page of records in file order, each with its line number and source text."""
        with self._case(user_id, case_id, "CALLS_LISTED") as (db, case):
            found(imports.run_exists(db, case, run_id) or None)
            return imports.list_calls(db, case, run_id, min(limit, MAX_ROWS), offset)

    # ----- entities -------------------------------------------------------

    def record_occurrence(self, user_id: UUID, case_id: UUID, new: NewOccurrence) -> UUID:
        """Record one sighting. Bulk imports need their own path with one event per file."""
        action = "ENTITY_RECORDED"
        normalized = normalize(new.entity_type, new.observed_value)
        with self._case(user_id, case_id, action) as (db, case):
            found(repo.get_evidence(db, case, new.evidence_id))
            with _unique("this entity is already recorded for that source"), db.transaction():
                occurrence_id = repo.insert_occurrence(db, case, new, normalized)
            self._audit(db, action, case_id, "entity_occurrence", occurrence_id,
                        entity_type=new.entity_type)
            return occurrence_id

    def list_occurrences(
        self, user_id: UUID, case_id: UUID, *, limit: int = MAX_ROWS, offset: int = 0
    ) -> list[Occurrence]:
        """One page, in time order. A case can hold hundreds of thousands."""
        with self._case(user_id, case_id, "ENTITIES_LISTED") as (db, case):
            return repo.list_occurrences(db, case, min(limit, MAX_ROWS), offset)

    def list_case_links(self, user_id: UUID, case_id: UUID) -> list[CaseLink]:
        """Matches in the user's own other cases. Others are neither shown nor counted."""
        action = "CASE_LINKS_VIEWED"
        with self._case(user_id, case_id, action) as (db, case):
            links = repo.list_case_links(db, case, accessible_case_ids(db, user_id), MAX_ROWS)
            self._audit(db, action, case_id, "case", case_id, link_count=len(links))
            return links

    # ----- findings -------------------------------------------------------

    def create_finding(self, user_id: UUID, case_id: UUID, new: NewFinding) -> Finding:
        return self._create_finding(user_id, case_id, new, model_version=None)

    def record_ai_finding(
        self, user_id: UUID, case_id: UUID, new: NewFinding, model_version: str
    ) -> Finding:
        """Store AI output. It starts, and stays, unverified until a person reviews it."""
        if not model_version:
            raise Conflict("an AI finding needs the model version")
        return self._create_finding(user_id, case_id, new, model_version)

    def _create_finding(
        self, user_id: UUID, case_id: UUID, new: NewFinding, model_version: str | None
    ) -> Finding:
        action = "FINDING_CREATED"
        with self._case(user_id, case_id, action) as (db, case):
            for source in new.sources:
                found(repo.get_evidence(db, case, source.evidence_id))
            finding = repo.insert_finding(db, case, new, model_version)
            self._audit(db, action, case_id, "finding", finding.id, origin=finding.origin,
                        finding_type=finding.finding_type, source_count=len(new.sources))
            return finding

    def change_finding_status(
        self, user_id: UUID, case_id: UUID, finding_id: UUID, status: FindingStatus,
        superseded_by: UUID | None = None,
    ) -> None:
        action = "FINDING_STATUS_CHANGED"
        with self._case(user_id, case_id, action) as (db, case):
            before = found(repo.get_finding_for_update(db, case, finding_id)).status
            if status not in FINDING_TRANSITIONS[FindingStatus(before)]:
                raise Conflict(f"a finding cannot change from {before} to {status}")
            if (status == FindingStatus.SUPERSEDED) != (superseded_by is not None):
                raise Conflict("name the replacement finding when, and only when, superseding")
            if superseded_by is not None:
                if superseded_by == finding_id:
                    raise Conflict("a finding cannot supersede itself")
                found(repo.get_finding_for_update(db, case, superseded_by))
            if status == FindingStatus.VERIFIED and not repo.list_finding_sources(
                db, case, finding_id
            ):
                raise Conflict("a finding without sources cannot be verified")
            repo.update_finding_status(db, case, finding_id, status, superseded_by)
            self._audit(db, action, case_id, "finding", finding_id,
                        from_status=before, to_status=status)

    def list_findings(self, user_id: UUID, case_id: UUID) -> list[Finding]:
        with self._case(user_id, case_id, "FINDINGS_LISTED") as (db, case):
            return repo.list_findings(db, case)

    def list_finding_sources(
        self, user_id: UUID, case_id: UUID, finding_id: UUID
    ) -> list[SourceReference]:
        with self._case(user_id, case_id, "FINDINGS_LISTED") as (db, case):
            return repo.list_finding_sources(db, case, finding_id)

    # ----- administration -------------------------------------------------

    def list_audit_events(self, user_id: UUID, limit: int = MAX_ROWS) -> list[AuditEvent]:
        with self._denials_audited(user_id, "AUDIT_VIEWED"):
            with user_transaction(self._pool, user_id) as db:
                require_role(db, user_id, Role.ADMINISTRATOR)
                self._audit(db, "AUDIT_VIEWED")
                return repo.list_audit_events(db, min(limit, MAX_ROWS))

    # ----- helpers --------------------------------------------------------

    def _audit_registration(self, db: psycopg.Connection, evidence: Evidence) -> None:
        category = {"category": evidence.category} if evidence.category else {}
        self._audit(db, "EVIDENCE_REGISTERED", evidence.case_id, "evidence", evidence.id,
                    file_type=evidence.file_type, to_status=evidence.processing_status, **category)

    def evidence_folder(self, user_id: UUID, case_id: UUID, action: str) -> Path:
        with self._case(user_id, case_id, action) as (db, case):
            folder = repo.get_case(db, case).evidence_folder
        if folder is None:
            raise Conflict("choose the evidence folder for this case first")
        return Path(folder)


def _can_be_stored(relative_path: str) -> bool:
    """Windows allows names that are not valid Unicode, and very long paths."""
    try:
        relative_path.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return len(relative_path) <= 1000


def _importable(evidence: Evidence | None) -> Evidence:
    evidence = found(evidence)
    if evidence.processing_status != ProcessingStatus.CONFIRMED:
        raise Conflict(f"a file with status {evidence.processing_status} cannot be imported")
    if evidence.category not in PARSERS or evidence.file_type not in _READABLE:
        raise Conflict("only call records, internet sessions, subscriber forms and bank statements "
                       "can be imported, from text, Excel or PDF with text")
    return evidence


def _record_type(evidence: Evidence) -> EvidenceCategory:
    assert evidence.category is not None  # ``_importable`` refused anything else
    return EvidenceCategory(evidence.category)


@contextmanager
def _unique(message: str) -> Iterator[None]:
    try:
        yield
    except psycopg.errors.UniqueViolation:
        raise Conflict(message) from None
