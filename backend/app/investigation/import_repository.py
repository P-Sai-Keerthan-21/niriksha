"""SQL for imports. Every function needs a CaseContext, as in ``repositories``.

Rows are inserted in batches, because PostgreSQL does not allow COPY into a table
with row-level security, and isolation matters more than the last bit of speed.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import class_row
from psycopg.types.json import Jsonb

from app.investigation.access import CaseContext
from app.investigation.models import (
    CallRecord,
    Evidence,
    EvidenceCategory,
    ImportSummary,
    RejectedLine,
)
from app.parsers.table_file import RejectedRow

Connection = psycopg.Connection

# Imports whose records count. Every analysis of calls must use this condition.
CURRENT_RUN = "r.status = 'SUCCEEDED' AND r.superseded_by IS NULL"


def lock_file_versions(db: Connection, case: CaseContext, relative_path: str) -> None:
    """Lock every version of one file, or raise LockNotAvailable at once."""
    db.execute(
        "SELECT id FROM app.evidence WHERE case_id = %s AND relative_path = %s "
        "ORDER BY id FOR UPDATE NOWAIT",
        (case.case_id, relative_path),
    )


def content_is_imported(db: Connection, case: CaseContext, sha256: str) -> bool:
    return db.execute(
        "SELECT 1 FROM app.import_runs r "
        f"WHERE r.case_id = %s AND r.source_sha256 = %s AND {CURRENT_RUN}",
        (case.case_id, sha256),
    ).fetchone() is not None


def current_runs_of_file(db: Connection, case: CaseContext, relative_path: str) -> list[UUID]:
    rows = db.execute(
        "SELECT r.id FROM app.import_runs r "
        "JOIN app.evidence e ON e.case_id = r.case_id AND e.id = r.evidence_id "
        f"WHERE r.case_id = %s AND e.relative_path = %s AND {CURRENT_RUN}",
        (case.case_id, relative_path),
    )
    return [row[0] for row in rows]


def insert_run(
    db: Connection, case: CaseContext, evidence: Evidence, parser_version: str,
    record_type: EvidenceCategory, started_at: datetime,
) -> UUID:
    row = db.execute(
        "INSERT INTO app.import_runs (case_id, evidence_id, source_sha256, parser_version, "
        "record_type, imported_by, started_at) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (case.case_id, evidence.id, evidence.sha256, parser_version, record_type, case.user_id,
         started_at),
    ).fetchone()
    assert row is not None
    return row[0]


@dataclass(frozen=True)
class RecordTable:
    """Where the records of one type are stored. Every name is fixed here, never from a file."""

    name: str
    columns: dict[str, str]  # column and SQL type, without those that every table has
    same: tuple[str, ...]  # equal in two files: the same event, reported twice


_LINE = {"source_row": "int", "warnings": "text", "source_values": "jsonb", "source_place": "text"}
RECORD_TABLES = {
    EvidenceCategory.CDR: RecordTable("app.cdr_records", {
        "calling_number": "text", "called_number": "text", "started_at": "timestamptz",
        "duration_seconds": "int", "call_type": "text", "imei": "text", "imsi": "text",
        "cell_id": "text", "tower_location": "text",
    }, ("calling_number", "called_number", "started_at", "duration_seconds")),
    EvidenceCategory.IPDR: RecordTable("app.ipdr_records", {
        "subscriber": "text", "private_ip": "inet", "public_ip": "inet", "public_port": "int",
        "destination_ip": "inet", "destination_port": "int", "started_at": "timestamptz",
        "ended_at": "timestamptz", "upload_bytes": "bigint", "download_bytes": "bigint",
        "imei": "text", "imsi": "text", "cell_id": "text",
    }, ("subscriber", "private_ip", "public_ip", "public_port", "destination_ip",
        "destination_port", "started_at", "ended_at")),
    EvidenceCategory.CAF: RecordTable("app.caf_records", {
        "phone": "text", "subscriber_name": "text", "father_or_spouse_name": "text",
        "date_of_birth": "date", "address": "text", "id_type": "text", "id_number": "text",
        "alternate_phone": "text", "email": "text", "sim_number": "text", "imei": "text",
        "activated_at": "date", "operator": "text", "circle": "text", "point_of_sale": "text",
    }, ("phone", "subscriber_name", "id_number", "activated_at")),
    EvidenceCategory.BANK_STATEMENT: RecordTable("app.bank_records", {
        "account_number": "text", "holder_name": "text", "transaction_at": "timestamptz",
        "has_time": "boolean", "value_date": "date", "description": "text", "reference": "text",
        "counterparty_account": "text", "counterparty_name": "text", "debit_paise": "bigint",
        "credit_paise": "bigint", "balance_paise": "bigint", "channel": "text",
    }, ("account_number", "transaction_at", "reference", "debit_paise", "credit_paise",
        "balance_paise")),
}


def insert_records(
    db: Connection, case: CaseContext, evidence_id: UUID, run_id: UUID,
    record_type: EvidenceCategory, rows: Sequence[Any],
) -> None:
    if not rows:
        return
    table = RECORD_TABLES[record_type]
    columns = table.columns | _LINE
    values = [
        [",".join(row.warnings) for row in rows] if name == "warnings"
        else [getattr(row, name) for row in rows] for name in columns]
    # As text, because a list of JSON or address values has no type of its own.
    sent = {name: kind if kind not in ("jsonb", "inet") else "text"
            for name, kind in columns.items()}
    read = [f"string_to_array({name}, ',')" if name == "warnings" else f"{name}::{kind}"
            for name, kind in columns.items()]
    db.execute(
        f"INSERT INTO {table.name} (case_id, evidence_id, run_id, {', '.join(columns)}) "  # type: ignore[arg-type]
        f"SELECT %s, %s, %s, {', '.join(read)} "
        f"FROM unnest({', '.join(f'%s::{kind}[]' for kind in sent.values())}) "
        f"AS x({', '.join(columns)})",
        (case.case_id, evidence_id, run_id, *values),
    )


def insert_rejects(
    db: Connection, case: CaseContext, run_id: UUID, rows: Sequence[RejectedRow]
) -> None:
    if not rows:
        return
    columns = ("source_row", "reason", "field", "duplicate_of", "source_values", "source_place")
    db.execute(
        "INSERT INTO app.import_rejects (run_id, case_id, source_row, reason, field, "
        "duplicate_of, source_values, source_place) "
        "SELECT %s, %s, n, reason, field, other, v::jsonb, place "
        "FROM unnest(%s::int[], %s::text[], %s::text[], %s::int[], %s::text[], %s::text[]) "
        "AS x(n, reason, field, other, v, place)",
        (run_id, case.case_id, *([getattr(row, name) for row in rows] for name in columns)),
    )


def count_records_in_other_files(
    db: Connection, case: CaseContext, run_id: UUID, record_type: EvidenceCategory,
    ignored_runs: Sequence[UUID],
) -> int:
    """Different records of this run that another current file of the case also contains."""
    others = [row[0] for row in db.execute(
        f"SELECT r.id FROM app.import_runs r WHERE r.case_id = %s AND {CURRENT_RUN} "
        "AND r.record_type = %s AND r.id <> ALL(%s::uuid[])",
        (case.case_id, record_type, list(ignored_runs)))]
    if not others:
        return 0
    # INTERSECT, not EXISTS: freshly inserted rows have no statistics yet, and the
    # planner then chose a nested loop that ran for minutes on 100,000 rows.
    table = RECORD_TABLES[record_type]
    keys = f"SELECT {', '.join(table.same)} FROM {table.name}"
    row = db.execute(
        f"SELECT count(*) FROM ({keys} WHERE run_id = %s "  # type: ignore[arg-type]
        f"INTERSECT {keys} WHERE case_id = %s AND run_id = ANY(%s)) shared",
        (run_id, case.case_id, others),
    ).fetchone()
    assert row is not None
    return row[0]


def finish_run(
    db: Connection, case: CaseContext, run_id: UUID, *, failure_code: str | None = None,
    failure_fields: Sequence[str] = (), header_row: int | None = None,
    source_columns: Sequence[str] | None = None, imported: int = 0, rejected: int = 0,
    duplicate: int = 0, warnings: dict[str, int] | None = None,
) -> None:
    db.execute(
        "UPDATE app.import_runs SET status = %s, finished_at = clock_timestamp(), "
        "failure_code = %s, failure_fields = %s, header_row = %s, source_columns = %s, "
        "rows_read = %s, rows_imported = %s, rows_rejected = %s, rows_duplicate = %s, "
        "warnings = %s WHERE case_id = %s AND id = %s",
        ("FAILED" if failure_code else "SUCCEEDED", failure_code, list(failure_fields), header_row,
         None if source_columns is None else Jsonb(list(source_columns)),
         imported + rejected + duplicate, imported, rejected, duplicate, Jsonb(warnings or {}),
         case.case_id, run_id),
    )


def supersede_runs(
    db: Connection, case: CaseContext, run_ids: Sequence[UUID], replacement: UUID
) -> None:
    db.execute(
        "UPDATE app.import_runs SET superseded_by = %s WHERE case_id = %s AND id = ANY(%s::uuid[])",
        (replacement, case.case_id, list(run_ids)),
    )


def list_summaries(
    db: Connection, case: CaseContext, run_id: UUID | None = None
) -> list[ImportSummary]:
    with db.cursor(row_factory=class_row(ImportSummary)) as cursor:
        summaries = cursor.execute(
            """
            SELECT r.id, r.case_id, r.evidence_id, e.original_filename, e.relative_path,
                r.record_type, r.source_sha256, r.parser_version, r.imported_by, r.started_at,
                r.finished_at,
                r.status, r.failure_code, r.failure_fields, r.header_row, r.rows_read,
                r.rows_imported, r.rows_rejected, r.rows_duplicate, r.warnings,
                (SELECT coalesce(sum(value::int), 0)::int FROM jsonb_each_text(r.warnings))
                    AS warning_count,
                (SELECT coalesce(jsonb_object_agg(g.reason, g.n), '{}') FROM (
                    SELECT reason, count(*) AS n FROM app.import_rejects
                    WHERE run_id = r.id GROUP BY reason) g) AS reject_reasons,
                (SELECT coalesce(jsonb_agg(jsonb_build_object('source_row', s.source_row,
                        'reason', s.reason, 'field', s.field, 'duplicate_of', s.duplicate_of)
                        ORDER BY s.source_row), '[]')
                 FROM (SELECT DISTINCT reason FROM app.import_rejects WHERE run_id = r.id) g,
                 LATERAL (SELECT * FROM app.import_rejects x
                          WHERE x.run_id = r.id AND x.reason = g.reason
                          ORDER BY x.source_row LIMIT 3) s) AS sample_rejects,
                r.superseded_by
            FROM app.import_runs r
            JOIN app.evidence e ON e.case_id = r.case_id AND e.id = r.evidence_id
            WHERE r.case_id = %(case)s AND (%(run)s::uuid IS NULL OR r.id = %(run)s)
            ORDER BY r.started_at DESC, r.id DESC
            """,
            {"case": case.case_id, "run": run_id},
        ).fetchall()
    return [
        dataclasses.replace(s, sample_rejects=[RejectedLine(**r) for r in s.sample_rejects])  # type: ignore[arg-type]
        for s in summaries
    ]


def run_exists(db: Connection, case: CaseContext, run_id: UUID) -> bool:
    return db.execute(
        "SELECT 1 FROM app.import_runs WHERE case_id = %s AND id = %s", (case.case_id, run_id)
    ).fetchone() is not None


def list_rejects(
    db: Connection, case: CaseContext, run_id: UUID, limit: int, offset: int
) -> list[RejectedLine]:
    with db.cursor(row_factory=class_row(RejectedLine)) as cursor:
        return cursor.execute(
            "SELECT source_row, reason, field, duplicate_of FROM app.import_rejects "
            "WHERE case_id = %s AND run_id = %s ORDER BY source_row LIMIT %s OFFSET %s",
            (case.case_id, run_id, limit, offset),
        ).fetchall()


def list_calls(
    db: Connection, case: CaseContext, run_id: UUID, limit: int, offset: int
) -> list[CallRecord]:
    with db.cursor(row_factory=class_row(CallRecord)) as cursor:
        return cursor.execute(
            f"SELECT {', '.join(CallRecord.__dataclass_fields__)} FROM app.cdr_records "
            "WHERE case_id = %s AND run_id = %s ORDER BY source_row LIMIT %s OFFSET %s",
            (case.case_id, run_id, limit, offset),
        ).fetchall()
