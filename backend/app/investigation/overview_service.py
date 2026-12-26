"""What the first screen and the case history show, and corrections of a case's description."""

from __future__ import annotations

import functools
import shutil
from datetime import date, datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID

import psycopg
from psycopg import sql
from psycopg.rows import class_row
from pydantic import StringConstraints, model_validator

from app.disk_encryption import Encryption, of_drive
from app.db.paths import app_folder
from app.db.session import user_transaction
from app.investigation.access import accessible_case_ids
from app.investigation.case_operations import CaseOperations
from app.ocr.pages import ENGINE
from app.investigation.query_models import _Model

APP_VERSION = "0.9.0"
_RECENT = 15


def _line(limit: int) -> StringConstraints:
    return StringConstraints(strip_whitespace=True, min_length=1, max_length=limit)


class CaseChange(_Model):
    """The crime number identifies the case and stays. Only the owner may correct the rest."""

    incident_date: date | None = None
    station: Annotated[str, _line(200)] | None = None
    district: Annotated[str, _line(200)] | None = None
    description: Annotated[str, StringConstraints(max_length=10_000)] | None = None

    @model_validator(mode="after")
    def _changes_something(self) -> CaseChange:
        if not self.model_dump(exclude_none=True):
            raise ValueError("nothing to change")
        return self


class HistoryEntry(_Model):
    seq: int
    occurred_at: datetime
    actor_name: str | None
    action: str
    outcome: str
    target_type: str | None


class RecentEntry(HistoryEntry):
    case_id: UUID
    crime_number: str


class CaseToDo(_Model):
    """Files of one case that wait for the officer."""

    case_id: UUID
    crime_number: str
    waiting: int  # to be checked or imported
    unread: int  # scans whose text was not read
    failed: int


class Overview(_Model):
    cases: int
    open_cases: int
    evidence_files: int
    waiting_files: int  # found, confirmed or scanned, but not imported
    failed_files: int
    to_do: list[CaseToDo]
    recent: list[RecentEntry]


class DatabaseStatus(_Model):
    state: str
    version: str
    schema_version: int


class StorageStatus(_Model):
    data_free_bytes: int
    database_bytes: int


class OcrStatus(_Model):
    engine: str
    min_confidence: int


class SystemStatus(_Model):
    app_version: str
    database: DatabaseStatus
    storage: StorageStatus
    disk_encryption: Encryption
    ocr: OcrStatus


class OverviewService(CaseOperations):
    def overview(self, user_id: UUID) -> Overview:
        """Counts only what this officer may see."""
        with user_transaction(self._pool, user_id) as db:
            mine = accessible_case_ids(db, user_id)
            row = db.execute(
                "SELECT count(*), count(*) FILTER (WHERE status <> 'CLOSED') "
                "FROM app.cases WHERE id = ANY(%s)", (mine,)).fetchone()
            files = db.execute(
                "SELECT count(*), count(*) FILTER (WHERE processing_status IN "
                "('REGISTERED', 'CONFIRMED', 'NEEDS_OCR')), "
                "count(*) FILTER (WHERE processing_status = 'FAILED') "
                "FROM app.evidence WHERE case_id = ANY(%s)", (mine,)).fetchone()
            assert row is not None and files is not None
            with db.cursor(row_factory=class_row(CaseToDo)) as rows:
                to_do = rows.execute(
                    "SELECT c.id AS case_id, c.crime_number, "
                    "count(*) FILTER (WHERE e.processing_status IN ('REGISTERED', 'CONFIRMED')) AS waiting, "
                    "count(*) FILTER (WHERE e.processing_status = 'NEEDS_OCR') AS unread, "
                    "count(*) FILTER (WHERE e.processing_status = 'FAILED') AS failed "
                    "FROM app.cases c JOIN app.evidence e ON e.case_id = c.id "
                    "WHERE c.id = ANY(%s) AND c.status <> 'CLOSED' AND e.processing_status IN "
                    "('REGISTERED', 'CONFIRMED', 'NEEDS_OCR', 'FAILED') "
                    "GROUP BY c.id ORDER BY failed DESC, max(e.ingested_at) DESC LIMIT 8", (mine,)).fetchall()
            with db.cursor(row_factory=class_row(RecentEntry)) as cursor:
                recent = cursor.execute(
                    "SELECT h.*, c.id AS case_id, c.crime_number FROM app.cases c "
                    "CROSS JOIN LATERAL app.case_history(c.id, %s, 0) h WHERE c.id = ANY(%s) "
                    "ORDER BY h.seq DESC LIMIT %s", (_RECENT, mine, _RECENT)).fetchall()
        return Overview(cases=row[0], open_cases=row[1], evidence_files=files[0],
                        waiting_files=files[1], failed_files=files[2], to_do=to_do, recent=recent)

    def history(
        self, user_id: UUID, case_id: UUID, limit: int, offset: int
    ) -> list[HistoryEntry]:
        with self._case(user_id, case_id, "CASE_HISTORY_READ") as (db, _case):
            with db.cursor(row_factory=class_row(HistoryEntry)) as cursor:
                return cursor.execute(
                    "SELECT * FROM app.case_history(%s, %s, %s)",
                    (case_id, limit, offset)).fetchall()

    def change_case(self, user_id: UUID, case_id: UUID, change: CaseChange) -> None:
        with self._case(user_id, case_id, "CASE_CORRECTED", owner_only=True) as (db, _case):
            values = change.model_dump(exclude_none=True)
            db.execute(sql.SQL("UPDATE app.cases SET {} WHERE id = %s").format(
                sql.SQL(", ").join(
                    sql.SQL("{} = %s").format(sql.Identifier(name))
                    for name in values)), (*values.values(), case_id))
            self._audit(db, "CASE_CORRECTED", case_id, "case", case_id,
                        changed_count=len(values))

    def system_status(self, user_id: UUID) -> SystemStatus:
        with user_transaction(self._pool, user_id) as db:
            row = db.execute(
                "SELECT current_setting('server_version'), app.schema_version(), "
                "pg_database_size(current_database()), (SELECT value FROM app.settings "
                "WHERE key = 'ocr_min_confidence')").fetchone()
        assert row is not None
        folder = app_folder()
        while not folder.exists():
            folder = folder.parent
        return SystemStatus(
            app_version=APP_VERSION,
            database=DatabaseStatus(state="READY", version=row[0].split()[0],
                                    schema_version=row[1]),
            storage=StorageStatus(data_free_bytes=shutil.disk_usage(folder).free,
                                  database_bytes=row[2]),
            disk_encryption=_encryption(folder.drive),
            ocr=OcrStatus(engine=ENGINE, min_confidence=row[3]))


@functools.cache
def _encryption(drive: str) -> Encryption:
    """Windows needs a second to answer, so it is asked once."""
    return of_drive(Path(f"{drive}\\"))
