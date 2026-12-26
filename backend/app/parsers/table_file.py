"""What every record parser shares: finding the header, reading rows, reading values.

A parser names its columns and turns one row of cells into one record. Everything
here follows the same rule as the parsers: nothing is guessed. A value that does not
fit is rejected, or left empty with a warning, and its source text is kept.
"""

from __future__ import annotations

import csv
import functools
import hashlib
import itertools
import json
import re
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from datetime import UTC, date, datetime, timedelta, timezone
from typing import ClassVar, NamedTuple

from app.investigation.entity_values import InvalidEntityValue, normalize
from app.investigation.models import EntityType
from app.parsers.source_file import ImportFileError
from app.parsers.table_source import SourceLine

MAX_HEADER_LINE = 50
# In a PDF the empty space between lines is counted as lines.
MAX_HEADER_LINE_PDF = 200
MAX_ROWS = 1_000_000
IST = timezone(timedelta(hours=5, minutes=30))
_DELIMITERS = ",;\t|"
_CELLS, _PAGE = "cells", "page"  # rows of a sheet; columns by their position on a page

type Cell = Callable[[str], str]
type Lines = Iterable[SourceLine] | Iterable[tuple[int, str | None]]


class RejectedRow(NamedTuple):
    source_row: int
    reason: str
    field: str | None
    duplicate_of: int | None
    source_values: str
    source_place: str | None = None


class InvalidValue(Exception):
    def __init__(self, reason: str, field: str) -> None:
        self.reason, self.field = reason, field


class Record(NamedTuple):
    """One line after the header, split into cells, or the reason why it cannot be."""

    number: int
    place: str | None
    cells: list[str]
    reason: str | None = None
    doubtful: tuple[int, ...] = ()
    warnings: tuple[str, ...] = ()


