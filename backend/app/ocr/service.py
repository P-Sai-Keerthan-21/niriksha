"""Text recognition of scanned evidence (FR-6.1 to 6.5).

Runs only when an officer starts it. Every page is stored as soon as it is read, so after
a stop or a crash only the missing pages are read. The original file is never changed;
what was read is a processed extract of its own. Doubtful text has to be looked at by the
officer before the file can be imported.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from contextlib import closing
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

import psycopg
from psycopg_pool import ConnectionPool
from pydantic import Field, StringConstraints

from app.investigation import audit
from app.investigation import repositories as repo
from app.investigation.access import AccessDenied, CaseContext
from app.investigation.case_operations import CaseOperations, found
from app.investigation.evidence_files import EvidenceFileError, locate_file
from app.investigation.file_types import classify
from app.investigation.models import Evidence, FileType, ProcessingStatus
from app.investigation.query_models import _Model
from app.investigation.service import Conflict, InvestigationService
from app.ocr import store
from app.ocr.pages import ENGINE, Piece, as_lines, doubtful
from app.ocr.reader import page_picture, read_pages
from app.parsers.source_file import ImportFileError
from app.progress import Progress, Step, Work

SCANNED = frozenset({FileType.PDF_SCANNED, FileType.IMAGE})


class PageView(_Model):
    page: int
    status: str  # READ or FAILED
    confidence: float | None
    threshold: int
    needs_review: bool
    reviewed_at: datetime | None
    reviewed_by_name: str | None
    doubtful: int  # texts below the threshold that nobody has looked at
    pieces: list[Piece]


class OcrView(_Model):
    label: str = "processed extract (OCR)"
    engine: str = ENGINE
    page_count: int | None  # None: nothing read yet
    pages: list[PageView]
    finished: bool  # every page is read, and every doubtful page reviewed
    editable: bool


class Correction(_Model):
    piece: int = Field(ge=0, le=100_000)  # position in ``pieces``
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class Review(_Model):
    """The officer compared the page with its picture. Texts left out stay as they are."""

    # For a page that could not be read: the import goes on without it, and says so.
    leave_out: bool = False

    corrections: list[Correction] = Field(default=[], max_length=2000)


class PagePicture(_Model):
    png_base64: str


class OcrService(CaseOperations):
    def __init__(
        self, pool: ConnectionPool, cases: InvestigationService, progress: Progress,
        computer_name: str | None = None,
    ) -> None:
        super().__init__(pool, computer_name)
        self._cases = cases
        self._progress = progress
        self._turn = threading.Lock()  # one file at a time: it uses the whole processor
        self._stopped: set[UUID] = set()
        self._pictures = threading.BoundedSemaphore(2)  # each one starts a process

    def run(
        self, user_id: UUID, case_id: UUID, evidence_id: UUID, check_session: Callable[[], object]
    ) -> OcrView:
        """``check_session`` raises once the officer has logged out. A locked screen is no end."""
        action = "OCR_RUN"
        folder = self._cases.evidence_folder(user_id, case_id, action)
        if not self._turn.acquire(blocking=False):
            raise Conflict("text is being recognised in another file right now")
        self._stopped.discard(evidence_id)
        read = failed = 0
        problem: str | None = None
        error: Exception | None = None
        try:
            with self._case(user_id, case_id, action) as (db, case):
                evidence = _readable(repo.get_evidence(db, case, evidence_id))
                threshold = store.threshold(db)
                self._audit(db, "OCR_STARTED", case_id, "evidence", evidence_id, engine=ENGINE,
                            min_confidence=threshold)
                done = {row["page"]: row for row in store.rows(db, case, evidence_id)}
            finished = {page for page, row in done.items() if row["status"] == "READ" or row["reviewed_at"]}
            known = next(iter(done.values()))["page_count"] if done else None
            first = 1
            while first in finished:
                first += 1
            with self._progress.of(user_id, case_id, Work.OCR, Step.CHECKING_FILE, evidence_id) as work:
                if known is None or first <= known:
                    path = locate_file(folder, evidence.relative_path)
                    with closing(read_pages(path, evidence.sha256, first)) as pages:
                        for page in pages:
                            try:
                                check_session()
                            except Exception:
                                problem = "SESSION_ENDED"
                                raise
                            if work.total is None:
                                work.step(Step.READING_PAGES, page.page_count)
                                work.advance(first - 1)
                            if page.page not in finished:
                                with self._case(user_id, case_id, action) as (db, case):
                                    store.store(db, case, evidence_id, threshold, page)
                                read += page.pieces is not None
                                failed += page.pieces is None
                            work.advance()
                            if evidence_id in self._stopped:
                                break
        except (AccessDenied, Conflict):
            raise  # recorded as a refusal, or nothing was started
        except Exception as exc:
            error = exc
            problem = problem or (
                exc.code if isinstance(exc, ImportFileError)
                else "CANNOT_BE_READ" if isinstance(exc, (OSError, EvidenceFileError)) else "INTERNAL_ERROR")
        finally:
            self._turn.release()
        with self._case(user_id, case_id, action) as (db, case):
            confidences = [row["confidence"] for row in store.rows(db, case, evidence_id)
                           if row["confidence"] is not None]
            details = {"failure_code": problem} if problem else {}
            self._audit(
                db, action, case_id, "evidence", evidence_id,
                outcome=audit.Outcome.FAILED if problem else audit.Outcome.SUCCESS, engine=ENGINE, page_count=read,
                failed_count=failed, min_confidence=threshold,
                confidence=int(min(confidences, default=0)), **details)
            self._finish(db, case, evidence_id)
        if error is not None:
            raise ImportFileError("CANNOT_BE_READ") if isinstance(error, OSError) else error
        return self.view(user_id, case_id, evidence_id)

    def stop(self, user_id: UUID, case_id: UUID, evidence_id: UUID) -> None:
        """Ends after the page that is being read. ``run`` continues with the next one."""
        with self._case(user_id, case_id, "OCR_RUN") as (db, case):
            found(repo.get_evidence(db, case, evidence_id))
        self._stopped.add(evidence_id)

    def view(self, user_id: UUID, case_id: UUID, evidence_id: UUID) -> OcrView:
        with self._case(user_id, case_id, "OCR_READ") as (db, case):
            evidence = found(repo.get_evidence(db, case, evidence_id))
            rows = store.rows(db, case, evidence_id)
        pages = [_page(row) for row in rows]
        return OcrView(
            page_count=rows[0]["page_count"] if rows else None, pages=pages,
            finished=store.complete(rows),
            editable=evidence.processing_status == ProcessingStatus.NEEDS_OCR)

    def picture(
        self, user_id: UUID, case_id: UUID, evidence_id: UUID, page: int
    ) -> PagePicture:
        folder = self._cases.evidence_folder(user_id, case_id, "OCR_READ")
        with self._case(user_id, case_id, "OCR_READ") as (db, case):
            evidence = found(repo.get_evidence(db, case, evidence_id))
            self._audit(db, "OCR_READ", case_id, "evidence", evidence_id, selected_count=page)
        if evidence.file_type not in SCANNED:
            raise Conflict("this file is not a scan")
        path = locate_file(folder, evidence.relative_path)
        with self._pictures:
            return PagePicture(png_base64=page_picture(path, evidence.sha256, page))

    def review(
        self, user_id: UUID, case_id: UUID, evidence_id: UUID, page: int, review: Review
    ) -> OcrView:
        action = "OCR_REVIEWED"
        with self._case(user_id, case_id, action) as (db, case):
            _readable(repo.get_evidence(db, case, evidence_id, lock=True))
            row = found(next((r for r in store.rows(db, case, evidence_id) if r["page"] == page), None))
            if row["reviewed_at"]:
                raise Conflict("this page was already compared")
            if review.leave_out != (row["status"] == "FAILED"):
                raise Conflict("only a page that could not be read can be left out")
            texts = [one["text"] for one in row["pieces"]]
            if any(change.piece >= len(texts) for change in review.corrections):
                raise Conflict("this text is not on the page")
            changed = {c.piece: c.text for c in review.corrections if c.text != texts[c.piece]}
            store.review(db, case, evidence_id, page, changed)
            self._audit(db, "OCR_PAGE_LEFT_OUT" if review.leave_out else action, case_id, "evidence",
                        evidence_id, changed_count=len(changed), selected_count=page)
            self._finish(db, case, evidence_id)
        return self.view(user_id, case_id, evidence_id)

    @staticmethod
    def _finish(db: psycopg.Connection, case: CaseContext, evidence_id: UUID) -> None:
        """Hand the file on to the usual check and import, with its likely record type."""
        evidence = repo.get_evidence(db, case, evidence_id, lock=True)
        if evidence is None or evidence.processing_status != ProcessingStatus.NEEDS_OCR:
            return  # somebody was faster, and may have confirmed the file already
        rows = store.rows(db, case, evidence_id)
        if store.complete(rows):
            lines = as_lines((row["page"], row["pieces"]) for row in rows)
            text = "\n".join((line.text or "").replace("  ", "\t") for line in lines)
            repo.update_evidence(db, case, evidence_id, status=ProcessingStatus.REGISTERED,
                                 category=classify(text))


def _readable(evidence: Evidence | None) -> Evidence:
    evidence = found(evidence)
    if (evidence.file_type not in SCANNED
            or evidence.processing_status != ProcessingStatus.NEEDS_OCR):
        raise Conflict("this file does not wait for text recognition")
    return evidence


def _page(row: dict[str, Any]) -> PageView:
    pieces = [Piece(**one) for one in row["pieces"]]
    open_ones = 0 if row["reviewed_at"] else sum(doubtful(p, row["threshold"]) for p in pieces)
    return PageView(pieces=pieces, doubtful=open_ones, **{
        k: row[k] for k in ("page", "status", "confidence", "threshold", "needs_review",
                            "reviewed_at", "reviewed_by_name")})
