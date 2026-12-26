"""Child process that opens one PDF or Office file and prints what it is.

It prints codes only. File content never leaves this process, not even in an
error message, because the parent captures output in a temporary file.
"""

from __future__ import annotations

import dataclasses
import itertools
import json
import logging
import sys
import zipfile
from pathlib import Path

from app.child_process import limit_this_process
from app.investigation.file_types import FileTypeResult, needs_ocr, ready, unsupported
from app.investigation.models import FileType
from app.parsers.source_file import ImportFileError
from app.parsers.table_child import CPU_SECONDS, MEMORY_BYTES, excel_lines, page_pieces

PAGES = 5
SHEETS = 3
ROWS = 100
# Fewer letters and digits than this in the first pages is a scan with, at most,
# a stamp or a page number.
MIN_CHARACTERS = 40


def inspect_file(path: Path) -> FileTypeResult:
    with path.open("rb") as handle:
        head = handle.read(1024)
    if b"%PDF-" in head:
        return _pdf(path)
    if head.startswith(b"PK"):
        return _zip(path)
    return _ole(path)


def _pdf(path: Path) -> FileTypeResult:
    from pypdf import PdfReader

    reader = PdfReader(path)
    if reader.is_encrypted and not reader.decrypt(""):
        return unsupported("PASSWORD_PROTECTED")
    if not reader.pages:
        return unsupported("DAMAGED")
    pages = itertools.islice(reader.pages, PAGES)
    text = "\n".join(line for page in pages for line in _page_text(page))
    if sum(character.isalnum() for character in text) < MIN_CHARACTERS:
        return needs_ocr(FileType.PDF_SCANNED)
    return ready(FileType.PDF_TEXT, text)


def _page_text(page: object) -> list[str]:
    """Lines with tabs between texts that stand apart, so a header can be recognised."""
    return ["\t".join(piece.text.replace('"', " ") for piece in line) for line in page_pieces(page)]


def _zip(path: Path) -> FileTypeResult:
    with zipfile.ZipFile(path) as archive:
        if "xl/workbook.xml" not in archive.namelist():
            return unsupported("UNKNOWN_FORMAT")
    return ready(FileType.EXCEL, _excel_text(path.read_bytes()))


def _ole(path: Path) -> FileTypeResult:
    """Old binary Office files. Their streams are named in UTF-16 in the directory."""
    data = path.read_bytes()
    if "EncryptedPackage".encode("utf-16-le") in data:
        return unsupported("PASSWORD_PROTECTED")
    if "Workbook".encode("utf-16-le") in data or "Book".encode("utf-16-le") in data:
        try:
            return ready(FileType.EXCEL, _excel_text(data))
        except ImportFileError as problem:
            return unsupported(problem.code)
        except Exception:
            # An Excel file, but not one that we can read. The import will say so.
            return ready(FileType.EXCEL, "")
    return unsupported("UNKNOWN_FORMAT")


def _excel_text(content: bytes) -> str:
    """The first rows of the first sheets, one line for each, with tabs between cells."""
    sheets = itertools.groupby(excel_lines(content, []), key=lambda line: line[1])
    return "\n".join(
        "\t".join(" ".join(cell.replace('"', " ").split()) for cell in cells)
        for _, lines in itertools.islice(sheets, SHEETS)
        for _, _, cells, _ in itertools.islice(lines, ROWS)
    )


def main(path: str) -> None:
    logging.disable(logging.CRITICAL)
    try:
        limit_this_process(MEMORY_BYTES, CPU_SECONDS)
        result = inspect_file(Path(path))
    except Exception:
        result = unsupported("DAMAGED")
    print(json.dumps(dataclasses.asdict(result)))


if __name__ == "__main__":
    main(sys.argv[-1])
