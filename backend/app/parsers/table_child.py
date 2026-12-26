"""Child process that reads one Excel or PDF file and prints its lines as JSON.

    python -m app.parsers.table_child <path>

Evidence is untrusted and these formats need large libraries, so they are opened
here, under a memory and a time limit, and never in the main process. Values only:
no formula is calculated, no macro runs and no link is followed.

Output, one JSON value per line: {"sha256": ...} for the bytes that were read, then
{"place": ...} whenever the sheet or page changes, one list for each line,
{"warning": ...} where something could not be read, and at the end {"end": true} or
{"error": code}. The list is [row, cells, positions of doubtful cells] for a sheet and
[line, text, left and right edge of each part of the text] for a page.
"""

from __future__ import annotations

import hashlib
import io
import itertools
import json
import logging
import os
import re
import sys
from collections.abc import Iterator
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, NamedTuple

from app.child_process import limit_this_process
from app.parsers.source_file import MAX_LINE_CHARACTERS, ImportFileError

MEMORY_BYTES = 1536 * 1024 * 1024
CPU_SECONDS = 600
MAX_BYTES = 256 * 1024 * 1024
MAX_SHEETS = 50
MAX_CELLS = 500
MAX_PAGES = 5_000

# Excel keeps 15 digits of a number. The rest may be wrong, which matters for an
# account number or an IMEI.
_EXACT = 10**15
# What is left of a number format when quoted text and [brackets] are removed.
_NOT_FORMAT = re.compile(r'"[^"]*"|\\.|\[(?!h+\]|m+\]|s+\])[^\]]*\]', re.IGNORECASE)

type Line = tuple[int, str, list[str] | str, list[Any]]  # number, place, content, positions


def excel_lines(content: bytes, warnings: list[str]) -> Iterator[Line]:
    if content.startswith(b"PK"):
        return _xlsx_lines(content)
    return _xls_lines(content)


# ----- xlsx -----------------------------------------------------------------


def _xlsx_lines(content: bytes) -> Iterator[Line]:
    from openpyxl import load_workbook

    book = load_workbook(io.BytesIO(content), read_only=True, data_only=True, keep_links=False)
    _check_sheets(len(book.worksheets))
    for sheet in book.worksheets:
        # The size that a file claims for a sheet can be wrong and would hide rows.
        sheet.reset_dimensions()
        for number, row in enumerate(sheet.iter_rows(), 1):
            values = [(cell.value, cell) for cell in row]
            yield from _line(number, sheet.title, [
                (_moment_text(value, _shows_time(cell.number_format))
                 if isinstance(value, datetime) else value) for value, cell in values])


# ----- xls ------------------------------------------------------------------


def _xls_lines(content: bytes) -> Iterator[Line]:
    import xlrd

    with open(os.devnull, "w") as nowhere:
        try:
            book = xlrd.open_workbook(
                file_contents=content, formatting_info=True, on_demand=True, logfile=nowhere)
        except xlrd.XLRDError as problem:
            if "encrypted" in str(problem).lower():
                raise ImportFileError("PASSWORD_PROTECTED") from None
            raise
        _check_sheets(book.nsheets)
        for index in range(book.nsheets):
            sheet = book.sheet_by_index(index)
            for number in range(sheet.nrows):
                yield from _line(number + 1, sheet.name,
                                 [_xls_value(book, cell) for cell in sheet.row(number)])
            book.unload_sheet(index)


