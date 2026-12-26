"""Questions about imported calls, and the shape of every answer.

An answer reports what the records say, where they are, and what is missing.
It never says what a contact means.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta, timezone
from enum import StrEnum
from typing import Annotated, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
)

from app.investigation.entity_values import normalize
from app.investigation.models import EntityType

IST = timezone(timedelta(hours=5, minutes=30))
MAX_PAGE = 500
MAX_OFFSET = 1_000_000


class QueryType(StrEnum):
    NUMBER_SUMMARY = "NUMBER_SUMMARY"
    CONTACTS = "CONTACTS"
    CALLS = "CALLS"
    DAYS = "DAYS"
    SHARED_NUMBERS = "SHARED_NUMBERS"
    IMPORT_QUALITY = "IMPORT_QUALITY"
    RECORD_SOURCES = "RECORD_SOURCES"


class Direction(StrEnum):
    """Seen from the queried number."""

    INCOMING = "INCOMING"
    OUTGOING = "OUTGOING"
    SELF = "SELF"  # the same number on both sides


class Kind(StrEnum):
    VOICE = "VOICE"
    SMS = "SMS"
    UNKNOWN = "UNKNOWN"  # the file gives no call type that we recognise


def _full_moment(value: object) -> object:
    """Refuse dates without a time: whether an end date includes its day is unclear."""
    if isinstance(value, str) and not re.match(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d", value, re.ASCII):
        raise ValueError("a date and a time are needed")
    if not isinstance(value, str | datetime):
        raise ValueError("a date and a time are needed")
    return value


def _in_india(moment: datetime) -> datetime:
    if not 1990 <= moment.year <= 2100:
        raise ValueError("the year is out of range")
    return moment.replace(tzinfo=IST) if moment.tzinfo is None else moment.astimezone(IST)


def _clock(value: object) -> object:
    if not isinstance(value, time) and not (
        isinstance(value, str) and re.fullmatch(r"\d\d:\d\d(:\d\d)?", value, re.ASCII)
    ):
        raise ValueError("a time such as 23:00 is needed")
    return value


Number = Annotated[
    str, Field(max_length=50), AfterValidator(lambda text: normalize(EntityType.PHONE, text))
]
Moment = Annotated[datetime, BeforeValidator(_full_moment), AfterValidator(_in_india)]
Clock = Annotated[time, BeforeValidator(_clock)]


class _Model(BaseModel):
    # An unknown field is refused: a misspelt filter must not silently widen a search.
    model_config = ConfigDict(frozen=True, extra="forbid")


class Period(_Model):
    """``start`` is included, ``end`` is not. Times without an offset are Indian time."""

    start: Moment | None = None
    end: Moment | None = None

    @field_validator("end")
    @classmethod
    def _after_start(cls, end: datetime | None, info: ValidationInfo) -> datetime | None:
        start = info.data.get("start")
        if end and start and end <= start:
            raise ValueError("the end must be after the start")
        return end


class CallFilter(Period):
    """Every condition must hold. ``daily_from`` later than ``daily_to`` spans midnight."""

    number: Number | None = None
    contact: Number | None = None
    direction: Direction | None = None
    kind: Kind | None = None
    daily_from: Clock | None = None
    daily_to: Clock | None = None
    evidence_id: UUID | None = None

    @field_validator("contact", "direction")
    @classmethod
    def _needs_number[T](cls, value: T | None, info: ValidationInfo) -> T | None:
        if value is not None and info.data.get("number") is None:
            raise ValueError("this needs a number")
        return value

    @field_validator("daily_to")
    @classmethod
    def _daily_pair(cls, value: time | None, info: ValidationInfo) -> time | None:
        first = info.data.get("daily_from")
        if (value is None) != (first is None) or (value is not None and value == first):
            raise ValueError("two different times are needed")
        return value

    # Defaults are not validated otherwise, and half a daily window must be refused.
    model_config = ConfigDict(frozen=True, extra="forbid", validate_default=True)

    def but(self, **changes: object) -> Self:
        return self.model_copy(update=changes)


class NumberFilter(CallFilter):
    number: Number


class RecordReference(_Model):
    """One line of one evidence file. Tower and IMEI belong to the line, not to the call."""

    record_id: UUID
    evidence_id: UUID
    run_id: UUID
    original_filename: str
    source_row: int  # line number in the file
    call_type: str | None
    cell_id: str | None
    tower_location: str | None
    imei: str | None
    warnings: list[str]


class Call(_Model):
    """One call, even if several files contain it."""

    calling_number: str
    called_number: str
    started_at: Moment
    duration_seconds: int | None
    kind: Kind
    direction: Direction | None  # only when a number was asked for
    record_count: int
    records: list[RecordReference]  # at most MAX_REFERENCES


class NumberSummary(_Model):
    calls: int  # incoming + outgoing + self, and also voice + sms + unknown_kind
    incoming: int
    outgoing: int
    self_calls: int
    voice: int
    sms: int
    unknown_kind: int
    total_duration_seconds: int
    contacts: int
    active_days: int
    first_call: Call | None
    last_call: Call | None


class Contact(_Model):
    contact: str
    calls: int
    incoming: int
    outgoing: int
    self_calls: int
    total_duration_seconds: int
    first_at: Moment
    last_at: Moment
    supporting_filter: CallFilter | None = None


class Day(_Model):
    day: date  # in Indian time
    calls: int
    incoming: int | None  # only when a number was asked for
    outgoing: int | None
    self_calls: int | None
    total_duration_seconds: int
    first_at: Moment
    last_at: Moment
    supporting_filter: CallFilter | None = None


class NumberInFile(_Model):
    evidence_id: UUID
    run_id: UUID
    original_filename: str
    records: int
    first_source_row: int
    first_at: Moment
    last_at: Moment
    supporting_filter: CallFilter | None = None


class SharedNumber(_Model):
    number: str
    file_count: int
    records: int
    files: list[NumberInFile]  # at most MAX_REFERENCES


class ImportQuality(_Model):
    files_in_use: int
    files_replaced: int
    failed_attempts: int
    files_waiting: int  # confirmed CDR files without an import
    rows_read: int
    rows_imported: int
    rows_rejected: int
    rows_duplicate: int
    reject_reasons: dict[str, int]
    warnings: dict[str, int]


class RecordSource(_Model):
    """A stored record beside the original line it came from."""

    record_id: UUID
    evidence_id: UUID
    run_id: UUID
    original_filename: str
    relative_path: str
    source_sha256: str
    parser_version: str
    is_current: bool  # False when a newer version of the file replaced this import
    source_row: int
    source_columns: list[str]
    source_values: list[str]
    calling_number: str
    called_number: str
    started_at: Moment
    duration_seconds: int | None
    call_type: str | None
    imei: str | None
    imsi: str | None
    cell_id: str | None
    tower_location: str | None
    warnings: list[str]


class EvidenceSource(_Model):
    evidence_id: UUID
    run_id: UUID
    original_filename: str
    relative_path: str
    source_sha256: str
    records: int | None  # lines behind this answer; None if they are counted per result


class Searched(_Model):
    """What the answer could have been based on."""

    files: int
    first_call_at: Moment | None
    last_call_at: Moment | None


class Limitation(_Model):
    code: str
    text: str
    count: int | None = None
    evidence_ids: list[UUID] = []


class QueryResult[T](_Model):
    query: QueryType
    description: str
    case_id: UUID
    filter: CallFilter | None
    basis: str = "OBSERVED_RECORDS"  # counted from records; nothing here is inferred
    result_count: int  # all results, not only this page
    call_count: int | None  # different calls behind the answer
    record_count: int | None  # lines behind the answer; more than calls if files overlap
    limit: int | None
    offset: int
    has_more: bool
    results: list[T]
    evidence_sources: list[EvidenceSource]
    searched: Searched
    limitations: list[Limitation]
