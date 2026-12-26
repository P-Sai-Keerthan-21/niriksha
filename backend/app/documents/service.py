"""Creates, lists, checks and reviews documents (FR-12.1 to 12.6, FR-4.3, FR-4.4).

Nothing is ever sent, and nothing written is ever overwritten: a document that is made
again becomes a new version with files of its own.
"""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from pydantic import Field as Limit
from pydantic import StringConstraints

from app.db.session import user_transaction
from app.documents import render, report
from app.documents.render import TemplateProblem
from app.documents.templates import AUTOMATIC, TEMPLATES, Block, Kind, Language, Text
from app.investigation import repositories as repo
from app.investigation.access import AccessDenied, CaseContext, require_role
from app.investigation.analysis_service import AnalysisService
from app.investigation.case_operations import CaseOperations, found
from app.investigation.models import Case, Role
from app.investigation.query_models import IST, _Model
from app.investigation.service import Conflict
from app.progress import Progress, Running, Step, Work

MAX_VALUE = 5_000
_LIST = 500


class MissingFields(Exception):
    """Asked for before anything is written (FR-12.3). Holds field names only."""

    def __init__(self, fields: list[str]) -> None:
        super().__init__("missing fields")
        self.fields = fields


class FieldView(_Model):
    key: str
    label_en: str
    label_ta: str
    multiline: bool
    suggestion: str | None = None  # from the case data; the officer can change it


class TemplateView(_Model):
    key: str  # of a built-in template, or the id of a supplied one
    supplied: bool
    kind: Kind
    name_en: str
    name_ta: str
    fields: list[FieldView]


class NewDocument(_Model):
    template: Annotated[str, StringConstraints(min_length=3, max_length=50)]
    language: Language = "en"
    fields: dict[Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,49}$")],
                 Annotated[str, StringConstraints(max_length=MAX_VALUE)]] = Limit(
                     default={}, max_length=100)


class NewTemplate(_Model):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    kind: Kind
    path: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class FileView(_Model):
    file_format: Literal["docx", "pdf", "txt"]
    filename: str
    sha256: str
    size_bytes: int


class DocumentView(_Model):
    id: UUID
    name: str
    kind: Kind
    template: str
    language: Language
    version: int
    status: Literal["DRAFT", "REVIEWED"]
    created_at: datetime
    created_by_name: str
    reviewed_at: datetime | None
    reviewed_by_name: str | None
    files: list[FileView]
    fields: dict[str, str]  # what the officer gave, to start a new version from it


class Preview(_Model):
    text: str
    intact: dict[str, bool]  # per format: the file still has the recorded hash