def _xls_value(book: Any, cell: Any) -> object:
    import xlrd

    if cell.ctype == xlrd.XL_CELL_DATE:
        if 0 <= cell.value < 1:  # a time without a date
            seconds = round(cell.value * 86_400)
            return time(seconds // 3600 % 24, seconds // 60 % 60, seconds % 60)
        try:
            moment = xlrd.xldate_as_datetime(cell.value, book.datemode)
        except (ValueError, OverflowError):
            return cell.value
        format_key = book.xf_list[cell.xf_index].format_key
        return _moment_text(moment, _shows_time(book.format_map[format_key].format_str))
    if cell.ctype == xlrd.XL_CELL_BOOLEAN:
        return bool(cell.value)
    if cell.ctype == xlrd.XL_CELL_ERROR:
        return xlrd.error_text_from_code.get(cell.value, "#ERROR")
    return cell.value if cell.ctype in (xlrd.XL_CELL_TEXT, xlrd.XL_CELL_NUMBER) else None


# ----- values ---------------------------------------------------------------


def _check_sheets(count: int) -> None:
    if count > MAX_SHEETS:
        raise ImportFileError("TOO_MANY_SHEETS")


def _line(number: int, place: str, values: list[object]) -> Iterator[Line]:
    """The line, or nothing if it is empty. A line over the limits has no cells."""
    while values and values[-1] in (None, ""):
        values.pop()
    if not values:
        return
    if len(values) > MAX_CELLS:
        yield number, place, [], []
        return
    cells, doubtful = [], []
    for position, value in enumerate(values):
        text, exact = value_text(value)
        cells.append(text)
        if not exact:
            doubtful.append(position)
    if sum(map(len, cells)) > MAX_LINE_CHARACTERS:
        yield number, place, [], []
    elif any(cell.strip() for cell in cells):
        yield number, place, cells, doubtful


def value_text(value: object) -> tuple[str, bool]:
    """The value as text, and False if Excel may have changed its last digits."""
    if value is None:
        return "", True
    if isinstance(value, str):
        return _storable(value), True
    if isinstance(value, bool):
        return str(value).upper(), True
    if isinstance(value, int):
        return str(value), abs(value) < _EXACT
    if isinstance(value, float):
        if abs(value) >= _EXACT:
            return format(value, ".15g"), False
        # 15 digits, as Excel shows it: 0.1 + 0.2 is 0.3
        return (str(int(value)) if value.is_integer() else format(value, ".15g")), True
    if isinstance(value, timedelta):
        minutes, seconds = divmod(round(value.total_seconds()), 60)
        return f"{minutes // 60:02}:{minutes % 60:02}:{seconds:02}", True
    if isinstance(value, time):
        return value.isoformat("seconds"), True
    if isinstance(value, date):
        return value.isoformat(), True
    return _storable(str(value)), True


def _shows_time(number_format: str | None) -> bool:
    return re.search("[hs]", _NOT_FORMAT.sub("", number_format or ""), re.IGNORECASE) is not None


def _moment_text(moment: datetime, shows_time: bool) -> str:
    # A time is a fraction of a day in Excel; the last digits are not real.
    moment += timedelta(microseconds=500)
    thousandths = moment.microsecond // 1000
    moment = moment.replace(microsecond=0)
    if not shows_time and not thousandths and moment.time() == time():
        return moment.date().isoformat()
    return f"{moment:%Y-%m-%d %H:%M:%S}" + (f".{thousandths:03}" if thousandths else "")


def _storable(text: str) -> str:
    """Repair halves of UTF-16 pairs, which cannot be written as UTF-8."""
    if text.isascii():
        return text
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


# ----- pdf ------------------------------------------------------------------


class Piece(NamedTuple):
    start: float
    end: float
    text: str


def pdf_lines(content: bytes, warnings: list[str]) -> Iterator[Line]:
    """The text layer, line by line. Two spaces separate texts that stand apart.

    Each of those texts comes with its left and right edge on the page, because only
    the position tells a debit from a credit when a cell is empty.
    """
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(content))
    if reader.is_encrypted and not reader.decrypt(""):
        raise ImportFileError("PASSWORD_PROTECTED")
    if len(reader.pages) > MAX_PAGES:
        raise ImportFileError("TOO_MANY_PAGES")
    number = 0
    for page_number, page in enumerate(reader.pages, 1):
        shown, all_read = _shown_texts(page)
        if not all_read:
            warnings.append("TEXT_NOT_READ")
        last: Any = None
        for line in _page_lines(shown):
            pieces = _line_pieces(line)
            if not pieces:
                continue
            # Empty space is counted as lines: a gap separates two rows.
            gap = abs(line[0].ty - last.ty) / (line[0].font_height or 1) if last else 1
            number += min(max(int(gap), 1), 10)
            last = line[0]
            text = _storable("  ".join(piece.text for piece in pieces))
            yield (number, f"p. {page_number}", text[:MAX_LINE_CHARACTERS + 1],
                   [(round(piece.start, 1), round(piece.end, 1)) for piece in pieces])
        if last is None:  # probably a scanned page between others
            warnings.append("PAGE_WITHOUT_TEXT")


def page_pieces(page: Any) -> Iterator[list[Piece]]:
    """The lines of one page, for the file probe."""
    return map(_line_pieces, _page_lines(_shown_texts(page)[0]))