class TableFile[Row]:
    """Finds the header at once; ``rows()`` then reads the rest, once.

    A subclass sets ``aliases`` (column names after ``simplify``), ``optional`` and
    ``parser_version``, and implements ``_missing`` and ``_parse``.
    """

    parser_version: ClassVar[str]
    aliases: ClassVar[Mapping[str, tuple[str, ...]]] = {}
    optional: ClassVar[tuple[str, ...]] = ()
    # Columns that only help to fill a field, so their absence is not worth a warning.
    spare: ClassVar[tuple[str, ...]] = ()
    # Whole cells, in small letters, that mean "no value".
    empty_words: ClassVar[frozenset[str]] = frozenset()
    # In a PDF, the column whose text may continue on the next line.
    wrapped_field: ClassVar[str | None] = None
    field_of: ClassVar[dict[str, str]] = {}

    header_row: int
    columns: list[str]

    def __init_subclass__(cls) -> None:
        cls.field_of = {alias: field for field, names in cls.aliases.items() for alias in names}

    def __init__(self, lines: Lines) -> None:
        self._source = lines
        self._lines = iter(
            line if isinstance(line, SourceLine) else SourceLine(line[0], None, None, line[1])
            for line in lines)
        self.file_warnings: Counter[str] = Counter()
        self.dates = Dates()
        self._positions: dict[str, int] = {}
        self._spans: tuple[tuple[float, float], ...] = ()
        self._sheet: str | None = None
        self._other_sheets: set[str | None] = set()
        # Per file, so numbers do not stay in memory after the import.
        self._normal_number = functools.lru_cache(maxsize=100_000)(normal_number)
        self._find_header()

    # ----- header -----------------------------------------------------------

    def _find_header(self) -> None:
        above: list[SourceLine] = []  # of the same sheet
        given_up = False
        for line in self._lines:
            if above and line.cells is not None and line.place != above[-1].place:
                if not given_up and self._without_header(above, line):
                    return
                self._other_sheets.add(above[-1].place)
                above, given_up = [], False
            if given_up:
                continue
            is_page = line.cells is None and line.place is not None
            if line.number > (MAX_HEADER_LINE_PDF if is_page else MAX_HEADER_LINE):
                if self._without_header(above, line):
                    return
                if line.cells is None:
                    raise ImportFileError("HEADER_NOT_FOUND")
                above, given_up = [line], True
            elif self._is_header(line):
                self.header_row = line.number
                self._sheet = line.place if line.cells is not None else None
                self._read_above(above)
                return
            else:
                above.append(line)
        if above and not given_up and self._without_header(above, None):
            return
        raise ImportFileError("HEADER_NOT_FOUND")

    def _is_header(self, line: SourceLine) -> bool:
        for layout, cells in readings(line):
            names = [simplify(cell) for cell in cells]
            if len({self.field_of[name] for name in names if name in self.field_of}) >= 3:
                self.columns = [cell.strip() for cell in cells]
                self._layout, self._spans = layout, line.spans
                self._map_columns(names)
                return True
        return False

    def _without_header(self, lines: list[SourceLine], following: SourceLine | None) -> bool:
        """A chance to read these lines as something other than a table."""
        return False

    def _map_columns(self, names: list[str]) -> None:
        found: dict[str, list[int]] = {}
        for position, name in enumerate(names):
            if name in self.field_of:
                found.setdefault(self.field_of[name], []).append(position)
            elif self.columns[position]:
                self.file_warnings["COLUMN_NOT_RECOGNISED"] += 1
        twice = tuple(field for field, positions in found.items() if len(positions) > 1)
        if needed := tuple(field for field in twice if field not in (*self.optional, *self.spare)):
            raise ImportFileError("AMBIGUOUS_COLUMN", needed)
        for field in twice:
            self.file_warnings["COLUMN_AMBIGUOUS"] += 1
            del found[field]
        self._positions = {field: positions[0] for field, positions in found.items()}
        if missing := self._missing(names):
            raise ImportFileError("MISSING_COLUMN", tuple(missing))
        if absent := sum(field not in self._positions for field in self.optional):
            self.file_warnings["OPTIONAL_COLUMN_MISSING"] = absent

    def _missing(self, names: list[str]) -> list[str]:
        """Fields without which the file cannot be imported. May rearrange _positions."""
        raise NotImplementedError

    def _read_above(self, above: list[SourceLine]) -> None:
        self.dates.read_time_zone(" ".join(
            line.text or " ".join(line.cells or ()) for line in above))

    # ----- rows -------------------------------------------------------------

    def rows(self) -> Iterator[Row | RejectedRow]:
        """Every line after the header that has content, exactly once and in order.

        May raise ImportFileError at any point up to the end; nothing yielded
        before that may be kept.
        """
        seen: dict[bytes, int] = {}
        records = self._joined() if self._layout == _PAGE else self._records()
        for count, record in enumerate(records, 1):
            if count > MAX_ROWS:
                raise ImportFileError("TOO_MANY_ROWS")
            yield self._row(record, seen)
        self._finish()

    def _finish(self) -> None:
        self.dates.finish(self.file_warnings)
        if self._other_sheets:
            self.file_warnings["OTHER_SHEET_NOT_READ"] = len(self._other_sheets)
        self.file_warnings.update(getattr(self._source, "warnings", {}))

    def _own_lines(self) -> Iterator[SourceLine]:
        """The lines of the chosen sheet, or all lines if there are no sheets."""
        for line in self._lines:
            if self._sheet is None or line.place == self._sheet:
                yield line
            else:
                self._other_sheets.add(line.place)

    def _records(self) -> Iterator[Record]:
        for line in self._own_lines():
            record = self._split(line)
            if record is None:
                self.file_warnings["EMPTY_LINE"] += 1
            else:
                yield record

    def _split(self, line: SourceLine) -> Record | None:
        number, place, cells, text, doubtful, spans = line
        if not cells and text is None:
            return Record(number, place, [], "LINE_TOO_LONG")
        if text is not None:
            if not text.strip(" \t\r" if self._layout == _PAGE else self._layout + '" \t\r'):
                return None
            if "\0" in text:  # PostgreSQL cannot store it
                return Record(number, place, [text.replace("\0", "\ufffd")], "INVALID_CHARACTER")
            if self._layout == _PAGE:
                return self._split_by_position(line, page_texts(text), spans)
            cells = split_line(text, self._layout)
            if cells is None:
                return Record(number, place, [text], "MALFORMED_ROW")
        assert cells is not None
        if text is None:
            if not any(cell.strip() for cell in cells):
                return None
            if any("\0" in cell for cell in cells):
                shown = [cell.replace("\0", "\ufffd") for cell in cells]
                return Record(number, place, shown, "INVALID_CHARACTER")
            # Empty cells at the end of a row are not stored in a sheet.
            cells = cells + [""] * (len(self.columns) - len(cells))
            if [cell.strip() for cell in cells] == self.columns:
                return Record(number, place, cells, "HEADER_REPEATED")
        return Record(number, place, cells, None, doubtful)

    def _split_by_position(
        self, line: SourceLine, texts: list[str], spans: tuple[tuple[float, float], ...]
    ) -> Record:
        """Give each text on a page to the one column whose name it stands under."""
        if texts == self.columns:
            self._spans = spans  # the header of the next page may stand elsewhere
            return Record(line.number, line.place, texts, "HEADER_REPEATED")
        cells = [""] * len(self.columns)
        for text, (left, right) in zip(texts, spans, strict=True):
            under = [index for index, (start, end) in enumerate(self._spans)
                     if left < end and start < right]
            if len(under) != 1:
                return Record(line.number, line.place, texts, "COLUMN_UNCLEAR")
            cells[under[0]] = f"{cells[under[0]]} {text}".strip()
        return Record(line.number, line.place, cells)

    def _joined(self) -> Iterator[Record]:
        """Rows of a PDF. A line that only continues a long text is joined to its row.

        It must follow directly, without a gap. Otherwise it could belong to the row
        above or below: it is reported alone, and the row below gets a warning.
        """
        wrapped = self._positions.get(self.wrapped_field or "")
        waiting: Record | None = None
        last = loose = -1
        for record in self._records():
            filled = [index for index, cell in enumerate(record.cells) if cell]
            if record.reason is None and wrapped is not None and filled == [wrapped]:
                if waiting is not None and waiting.reason is None and (
                        last + 1 == record.number and waiting.place == record.place):
                    cells = list(waiting.cells)
                    cells[wrapped] = f"{cells[wrapped]} {record.cells[wrapped]}".strip()
                    warnings = dict.fromkeys((*waiting.warnings, "WRAPPED_TEXT_JOINED"))
                    waiting = waiting._replace(cells=cells, warnings=tuple(warnings))
                    last = record.number
                    continue
                record = record._replace(reason="TEXT_WITHOUT_ROW")
                loose = record.number
            elif loose + 1 == record.number:
                record = record._replace(warnings=("TEXT_MAY_BE_INCOMPLETE",))
            if waiting is not None:
                yield waiting
            waiting, last = record, record.number
        if waiting is not None:
            yield waiting

    def _row(self, record: Record, seen: dict[bytes, int]) -> Row | RejectedRow:
        number, place, cells, reason, doubtful, noted = record
        source_values = as_json(cells)
        if reason is not None:
            return RejectedRow(number, reason, None, None, source_values, place)
        extra = cells[len(self.columns):]
        if len(cells) < len(self.columns) or any(cell.strip() for cell in extra):
            return RejectedRow(number, "WRONG_COLUMN_COUNT", None, None, source_values, place)
        # Only rows that are the same in every cell, unrecognised ones included.
        key = hashlib.blake2b(source_values.encode(), digest_size=16).digest()
        first = seen.setdefault(key, number)
        if first != number:
            return RejectedRow(number, "DUPLICATE_ROW", None, first, source_values, place)
        warnings = list(noted)
        if doubtful:
            warnings.append("NUMBER_DIGITS_LOST")

        def cell(field: str) -> str:
            position = self._positions.get(field)
            if position is None:
                return ""
            if position in doubtful:
                if field in self.optional or field in self.spare:
                    return ""
                raise InvalidValue("NUMBER_DIGITS_LOST", field)
            text = cells[position].strip()
            return "" if text.lower() in self.empty_words else text

        try:
            return self._parse(number, place, cell, warnings, source_values)
        except InvalidValue as problem:
            return RejectedRow(number, problem.reason, problem.field, None, source_values, place)

    def _parse(self, number: int, place: str | None, cell: Cell, warnings: list[str],
               source_values: str) -> Row:
        raise NotImplementedError

    def _phone(self, cell: Cell, field: str) -> str:
        text = cell(field)
        if not text:
            raise InvalidValue("MISSING_VALUE", field)
        number = self._normal_number(text)
        if number is None:
            raise InvalidValue("INVALID_PHONE_NUMBER", field)
        return number