class DocumentService(CaseOperations):
    def __init__(
        self, pool: ConnectionPool, analysis: AnalysisService, output: Path,
        computer_name: str | None = None, open_folder: Callable[[Path], None] | None = None,
        progress: Progress | None = None,
    ) -> None:
        super().__init__(pool, computer_name)
        self._analysis = analysis
        self._output = output
        self._progress = progress or Progress()
        self._open_folder = open_folder or os.startfile  # shows the folder in the Explorer

    # ----- templates ------------------------------------------------------

    def list_templates(self, user_id: UUID, case_id: UUID) -> list[TemplateView]:
        with self._case(user_id, case_id, "TEMPLATES_LISTED") as (db, _case):
            supplied = db.execute(
                "SELECT id, kind, name, fields FROM app.templates WHERE owner_id = %s "
                "ORDER BY created_at DESC LIMIT %s", (user_id, _LIST)).fetchall()
        known = self._suggestions(user_id, case_id)
        built_in = [
            TemplateView(key=t.key, supplied=False, kind=t.kind, name_en=t.en, name_ta=t.ta,
                         fields=[_field_view(f.key, known) for f in t.fields])
            for t in TEMPLATES.values()]
        return built_in + [
            TemplateView(key=str(key), supplied=True, kind=kind, name_en=name, name_ta=name,
                         fields=[_field_view(field, known) for field in fields])
            for key, kind, name, fields in supplied]

    def add_template(self, user_id: UUID, new: NewTemplate) -> UUID:
        """Copy a template the officer chose. It is kept for later documents (FR-12.2)."""
        path = Path(new.path)
        if path.drive.startswith("\\\\") or not path.is_absolute():
            raise Conflict("choose a file on this computer or a connected drive")
        file_format = path.suffix[1:].lower()
        if file_format not in ("docx", "txt") or (file_format == "txt") != (new.kind is Kind.EMAIL):
            raise TemplateProblem("TEMPLATE_FORMAT")
        try:
            with path.open("rb") as handle:
                content = handle.read(render.MAX_TEMPLATE_BYTES + 1)
        except OSError:
            raise TemplateProblem("TEMPLATE_NOT_READABLE") from None
        names = render.placeholders(_template_texts(file_format, content))
        # Reports get these at their end in any case, and FR-4.3 keeps them out of letters.
        if {"evidence_files", "file_hashes", "disclaimer"} & set(names):
            raise TemplateProblem("PLACEHOLDER_RESERVED")
        with self._denials_audited(user_id, "TEMPLATE_ADDED"):
            with user_transaction(self._pool, user_id) as db:
                require_role(db, user_id, Role.INVESTIGATOR)
                try:
                    with db.transaction():
                        row = db.execute(
                            "INSERT INTO app.templates (owner_id, name, kind, file_format, "
                            "content, sha256, fields) VALUES (%s, %s, %s, %s, %s, %s, %s) "
                            "RETURNING id",
                            (user_id, new.name, new.kind, file_format, content,
                             hashlib.sha256(content).hexdigest(),
                             [n for n in names if n not in AUTOMATIC])).fetchone()
                except psycopg.errors.UniqueViolation:
                    raise Conflict("this template is already stored") from None
                assert row is not None
                self._audit(db, "TEMPLATE_ADDED", None, "template", row[0])
                return row[0]

    # ----- documents ------------------------------------------------------

    def create(self, user_id: UUID, case_id: UUID, new: NewDocument) -> DocumentView:
        with self._progress.of(user_id, case_id, Work.DOCUMENT, Step.COLLECTING) as work:
            return self._create(user_id, case_id, new, work)

    def _create(
        self, user_id: UUID, case_id: UUID, new: NewDocument, work: Running
    ) -> DocumentView:
        action = "DOCUMENT_GENERATED"
        with self._case(user_id, case_id, action) as (db, case):
            details = repo.get_case(db, case)
            officer = db.execute("SELECT display_name FROM app.users WHERE id = %s",
                                 (user_id,)).fetchone()
            assert officer is not None
            kind, name, needed, supplied = self._template(db, user_id, new)
        missing = [key for key in needed if not new.fields.get(key, "").strip()]
        if missing:
            raise MissingFields(missing)
        now = datetime.now(IST)
        created_at = now.strftime("%Y-%m-%d %H:%M:%S IST")
        values = {
            **{key: new.fields[key].strip().replace("\r\n", "\n") for key in needed},
            "crime_number": details.crime_number, "station": details.station,
            "incident_date": details.incident_date.isoformat(), "district": details.district,
            "officer": officer[0], "created_at": created_at, "today": now.date().isoformat()}
        if unfit := [key for key, value in values.items() if not render.is_plain(value)]:
            raise MissingFields(unfit)
        files = self._files(
            user_id, details, kind, name, new, values, supplied, officer[0], created_at)
        work.step(Step.SAVING)
        with self._case(user_id, case_id, action) as (db, case):
            return self._store(db, case, kind, name, new, needed, files)

    def _files(
        self, user_id: UUID, case: Case, kind: Kind, name: str, new: NewDocument,
        values: Mapping[str, str], supplied: tuple[str, bytes] | None, officer: str,
        created_at: str,
    ) -> dict[str, bytes]:
        summary = self._analysis.summary(user_id, case.id) if kind is Kind.REPORT else None
        end: list[Block] = (
            report.closing(case, summary, officer, created_at, new.language) if summary
            else [Text(report.signature(case, officer, created_at, new.language))])
        if supplied and supplied[0] == "docx":
            document = render.open_docx(supplied[1])
            render.fill_docx(document, values)
            blocks = render.blocks_of(document) + end
        else:
            if supplied:
                blocks = [Text(render.fill(supplied[1].decode("utf-8-sig").replace("\r\n", "\n"),
                                           values).strip())]
            elif summary:
                blocks = report.body(case, summary, new.language)
            else:
                blocks = render.fill_blocks(TEMPLATES[new.template].body[new.language], values)
            blocks = blocks + end
            if kind is Kind.EMAIL:
                return {"txt": render.to_text(blocks).encode("utf-8")}
            document = render.new_docx()
            end = blocks
        render.add_blocks(document, end)
        return {"docx": render.docx_bytes(document),
                "pdf": render.to_pdf(blocks, name, case.crime_number)}

    def _store(
        self, db: psycopg.Connection, case: CaseContext, kind: Kind, name: str, new: NewDocument,
        needed: list[str], files: dict[str, bytes],
    ) -> DocumentView:
        # Two documents at once would otherwise get the same version.
        db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 1))",
                   (f"{case.case_id}/{name}",))
        built_in = new.template in TEMPLATES
        row = db.execute(
            "INSERT INTO app.documents (case_id, name, kind, template_key, template_id, language, "
            "version, fields, created_by) SELECT %s, %s, %s, %s, %s, %s, "
            "1 + coalesce(max(version), 0), %s, %s FROM app.documents "
            "WHERE case_id = %s AND name = %s RETURNING id, version",
            (case.case_id, name, kind, new.template if built_in else None,
             None if built_in else UUID(new.template), new.language,
             Jsonb({key: new.fields[key] for key in needed}), case.user_id, case.case_id, name),
        ).fetchone()
        assert row is not None
        document_id, version = row
        folder = self._folder(case.case_id)
        # The id keeps a file apart from one that a crash may have left behind.
        stem = f"{re.sub(r'[^A-Za-z0-9]+', '_', name).strip('_') or 'document'}"
        stem = f"{stem[:60]}_v{version}_{new.language}_{str(document_id)[-6:]}"
        written: list[Path] = []
        try:
            folder.mkdir(parents=True, exist_ok=True)
            for file_format, content in files.items():
                path = folder / f"{stem}.{file_format}"
                with path.open("xb") as handle:  # never overwrites
                    written.append(path)
                    handle.write(content)
                db.execute(
                    "INSERT INTO app.document_files (case_id, document_id, file_format, filename, "
                    "sha256, size_bytes) VALUES (%s, %s, %s, %s, %s, %s)",
                    (case.case_id, document_id, file_format, path.name,
                     hashlib.sha256(content).hexdigest(), len(content)))
            self._audit(db, "DOCUMENT_GENERATED", case.case_id, "document", document_id,
                        origin="PROGRAM", document_kind=kind, version=version)
            [view] = self._views(db, case, document_id)
            return view
        except BaseException as failure:
            for path in written:
                path.unlink(missing_ok=True)
            if isinstance(failure, OSError):
                raise Conflict("the document could not be saved; is the disk full?") from None
            raise

    def list_documents(self, user_id: UUID, case_id: UUID) -> list[DocumentView]:
        with self._case(user_id, case_id, "DOCUMENTS_LISTED") as (db, case):
            return self._views(db, case)

    def preview(self, user_id: UUID, case_id: UUID, document_id: UUID) -> Preview:
        with self._case(user_id, case_id, "DOCUMENT_VIEWED") as (db, case):
            [view] = self._views(db, case, document_id) or [found(None)]
            self._audit(db, "DOCUMENT_VIEWED", case_id, "document", document_id)
        text, intact = "", {}
        for file in view.files:
            try:
                content = (self._folder(case_id) / file.filename).read_bytes()
            except OSError:
                content = b""
            intact[file.file_format] = hashlib.sha256(content).hexdigest() == file.sha256
            if not intact[file.file_format]:
                continue
            if file.file_format == "txt":
                text = content.decode("utf-8")
            elif file.file_format == "docx":
                text = render.to_text(render.blocks_of(render.open_docx(content)))
        return Preview(text=text, intact=intact)

    def review(self, user_id: UUID, case_id: UUID, document_id: UUID) -> DocumentView:
        """An officer has read the draft and takes responsibility for it."""
        with self._case(user_id, case_id, "DOCUMENT_REVIEWED") as (db, case):
            [view] = self._views(db, case, document_id) or [found(None)]
            if view.status == "REVIEWED":
                raise Conflict("this document is already reviewed")
            db.execute("UPDATE app.documents SET reviewed_at = now() WHERE case_id = %s AND id = %s",
                       (case_id, document_id))
            self._audit(db, "DOCUMENT_REVIEWED", case_id, "document", document_id)
            return self._views(db, case, document_id)[0]

    def show_folder(self, user_id: UUID, case_id: UUID) -> None:
        with self._case(user_id, case_id, "DOCUMENTS_LISTED"):
            folder = self._folder(case_id)
        if not folder.is_dir():
            raise Conflict("no document has been created for this case yet")
        self._open_folder(folder)

    # ----- helpers --------------------------------------------------------

    def _suggestions(self, user_id: UUID, case_id: UUID) -> dict[str, str]:
        """What the case itself says about the usual fields (FR-12.3)."""
        summary = self._analysis.summary(user_id, case_id)
        numbers, accounts = (
            dict.fromkeys(step.subject for step in summary.next_steps if step.code in codes)
            for codes in (("REQUEST_SUBSCRIBER_DETAILS", "REQUEST_CALL_RECORDS"),
                          ("TRACE_RECIPIENT_ACCOUNT",)))
        found = {"numbers": "\n".join(numbers), "accounts": "\n".join(accounts)}
        if summary.first_at and summary.last_at:
            first, last = (at.astimezone(IST).date() for at in (summary.first_at, summary.last_at))
            found["period"] = f"{first} to {last}"
        return {key: value for key, value in found.items() if value}

    def _folder(self, case_id: UUID) -> Path:
        return self._output / str(case_id)

    @staticmethod
    def _template(
        db: psycopg.Connection, user_id: UUID, new: NewDocument
    ) -> tuple[Kind, str, list[str], tuple[str, bytes] | None]:
        """Kind, name, the fields the officer must give, and a supplied file."""
        if built_in := TEMPLATES.get(new.template):
            return built_in.kind, built_in.en, [f.key for f in built_in.fields], None
        try:
            wanted = UUID(new.template)
        except ValueError:
            raise AccessDenied from None
        row = found(db.execute(
            "SELECT kind, name, fields, file_format, content FROM app.templates "
            "WHERE owner_id = %s AND id = %s", (user_id, wanted)).fetchone())
        return Kind(row[0]), row[1], row[2], (row[3], bytes(row[4]))

    @staticmethod
    def _views(
        db: psycopg.Connection, case: CaseContext, document_id: UUID | None = None
    ) -> list[DocumentView]:
        with db.cursor(row_factory=dict_row) as cursor:
            rows = cursor.execute(
                """SELECT d.id, d.name, d.kind, coalesce(d.template_key, d.template_id::text)
                    AS template, d.fields, d.language, d.version, d.created_at, d.reviewed_at,
                    CASE WHEN d.reviewed_at IS NULL THEN 'DRAFT' ELSE 'REVIEWED' END AS status,
                    a.display_name AS created_by_name, r.display_name AS reviewed_by_name,
                    (SELECT jsonb_agg(jsonb_build_object('file_format', f.file_format,
                        'filename', f.filename, 'sha256', f.sha256, 'size_bytes', f.size_bytes)
                        ORDER BY f.file_format) FROM app.document_files f
                     WHERE f.document_id = d.id) AS files
                FROM app.documents d JOIN app.users a ON a.id = d.created_by
                LEFT JOIN app.users r ON r.id = d.reviewed_by
                WHERE d.case_id = %(case)s AND (%(id)s::uuid IS NULL OR d.id = %(id)s)
                ORDER BY d.created_at DESC, d.id DESC LIMIT %(limit)s""",
                {"case": case.case_id, "id": document_id, "limit": _LIST}).fetchall()
        return [DocumentView.model_validate(row) for row in rows]


def _template_texts(file_format: str, content: bytes) -> list[str]:
    if file_format == "docx":
        return render.docx_texts(render.open_docx(content))
    if len(content) > render.MAX_TEMPLATE_BYTES:
        raise TemplateProblem("TEMPLATE_TOO_LARGE")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise TemplateProblem("TEMPLATE_NOT_READABLE") from None
    if not text.strip() or not render.is_plain(text.replace("\r\n", "\n")):
        raise TemplateProblem("TEMPLATE_NOT_READABLE")
    return [text]


def _field_view(key: str, suggestions: Mapping[str, str]) -> FieldView:
    known = {f.key: f for t in TEMPLATES.values() for f in t.fields}.get(key)
    label = key.replace("_", " ").capitalize()
    return FieldView(key=key, label_en=known.en if known else label,
                     label_ta=known.ta if known else label,
                     multiline=known.multiline if known else True,
                     suggestion=suggestions.get(key))