def _shown_texts(page: Any) -> tuple[list[Any], bool]:
    """Every text on the page with its position, and whether all text could be read.

    pypdf's own layout mode is not used: it scales each page differently, so a column
    would move from page to page. Its interpreter of the page is internal to pypdf;
    the tests show whether another version still works.
    """
    from pypdf.generic import ContentStream
    from pypdf._page import _create_fonts, _get_font_resources, _get_page_resources
    from pypdf._text_extraction._layout_mode._fixed_width_page import (
        recurse_to_target_op,
        set_font_operation,
    )
    from pypdf._text_extraction._layout_mode._text_state_manager import TextStateManager

    fonts = _create_fonts(_get_font_resources(_get_page_resources(page)))
    contents = page.get("/Contents")
    if contents is None:
        return [], True
    # "bytes" keeps the character codes, which only the font can turn into text.
    operations = iter(ContentStream(contents.get_object(), page.pdf, "bytes").operations)
    state = TextStateManager()
    shown: list[Any] = []
    for operands, operator in operations:
        if operator in (b"BT", b"q"):
            end = b"ET" if operator == b"BT" else b"Q"
            shown += recurse_to_target_op(operations, state, end, fonts, True)[1]
        elif operator == b"Tf":
            set_font_operation(state, fonts, operands)
        elif operator == b"cm":
            state.add_cm(*operands)
        else:
            state.set_state_param(operator, operands)
    readable = [text for text in shown if text.font.interpretable and not text.rotated]
    return [text for text in readable if text.text.strip()], len(readable) == len(shown)


def _page_lines(shown: list[Any]) -> Iterator[list[Any]]:
    """Texts at about the same height, from the top of the page to the bottom."""
    line: list[Any] = []
    for text in sorted(shown, key=lambda text: text.ty * (1 if text.flip_vertical else -1)):
        if line and abs(text.ty - line[0].ty) > 0.5 * line[0].font_height:
            yield line
            line = []
        line.append(text)
    if line:
        yield line


def _line_pieces(line: list[Any]) -> list[Piece]:
    """Join texts that belong together: a page may place every word or letter alone."""
    pieces: list[Piece] = []
    before: Any = None
    for text in sorted(line, key=lambda text: text.tx):
        if before is not None and text.text == before.text and (
                text.tx - before.tx < 0.1 * text.font_height):
            continue  # drawn twice to look bold
        before = text
        width = (text.displaced_tx - text.tx) / len(text.text)
        for match in re.finditer(r"\S+(?:\s\S+)*", text.text):
            words = " ".join(match[0].split())
            start, end = text.tx + match.start() * width, text.tx + match.end() * width
            gap = (start - pieces[-1].end) / (text.font_height or 1) if pieces else 0
            if pieces and -0.5 < gap < 0.8:
                spaced = gap > 0.1 or (match.start() > 0 and width > 0)
                last = pieces.pop()
                start, words = last.start, last.text + (" " if spaced else "") + words
            pieces.append(Piece(start, end, words))
    return pieces


# ----- program --------------------------------------------------------------


def write_lines(path: Path, write: Any) -> None:
    """Send everything to ``write``. The bytes that are hashed are the bytes that are parsed."""

    def send(message: object) -> None:
        write(json.dumps(message).encode() + b"\n")

    with path.open("rb") as handle:
        content = handle.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise ImportFileError("FILE_TOO_LARGE")
    send({"sha256": hashlib.sha256(content).hexdigest()})
    warnings: list[str] = []
    read = pdf_lines if b"%PDF-" in content[:1024] else excel_lines
    for place, lines in itertools.groupby(read(content, warnings), key=lambda line: line[1]):
        send({"place": _storable(place).replace("\0", "\ufffd")[:100] or "-"})
        for number, _, line, positions in lines:
            send([number, line, positions])
    for code in warnings:
        send({"warning": code})
    send({"end": True})


def main(path: str) -> None:
    out = sys.stdout.buffer
    sys.stdout = open(os.devnull, "w")  # nothing a library prints may enter the protocol
    logging.disable(logging.CRITICAL)
    code = None
    try:
        limit_this_process(MEMORY_BYTES, CPU_SECONDS)
        write_lines(Path(path), out.write)
    except ImportFileError as problem:
        code = problem.code
    except MemoryError:
        code = "FILE_TOO_COMPLEX"
    except Exception:  # the message could contain file content
        code = "FILE_DAMAGED"
    if code:
        out.write(json.dumps({"error": code}).encode() + b"\n")
    out.flush()


if __name__ == "__main__":
    main(sys.argv[-1])