# ----- lines ----------------------------------------------------------------


def as_json(cells: list[str]) -> str:
    return json.dumps(cells, ensure_ascii=False, separators=(",", ":"))


def page_texts(text: str) -> list[str]:
    """The texts of a PDF line; two spaces separate them."""
    return text.split("  ")


def readings(line: SourceLine) -> Iterator[tuple[str, list[str]]]:
    """Every way to split a line that could be a header."""
    if line.cells is not None:
        yield _CELLS, line.cells
    elif line.text and line.place is not None:
        yield _PAGE, page_texts(line.text)
    elif line.text:
        for delimiter in _DELIMITERS:
            yield delimiter, split_line(line.text, delimiter) or []


def split_line(line: str, delimiter: str) -> list[str] | None:
    try:
        return next(csv.reader([line], delimiter=delimiter, strict=True), [])
    except csv.Error:
        return None


@functools.lru_cache(maxsize=1024)
def simplify(name: str) -> str:
    """"Duration(Sec)", "duration_sec" and "DurationSec" all become "duration sec"."""
    return " ".join(re.findall(r"[a-z0-9]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", name).lower()))


class Labelled(NamedTuple):
    label: str
    value: str
    cut: bool = False  # more text follows that may belong to the value


def labelled_values(line: SourceLine, known: Mapping[str, str]) -> list[Labelled]:
    """Label and value pairs such as "Name : X" in one line of a form.

    In cells, a label and its value alternate. In text, a colon separates them, and
    two spaces or more separate the next pair.
    """
    if line.cells is not None:
        # Digits that Excel lost make a value that no field accepts.
        return _pairs(["\ufffd" if index in line.doubtful else cell
                       for index, cell in enumerate(line.cells)], known, in_cells=True)
    text = line.text or ""
    if line.place is not None or (":" in text and '"' not in text):
        if line.place is None:
            text = text.rstrip(",;| \t\r")  # empty cells of delimited text
        return _pairs(re.split(r"\s{2,}|\t", text), known, in_cells=False)
    for delimiter in _DELIMITERS:
        pairs = _pairs(split_line(text, delimiter) or [], known, in_cells=True)
        if any(simplify(pair.label) in known for pair in pairs):
            return pairs
    return []


