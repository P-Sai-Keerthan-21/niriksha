"""SQL for case data. Every function that touches a case needs a CaseContext."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

import psycopg
from psycopg.rows import class_row

from app.investigation.access import CaseContext
from app.investigation.entity_values import entity_id
from app.investigation.evidence_files import FileIdentity
from app.investigation.file_types import FileTypeResult
from app.investigation.models import (
    Assignment,
    AuditEvent,
    Case,
    CaseLink,
    CaseStatus,
    Colleague,
    Evidence,
    EvidenceCategory,
    Finding,
    FindingStatus,
    NewCase,
    NewFinding,
    NewOccurrence,
    Occurrence,
    ProcessingStatus,
    SourceReference,
)

Connection = psycopg.Connection


def _columns(model: type, prefix: str = "") -> str:
    return ", ".join(prefix + name for name in model.__dataclass_fields__)  # type: ignore[attr-defined]


_CASE = _columns(Case)
_EVIDENCE = _columns(Evidence)
_FINDING = _columns(Finding)


# ---------------------------------------------------------------- cases


def insert_case(db: Connection, owner_id: UUID, new: NewCase) -> Case:
    with db.cursor(row_factory=class_row(Case)) as cursor:
        row = cursor.execute(
            "INSERT INTO app.cases (owner_id, crime_number, incident_date, station, district, "
            f"description) VALUES (%s, %s, %s, %s, %s, %s) RETURNING {_CASE}",
            (owner_id, new.crime_number, new.incident_date, new.station, new.district,
             new.description),
        ).fetchone()
    assert row is not None
    return row


def list_cases(db: Connection, case_ids: Sequence[UUID]) -> list[Case]:
    with db.cursor(row_factory=class_row(Case)) as cursor:
        return cursor.execute(
            f"SELECT {_CASE} FROM app.cases WHERE id = ANY(%s) ORDER BY last_activity_at DESC, id",
            (list(case_ids),),
        ).fetchall()


def get_case(db: Connection, case: CaseContext) -> Case:
    return list_cases(db, [case.case_id])[0]


def set_case_status(db: Connection, case: CaseContext, status: CaseStatus) -> None:
    db.execute("UPDATE app.cases SET status = %s WHERE id = %s", (status, case.case_id))


def set_evidence_folder(db: Connection, case: CaseContext, folder: str) -> bool:
    """Set the folder once. Returns False if the case already has one."""
    return db.execute(
        "UPDATE app.cases SET evidence_folder = %s WHERE id = %s AND evidence_folder IS NULL",
        (folder, case.case_id),
    ).rowcount == 1


def insert_assignment(db: Connection, case: CaseContext, user_id: UUID) -> None:
    db.execute(
        "INSERT INTO app.case_assignments (case_id, user_id, assigned_by) VALUES (%s, %s, %s)",
        (case.case_id, user_id, case.user_id),
    )


def revoke_assignment(db: Connection, case: CaseContext, user_id: UUID) -> bool:
    return db.execute(
        "UPDATE app.case_assignments SET revoked_at = now(), revoked_by = %s "
        "WHERE case_id = %s AND user_id = %s AND revoked_at IS NULL",
        (case.user_id, case.case_id, user_id),
    ).rowcount == 1


def list_assignments(db: Connection, case: CaseContext) -> list[Assignment]:
    with db.cursor(row_factory=class_row(Assignment)) as cursor:
        return cursor.execute(
            "SELECT a.user_id, u.display_name, a.assigned_at FROM app.case_assignments a "
            "JOIN app.users u ON u.id = a.user_id "
            "WHERE a.case_id = %s AND a.revoked_at IS NULL ORDER BY a.assigned_at, a.user_id",
            (case.case_id,),
        ).fetchall()


def list_colleagues(db: Connection, user_id: UUID) -> list[Colleague]:
    with db.cursor(row_factory=class_row(Colleague)) as cursor:
        return cursor.execute(
            "SELECT id, display_name, username FROM app.users "
            "WHERE role = 'IO' AND is_active AND id <> %s ORDER BY display_name, username",
            (user_id,),
        ).fetchall()


# ------------------------------------------------------------- evidence


def insert_evidence(
    db: Connection, case: CaseContext, file: FileIdentity, kind: FileTypeResult,
    provenance_note: str | None = None,
) -> Evidence:
    with db.cursor(row_factory=class_row(Evidence)) as cursor:
        row = cursor.execute(
            "INSERT INTO app.evidence (case_id, original_filename, relative_path, file_format, "
            "size_bytes, sha256, source_modified_at, file_type, category, processing_status, "
            "status_reason, provenance_note, ingested_by) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            f"RETURNING {_EVIDENCE}",
            (case.case_id, file.filename, file.relative_path, file.file_format, file.size_bytes,
             file.sha256, file.modified_at, kind.file_type, kind.category, kind.status,
             kind.reason, provenance_note, case.user_id),
        ).fetchone()
    assert row is not None
    return row


def list_evidence(db: Connection, case: CaseContext) -> list[Evidence]:
    with db.cursor(row_factory=class_row(Evidence)) as cursor:
        return cursor.execute(
            f"SELECT {_EVIDENCE} FROM app.evidence WHERE case_id = %s ORDER BY relative_path, id",
            (case.case_id,),
        ).fetchall()


def get_evidence(
    db: Connection, case: CaseContext, evidence_id: UUID, *, lock: bool = False
) -> Evidence | None:
    with db.cursor(row_factory=class_row(Evidence)) as cursor:
        return cursor.execute(
            f"SELECT {_EVIDENCE} FROM app.evidence WHERE case_id = %s AND id = %s"
            + (" FOR UPDATE" if lock else ""),
            (case.case_id, evidence_id),
        ).fetchone()


def update_evidence(
    db: Connection, case: CaseContext, evidence_id: UUID, *,
    status: ProcessingStatus | None = None, category: EvidenceCategory | None = None,
) -> None:
    db.execute(
        "UPDATE app.evidence SET processing_status = coalesce(%s, processing_status), "
        "category = coalesce(%s, category) WHERE case_id = %s AND id = %s",
        (status, category, case.case_id, evidence_id),
    )


# ------------------------------------------------------------- entities


def insert_occurrence(
    db: Connection, case: CaseContext, new: NewOccurrence, normalized_value: str
) -> UUID:
    identity = entity_id(new.entity_type, normalized_value)
    # Whether the entity already existed is deliberately ignored: "it did" could
    # mean that a case this user cannot see contains it.
    db.execute(
        "INSERT INTO app.entities (id, entity_type, normalized_value) VALUES (%s, %s, %s) "
        "ON CONFLICT DO NOTHING",
        (identity, new.entity_type, normalized_value),
    )
    row = db.execute(
        "INSERT INTO app.entity_occurrences (entity_id, entity_type, case_id, evidence_id, "
        "source_reference, observed_value, occurred_at, extraction_method, extractor_version, "
        "recorded_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (identity, new.entity_type, case.case_id, new.evidence_id, new.source_reference,
         new.observed_value, new.occurred_at, new.extraction_method, new.extractor_version,
         case.user_id),
    ).fetchone()
    assert row is not None
    return row[0]


def list_occurrences(
    db: Connection, case: CaseContext, limit: int, offset: int
) -> list[Occurrence]:
    columns = _columns(Occurrence, "o.").replace("o.normalized_value", "e.normalized_value")
    with db.cursor(row_factory=class_row(Occurrence)) as cursor:
        return cursor.execute(
            f"SELECT {columns} FROM app.entity_occurrences o "
            "JOIN app.entities e ON e.id = o.entity_id "
            "WHERE o.case_id = %s ORDER BY o.occurred_at NULLS LAST, o.id LIMIT %s OFFSET %s",
            (case.case_id, limit, offset),
        ).fetchall()


def list_case_links(
    db: Connection, case: CaseContext, accessible: Sequence[UUID], limit: int
) -> list[CaseLink]:
    """Entities of this case that also occur in the user's other cases."""
    with db.cursor(row_factory=class_row(CaseLink)) as cursor:
        return cursor.execute(
            "SELECT DISTINCT e.entity_type, e.normalized_value, other.case_id AS other_case_id, "
            "c.crime_number AS other_crime_number, other.evidence_id AS other_evidence_id, "
            "other.source_reference AS other_source_reference "
            "FROM app.entity_occurrences mine "
            "JOIN app.entity_occurrences other "
            "  ON other.entity_id = mine.entity_id AND other.case_id <> mine.case_id "
            "JOIN app.entities e ON e.id = mine.entity_id "
            "JOIN app.cases c ON c.id = other.case_id "
            "WHERE mine.case_id = %s AND other.case_id = ANY(%s) "
            "ORDER BY 1, 2, 3, 5, 6 LIMIT %s",
            (case.case_id, list(accessible), limit),
        ).fetchall()


