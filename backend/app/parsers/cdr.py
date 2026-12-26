"""Call detail records (FR-5.1).

The accepted columns and values are listed here and explained in
docs/planning/CDR_IMPORT.md. Nothing is guessed: a value that does not fit is
rejected or left empty with a warning, and its source text is kept.

One record is one physical line, or one row of a sheet. A stray quote can then spoil
only its own line, never swallow the ones after it, and a row number is the line
number in the file.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import NamedTuple

from app.parsers.source_file import ImportFileError
from app.parsers.table_file import (
    Cell,
    InvalidValue,
    RejectedRow,
    TableFile,
    digits,
    limited,
    simplify,
)

__all__ = ["PARSER_VERSION", "CdrFile", "CdrRow", "RejectedRow"]

# Raise this whenever the same file could give different records.
PARSER_VERSION = "CDR_1"

# Column names after simplify(). The first name of each field is the benchmark's.
_ALIASES: dict[str, tuple[str, ...]] = {
    "calling_number": (
        "calling number", "calling no", "calling party", "calling party number", "caller",
        "caller number", "a party", "a party number", "a party no", "a number"),
    "called_number": (
        "called number", "called no", "called party", "called party number", "b party",
        "b party number", "b party no", "b number"),
    "call_datetime": (
        "call datetime", "call date time", "date time", "datetime", "call start time",
        "start datetime", "start date time"),
    "call_date": ("call date", "date", "start date"),
    "call_time": ("call time", "time", "start time"),
    "duration_seconds": (
        "duration sec", "duration seconds", "duration secs", "duration s", "dur s", "dur sec",
        "call duration sec", "call duration seconds", "call duration secs", "duration in seconds",
        "duration", "call duration"),
    "call_type": ("call type", "call direction", "service type", "type of call"),
    "imei": ("imei", "imei number", "imei no"),
    "imsi": ("imsi", "imsi number", "imsi no"),
    "cell_id": ("cell id", "first cell id", "first cgi", "cgi", "cell global id"),
    "tower_location": (
        "tower location", "tower", "tower address", "cell site location", "first cell address"),
}
_UNIT_NOT_STATED = frozenset({"duration", "call duration"})

# Call types after simplify(). Only "voice out" and "voice in" appear in our
# benchmark; the rest are common wordings, not a verified operator list.
_CALL_TYPES = {
    **dict.fromkeys(("voice out", "call out", "out", "outgoing", "outgoing call", "voice outgoing",
                     "moc"), "VOICE_OUT"),
    **dict.fromkeys(("voice in", "call in", "in", "incoming", "incoming call", "voice incoming",
                     "mtc"), "VOICE_IN"),
    **dict.fromkeys(("sms out", "sms outgoing", "smo", "sms mo"), "SMS_OUT"),
    **dict.fromkeys(("sms in", "sms incoming", "smt", "sms mt"), "SMS_IN"),
}

class CdrRow(NamedTuple):
    source_row: int
    calling_number: str
    called_number: str
    started_at: datetime
    duration_seconds: int | None
    call_type: str | None
    imei: str | None
    imsi: str | None
    cell_id: str | None
    tower_location: str | None
    warnings: tuple[str, ...]
    source_values: str  # JSON list of the row's cells, exactly as in the file
    source_place: str | None = None  # sheet name, or page


class CdrFile(TableFile[CdrRow]):
    parser_version = PARSER_VERSION
    aliases = _ALIASES
    optional = ("call_type", "imei", "imsi", "cell_id", "tower_location")

    def _missing(self, names: list[str]) -> list[str]:
        found = self._positions
        missing = [field for field in ("calling_number", "called_number", "duration_seconds")
                   if field not in found]
        if "call_datetime" in found:
            if "call_date" in found or "call_time" in found:
                raise ImportFileError("AMBIGUOUS_COLUMN", ("call_datetime",))
        elif "call_date" not in found and "call_time" not in found:
            missing.append("call_datetime")
        else:
            missing += [field for field in ("call_date", "call_time") if field not in found]
        if not missing and names[found["duration_seconds"]] in _UNIT_NOT_STATED:
            self.file_warnings["DURATION_UNIT_ASSUMED"] = 1
        return missing

    def _parse(self, number: int, place: str | None, cell: Cell, warnings: list[str],
               source_values: str) -> CdrRow:
        calling, called = self._phone(cell, "calling_number"), self._phone(cell, "called_number")
        if "call_datetime" in self._positions:
            started_at = self.dates.moment(cell("call_datetime"), "call_datetime", warnings)
        else:
            written = f"{cell('call_date')} {cell('call_time')}"
            started_at = self.dates.moment(written, "call_date", warnings)

        written_type = cell("call_type")
        call_type = _CALL_TYPES.get(simplify(written_type))
        if call_type is None and "call_type" in self._positions:
            warnings.append("CALL_TYPE_UNKNOWN")
        duration = _duration(cell("duration_seconds"), call_type)
        if duration is not None and duration > 86_400:
            warnings.append("DURATION_OVER_24_HOURS")
        imei = digits(cell("imei"), 14, 16, "IMEI_INVALID", warnings)
        imsi = digits(cell("imsi"), 14, 15, "IMSI_INVALID", warnings)
        return CdrRow(
            number, calling, called, started_at, duration, call_type, imei, imsi,
            limited(cell("cell_id"), 100, "CELL_ID_TOO_LONG", warnings),
            limited(cell("tower_location"), 500, "TOWER_LOCATION_TOO_LONG", warnings),
            tuple(warnings), source_values, place,
        )


def _duration(text: str, call_type: str | None) -> int | None:
    if not text:
        if call_type in ("SMS_IN", "SMS_OUT"):
            return None  # a message has no duration
        raise InvalidValue("MISSING_VALUE", "duration_seconds")
    if re.fullmatch(r"\d{1,9}", text, re.ASCII):
        return int(text)
    clock = re.fullmatch(r"(\d{1,3}):([0-5]\d):([0-5]\d)", text, re.ASCII)
    if clock:
        return int(clock[1]) * 3600 + int(clock[2]) * 60 + int(clock[3])
    raise InvalidValue("INVALID_DURATION", "duration_seconds")