def _pairs(parts: list[str], known: Mapping[str, str], in_cells: bool) -> list[Labelled]:
    pairs: list[Labelled] = []
    filled = [(index, part.strip()) for index, part in enumerate(parts) if part.strip()]
    for (index, part), (after, following) in itertools.zip_longest(
            filled, filled[1:], fillvalue=(-1, "")):
        label, colon, value = (text.strip() for text in part.partition(":"))
        waits = bool(pairs) and not pairs[-1].value
        # An empty value must not take the next label as its value.
        is_label = following.startswith(":") or simplify(label if colon else part) in known
        # In a sheet the value stands beside its label, or alone further on.
        beside = not in_cells or parts[index - 1].strip() or after < 0
        if colon and not label:
            if waits:
                pairs[-1] = pairs[-1]._replace(value=value)
        elif waits and not is_label and beside and (in_cells or not colon):
            pairs[-1] = pairs[-1]._replace(value=part)
        elif colon:
            pairs.append(Labelled(label, value))
        else:
            if pairs and not in_cells and not is_label:
                pairs[-1] = pairs[-1]._replace(cut=True)
            pairs.append(Labelled(part, ""))
    return pairs


# ----- values ---------------------------------------------------------------


def normal_number(text: str) -> str | None:
    # A dot means a spreadsheet turned the number into a decimal ("9190.0").
    if "." in text:
        return None
    try:
        return normalize(EntityType.PHONE, text)
    except InvalidEntityValue:
        return None


def digits(text: str, low: int, high: int, warning: str, warnings: list[str]) -> str | None:
    if not text:
        return None
    if low <= len(text) <= high and text.isascii() and text.isdigit():
        return text
    warnings.append(warning)
    return None


def limited(text: str, limit: int, warning: str, warnings: list[str]) -> str | None:
    if len(text) > limit:
        warnings.append(warning)
        return None
    return text or None


_MONTH_NAMES = ("january february march april may june july august september october november "
                "december").split()
_MONTHS = {name[:3]: number for number, name in enumerate(_MONTH_NAMES, 1)}
_DATE_PART = (
    r"(?:(?P<y1>\d{4})-(?P<m1>\d{1,2})-(?P<d1>\d{1,2})"
    r"|(?P<d2>\d{1,2})(?P<sep>[-/.])(?P<m2>\d{1,2})(?P=sep)(?P<y2>\d{4})"
    r"|(?P<d3>\d{1,2})-(?P<m3>[A-Za-z]{3})-(?P<y3>\d{4}))")
_DATE = re.compile(_DATE_PART, re.ASCII)
_TIMESTAMP = re.compile(
    _DATE_PART + r"(?:T|\s+)(?P<hour>\d{1,2}):(?P<minute>\d{2})(?::(?P<second>\d{2}))?"
    r"(?:\s*(?P<half>[AaPp][Mm]))?\s*(?P<offset>Z|[+-]\d{2}:?\d{2})?", re.ASCII)
_IST_STATED = re.compile(r"\bIST\b|\+\s?0?5[:.]?30\b")
_OTHER_ZONE = re.compile(r"\b(?:UTC|GMT)\b(?!\s*\+\s?0?5[:.]?30\b)")