# ------------------------------------------------------------- findings


def insert_finding(
    db: Connection, case: CaseContext, new: NewFinding, model_version: str | None
) -> Finding:
    with db.cursor(row_factory=class_row(Finding)) as cursor:
        row = cursor.execute(
            "INSERT INTO app.findings (case_id, finding_type, description, origin, "
            "model_version, confidence, created_by) VALUES (%s, %s, %s, %s, %s, %s, %s) "
            f"RETURNING {_FINDING}",
            (case.case_id, new.finding_type, new.description,
             "AI" if model_version is not None else "INVESTIGATOR", model_version,
             new.confidence, case.user_id),
        ).fetchone()
        assert row is not None
        cursor.executemany(
            "INSERT INTO app.finding_sources (finding_id, case_id, evidence_id, source_reference) "
            "VALUES (%s, %s, %s, %s)",
            [(row.id, case.case_id, s.evidence_id, s.source_reference) for s in new.sources],
        )
    return row


def list_findings(db: Connection, case: CaseContext) -> list[Finding]:
    with db.cursor(row_factory=class_row(Finding)) as cursor:
        return cursor.execute(
            f"SELECT {_FINDING} FROM app.findings WHERE case_id = %s ORDER BY created_at, id",
            (case.case_id,),
        ).fetchall()


