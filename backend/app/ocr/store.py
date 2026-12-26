"""SQL for recognised pages. Every function needs a CaseContext, as in ``repositories``."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.investigation.access import CaseContext
from app.ocr.pages import ENGINE, as_lines, doubtful, page_confidence, with_corrections
from app.ocr.reader import ReadPage
from app.parsers.source_file import ImportFileError
from app.parsers.table_source import SourceLine


def threshold(db: psycopg.Connection) -> int:
    row = db.execute("SELECT value FROM app.settings WHERE key = 'ocr_min_confidence'").fetchone()
    assert row is not None
    return row[0]


def rows(db: psycopg.Connection, case: CaseContext, evidence_id: UUID) -> list[dict[str, Any]]:
    with db.cursor(row_factory=dict_row) as cursor:
        found = cursor.execute(
            "SELECT o.*, u.display_name AS reviewed_by_name, (SELECT jsonb_object_agg(c.piece, c.text) "
            "FROM app.ocr_corrections c WHERE c.evidence_id = o.evidence_id AND c.page = o.page) "
            "AS corrections FROM app.ocr_pages o "
            "LEFT JOIN app.users u ON u.id = o.reviewed_by "
            "WHERE o.case_id = %s AND o.evidence_id = %s ORDER BY o.page",
            (case.case_id, evidence_id)).fetchall()
    for row in found:
        row["pieces"] = with_corrections(row["pieces"], row.pop("corrections") or {})
    return found


def review(
    db: psycopg.Connection, case: CaseContext, evidence_id: UUID, page: int,
    corrections: dict[int, str],
) -> None:
    """The corrections first: none can be added once the page counts as compared."""
    with db.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO app.ocr_corrections (case_id, evidence_id, page, piece, text) "
            "VALUES (%s, %s, %s, %s, %s)",
            [(case.case_id, evidence_id, page, piece, text) for piece, text in corrections.items()])
    db.execute(
        "UPDATE app.ocr_pages SET needs_review = (status = 'FAILED'), reviewed_at = now() "
        "WHERE case_id = %s AND evidence_id = %s AND page = %s", (case.case_id, evidence_id, page))


def store(
    db: psycopg.Connection, case: CaseContext, evidence_id: UUID, limit: int, page: ReadPage
) -> None:
    pieces = page.pieces or []
    needs_review = not pieces or any(doubtful(p, limit) for p in pieces)
    db.execute(
        "INSERT INTO app.ocr_pages (case_id, evidence_id, page, page_count, status, engine, "
        "confidence, threshold, pieces, needs_review, read_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (evidence_id, page) DO UPDATE SET status = excluded.status, "
        "engine = excluded.engine, confidence = excluded.confidence, pieces = excluded.pieces, "
        "threshold = excluded.threshold, needs_review = excluded.needs_review, read_at = now(), "
        "reviewed_by = NULL, reviewed_at = NULL "
        "WHERE app.ocr_pages.status = 'FAILED' AND app.ocr_pages.reviewed_at IS NULL",
        (case.case_id, evidence_id, page.page, page.page_count,
         "FAILED" if page.pieces is None else "READ", ENGINE,
         None if page.pieces is None else page_confidence(pieces), limit,
         Jsonb([p.model_dump() for p in pieces]), needs_review, case.user_id))


def complete(read: list[dict[str, Any]]) -> bool:
    """The officer has compared each doubtful page, and left out each unreadable one."""
    return bool(read) and len(read) == read[0]["page_count"] and all(
        row["reviewed_at"] or not row["needs_review"] for row in read)


def stored_lines(db: psycopg.Connection, case: CaseContext, evidence_id: UUID) -> Iterator[SourceLine]:
    """For the import. Refuses while text is unread or not reviewed (FR-6.4)."""
    read = rows(db, case, evidence_id)
    if not complete(read):
        raise ImportFileError("TEXT_NOT_REVIEWED")
    return as_lines((row["page"], row["pieces"]) for row in read)


def pages_left_out(db: psycopg.Connection, case: CaseContext, evidence_id: UUID) -> int:
    row = db.execute("SELECT count(*) FROM app.ocr_pages WHERE case_id = %s AND evidence_id = %s "
                     "AND status = 'FAILED'", (case.case_id, evidence_id)).fetchone()
    assert row is not None
    return row[0]