class Dates:
    """Reads the dates of one file, and watches how the file writes them."""

    def __init__(self) -> None:
        self._day_first_seen = self._month_first_seen = False
        self._either_order = 0  # dates such as 03/04/2026
        self._zone_missing = self._zone_stated = False

    def read_time_zone(self, above: str) -> None:
        if _OTHER_ZONE.search(above):
            raise ImportFileError("TIME_ZONE_NOT_SUPPORTED")
        self._zone_stated = _IST_STATED.search(above) is not None

    def moment(self, text: str, field: str, warnings: list[str]) -> datetime:
        """A date with a time, in UTC."""
        if not text.strip():
            raise InvalidValue("MISSING_VALUE", field)
        match = _TIMESTAMP.fullmatch(text)
        if match is None:
            raise InvalidValue("INVALID_TIMESTAMP", field)
        part = match.groupdict()
        try:
            day = self._day(part)
            hour = int(part["hour"])
            if part["half"]:
                if not 1 <= hour <= 12:
                    raise ValueError
                hour = hour % 12 + (12 if part["half"].lower() == "pm" else 0)
            moment = datetime(day.year, day.month, day.day, hour, int(part["minute"]),
                              int(part["second"] or 0), tzinfo=_zone(part["offset"]))
        except ValueError:
            raise InvalidValue("INVALID_TIMESTAMP", field) from None
        if not 1990 <= moment.year <= 2100:
            raise InvalidValue("INVALID_TIMESTAMP", field)
        if part["second"] is None:
            warnings.append("TIME_WITHOUT_SECONDS")
        if part["offset"] is None:
            self._zone_missing = True
        return moment.astimezone(UTC)

    def day(self, text: str) -> date | None:
        """A date without a time, or None if the text is anything else."""
        match = _DATE.fullmatch(text)
        if match is None:
            return None
        try:
            day = self._day(match.groupdict())
        except ValueError:
            return None
        return day if 1900 <= day.year <= 2100 else None

    def optional_day(self, text: str, warning: str, warnings: list[str]) -> date | None:
        """A date whose time, if there is one, does not matter."""
        if not text:
            return None
        text = month_as_name(text)
        if match := _TIMESTAMP.fullmatch(text):
            text = text[:match.start("hour")].rstrip("T \t")
        if (day := self.day(text)) is None:
            warnings.append(warning)
        return day

    def finish(self, file_warnings: Counter[str]) -> None:
        if self._either_order:
            if self._month_first_seen and not self._day_first_seen:
                raise ImportFileError("DATE_ORDER_UNCLEAR")
            if self._month_first_seen:
                file_warnings["DATE_ORDER_MIXED"] = self._either_order
            elif not self._day_first_seen:
                file_warnings["DATE_ORDER_ASSUMED"] = self._either_order
        if self._zone_missing and not self._zone_stated:
            file_warnings["TIME_ZONE_ASSUMED"] = 1

    def _day(self, part: dict[str, str]) -> date:
        if part["y1"]:
            return date(int(part["y1"]), int(part["m1"]), int(part["d1"]))
        if part["y3"]:
            return date(int(part["y3"]), _MONTHS.get(part["m3"].lower(), 0), int(part["d3"]))
        return self._day_first(int(part["d2"]), int(part["m2"]), int(part["y2"]))

    def _day_first(self, first: int, second: int, year: int) -> date:
        """Day before month, as written in India. Watches for proof of the opposite."""
        if second > 12 >= first >= 1:
            date(year, first, second)  # a real date, but only if the month comes first
            self._month_first_seen = True
            raise ValueError
        day = date(year, second, first)
        if first > 12:
            self._day_first_seen = True
        elif first != second:
            self._either_order += 1
        return day


def month_as_name(text: str) -> str:
    """"2 Mar 2026" and "02-March-2026" become "2-Mar-2026"; other text is unchanged."""
    match = re.match(r"(\d{1,2})[ /-]([A-Za-z]{3,9})[ /-](\d{4})(?!\d)", text, re.ASCII)
    if match is None or match[2].lower() not in (*_MONTHS, *_MONTH_NAMES):
        return text
    return f"{match[1]}-{match[2][:3]}-{match[3]}{text[match.end():]}"


def _zone(offset: str | None) -> timezone:
    if offset is None:
        return IST
    if offset == "Z":
        return UTC
    hours, minutes = int(offset[1:3]), int(offset[-2:])
    if minutes > 59:
        raise ValueError
    delta = timedelta(hours=hours, minutes=minutes)
    return timezone(-delta if offset[0] == "-" else delta)