def get_finding_for_update(
    db: Connection, case: CaseContext, finding_id: UUID
) -> Finding | None:
    with db.cursor(row_factory=class_row(Finding)) as cursor:
        return cursor.execute(
            f"SELECT {_FINDING} FROM app.findings WHERE case_id = %s AND id = %s FOR UPDATE",
            (case.case_id, finding_id),
        ).fetchone()


def list_finding_sources(
    db: Connection, case: CaseContext, finding_id: UUID
) -> list[SourceReference]:
    with db.cursor(row_factory=class_row(SourceReference)) as cursor:
        return cursor.execute(
            "SELECT evidence_id, source_reference FROM app.finding_sources "
            "WHERE case_id = %s AND finding_id = %s ORDER BY evidence_id, source_reference",
            (case.case_id, finding_id),
        ).fetchall()


def update_finding_status(
    db: Connection, case: CaseContext, finding_id: UUID, status: FindingStatus,
    superseded_by: UUID | None,
) -> None:
    db.execute(
        "UPDATE app.findings SET status = %s, superseded_by = %s WHERE case_id = %s AND id = %s",
        (status, superseded_by, case.case_id, finding_id),
    )


# ---------------------------------------------------------------- audit


def list_audit_events(db: Connection, limit: int) -> list[AuditEvent]:
    with db.cursor(row_factory=class_row(AuditEvent)) as cursor:
        return cursor.execute(
            f"SELECT {_columns(AuditEvent)} FROM app.audit_events ORDER BY seq DESC LIMIT %s",
            (limit,),
        ).fetchall()
