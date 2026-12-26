"""What administrators may do besides managing users: read, check and export the audit log
(FR-13.2, FR-13.3), and export anonymised data (FR-15.6). None of it shows case data."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.db.session import user_transaction
from app.investigation.access import require_role
from app.investigation.case_operations import CaseOperations
from app.investigation.models import Role
from app.investigation.query_models import IST, _Model
from app.investigation.service import Conflict

_BATCH = 5_000
# As a last check, nothing that looks like a phone, account or card number may be in the export.
_LONG_DIGITS = re.compile(rb'(?<![0-9a-f])[0-9]{10,}(?![0-9a-f])')
_SAMPLE = 5


class AuditEntry(_Model):
    seq: int
    occurred_at: datetime
    actor_name: str | None
    computer_name: str
    action: str
    outcome: str
    case_id: UUID | None
    target_type: str | None
    target_id: UUID | None
    metadata: dict[str, Any]


class AuditPage(_Model):
    events: list[AuditEntry]
    total: int
    actions: list[str]  # for the filter


class AuditCheck(_Model):
    intact: bool
    checked: int
    first_problem: int | None


class AuditExport(_Model):
    path: str
    sha256: str
    events: int
    intact: bool


class AnonymisedExport(_Model):
    path: str
    sha256: str
    records: dict[str, int]
    sample: list[dict[str, Any]]  # to look at before the file is given to anyone


class AdministrationService(CaseOperations):
    def __init__(self, pool: ConnectionPool, exports: Path, computer_name: str | None = None) -> None:
        super().__init__(pool, computer_name)
        self._exports = exports

    def audit_events(
        self, user_id: UUID, limit: int, offset: int, action: str | None, outcome: str | None
    ) -> AuditPage:
        with self._admin(user_id, "AUDIT_VIEWED") as db:
            where = ("(%(action)s::text IS NULL OR a.action = %(action)s) AND "
                     "(%(outcome)s::text IS NULL OR a.outcome = %(outcome)s)")
            values = {"action": action, "outcome": outcome, "limit": limit, "offset": offset}
            total = db.execute(
                f"SELECT count(*) FROM app.audit_events a WHERE {where}", values).fetchone()  # type: ignore[arg-type]
            with db.cursor(row_factory=dict_row) as cursor:
                events = cursor.execute(
                    "SELECT a.seq, a.occurred_at, u.display_name AS actor_name, a.computer_name, "
                    "a.action, a.outcome, a.case_id, a.target_type, a.target_id, a.metadata "
                    f"FROM app.audit_events a LEFT JOIN app.users u ON u.id = a.actor_id "  # type: ignore[arg-type]
                    f"WHERE {where} ORDER BY a.seq DESC LIMIT %(limit)s OFFSET %(offset)s",
                    values).fetchall()
            actions = db.execute("SELECT DISTINCT action FROM app.audit_events ORDER BY 1").fetchall()
            self._audit(db, "AUDIT_VIEWED")
            assert total is not None
            return AuditPage(events=[AuditEntry(**event) for event in events], total=total[0],
                             actions=[row[0] for row in actions])

    def check_audit(self, user_id: UUID) -> AuditCheck:
        with self._admin(user_id, "AUDIT_CHECKED") as db:
            check = _check(db)
            self._audit(db, "AUDIT_CHECKED", matches_original=check.intact)
            return check

    def export_audit(self, user_id: UUID) -> AuditExport:
        """Every entry, with the hashes, so that the export can be checked on its own."""
        with self._admin(user_id, "AUDIT_EXPORTED") as db:
            # Written first, so the export contains the note of its own making.
            self._audit(db, "AUDIT_EXPORTED")
            check = _check(db)
            text = io.StringIO()
            writer = csv.writer(text, lineterminator="\r\n")
            columns = ("seq", "occurred_at", "actor_id", "actor_name", "computer_name", "action",
                       "outcome", "case_id", "target_type", "target_id", "metadata", "prev_hash",
                       "entry_hash")
            writer.writerow(columns)
            with db.cursor(name="export") as cursor:
                cursor.itersize = _BATCH
                cursor.execute(
                    "SELECT a.seq, a.occurred_at, a.actor_id, u.display_name, a.computer_name, "
                    "a.action, a.outcome, a.case_id, a.target_type, a.target_id, a.metadata, "
                    "a.prev_hash, a.entry_hash FROM app.audit_events a "
                    "LEFT JOIN app.users u ON u.id = a.actor_id ORDER BY a.seq")
                for row in cursor:
                    writer.writerow([_cell(value) for value in row])
            content = text.getvalue().encode("utf-8-sig")
            path = self._write("audit-log", "csv", content)
            return AuditExport(path=str(path), sha256=hashlib.sha256(content).hexdigest(),
                               events=check.checked, intact=check.intact)

    def export_anonymised(self, user_id: UUID) -> AnonymisedExport:
        """The database replaces what names a person before this program sees a record."""
        with self._admin(user_id, "ANONYMISED_EXPORT") as db:
            counts: dict[str, int] = {}
            sample: list[dict[str, Any]] = []
            lines: list[bytes] = []
            with db.cursor(name="anonymised") as cursor:
                cursor.itersize = _BATCH
                # The secret is used once and written nowhere.
                cursor.execute("SELECT record_type, record FROM app.anonymised_records(%s)",
                               (secrets.token_hex(32),))
                for kind, record in cursor:
                    counts[kind] = counts.get(kind, 0) + 1
                    entry = {"type": kind, **record}
                    lines.append(json.dumps(entry, ensure_ascii=True, sort_keys=True).encode())
                    if counts[kind] <= 2 and len(sample) < _SAMPLE:
                        sample.append(entry)
            if not lines:
                raise Conflict("there are no records to export")
            lines.sort()  # the order must not say which records belong together
            content = b"\n".join(lines) + b"\n"
            allowed = re.compile(
                rb'"(?:debit|credit)_rupees": \d+|"[A-Z]+-[0-9a-f]{16}"')
            if _LONG_DIGITS.search(allowed.sub(b"", content)):
                raise Conflict("the export was stopped: a long number was left in it")
            self._audit(db, "ANONYMISED_EXPORT", result_count=len(lines))
            path = self._write("anonymised", "jsonl", content)
            return AnonymisedExport(path=str(path), sha256=hashlib.sha256(content).hexdigest(),
                                    records=counts, sample=sample)

    # ----- helpers --------------------------------------------------------

    @contextmanager
    def _admin(self, user_id: UUID, action: str) -> Iterator[psycopg.Connection]:
        with self._denials_audited(user_id, action), user_transaction(self._pool, user_id) as db:
            require_role(db, user_id, Role.ADMINISTRATOR)
            yield db

    def _write(self, name: str, ending: str, content: bytes) -> Path:
        path = (self._exports / f"{name}-{datetime.now(IST):%Y%m%d-%H%M%S}-{uuid4().hex[:6]}"
                                f".{ending}")
        try:
            self._exports.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as handle:
                handle.write(content)
        except OSError:
            raise Conflict("the export could not be saved; is the disk full?") from None
        return path


def _check(db: psycopg.Connection) -> AuditCheck:
    row = db.execute(
        "SELECT app.first_broken_audit_event(), (SELECT count(*) FROM app.audit_events)").fetchone()
    assert row is not None
    return AuditCheck(intact=row[0] is None, checked=row[1], first_problem=row[0])


def _cell(value: object) -> str:
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    text = "" if value is None else value.isoformat() if isinstance(value, datetime) else str(value)
    # A spreadsheet would run a text that starts like a formula.
    return f"'{text}" if text[:1] in "=+-@\t\r" and text else text
