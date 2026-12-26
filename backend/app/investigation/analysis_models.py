"""Questions that use every kind of record, and the shape of their answers.

A lead is something to verify. Nothing here says that anyone did anything wrong.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Any
from uuid import UUID

from pydantic import Field

from app.investigation.models import EvidenceCategory
from app.investigation.query_models import (
    MAX_OFFSET,
    MAX_PAGE,
    Clock,
    Limitation,
    Moment,
    Number,
    Period,
    _Model,
)

MAX_RECORDS = 20  # lines shown per lead; the count is always complete
Account = Annotated[str, Field(min_length=1, max_length=50)]


class Reference(_Model):
    """One line of one evidence file, of this case or of another case of the officer."""

    record_type: EvidenceCategory
    record_id: UUID
    case_id: UUID
    evidence_id: UUID
    run_id: UUID
    original_filename: str
    source_row: int
    source_place: str | None  # sheet or page
    ocr_confidence: float | None = None  # percent; set if the line was read from a scan (FR-6.5)


class SourceRequest(_Model):
    record_type: EvidenceCategory
    record_ids: list[UUID] = Field(min_length=1, max_length=100)


class TextCorrection(_Model):
    """An officer changed what the machine had read from a scanned page."""

    read_as: str
    text: str
    by_name: str
    at: datetime


class SourceLineView(Reference):
    """A record beside the original line it came from."""

    relative_path: str
    source_sha256: str
    parser_version: str
    is_current: bool
    source_columns: list[str]
    source_values: list[str]
    fields: dict[str, Any]  # what the program understood
    warnings: list[str]
    corrections: list[TextCorrection] = []  # on the page of this line, if it was scanned


class ProfileRequest(Period):
    number: Number


class ContactCount(_Model):
    contact: str
    calls: int


class CallProfile(_Model):
    calls: int
    incoming: int
    outgoing: int
    sms: int
    total_duration_seconds: int
    first_at: Moment | None
    last_at: Moment | None
    active_days: int
    unique_contacts: int
    repeat_contacts: int  # contacts with more than one call
    top_contacts: list[ContactCount]


class SessionProfile(_Model):
    sessions: int
    first_at: Moment | None
    last_at: Moment | None
    upload_bytes: int
    download_bytes: int
    public_ips: list[str]


class Subscriber(_Model):
    subscriber_name: str | None
    father_or_spouse_name: str | None
    date_of_birth: date | None
    address: str | None
    id_type: str | None
    id_number: str | None
    alternate_phone: str | None
    email: str | None
    sim_number: str | None
    imei: str | None
    activated_at: date | None
    operator: str | None
    circle: str | None
    source: Reference


class Payment(_Model):
    account_number: str | None
    holder_name: str | None
    transaction_at: Moment
    has_time: bool  # False: the statement gives only the date
    description: str | None
    reference: str | None
    counterparty_account: str | None
    counterparty_name: str | None
    debit_paise: int | None
    credit_paise: int | None
    balance_paise: int | None
    channel: str | None
    source: Reference


class LinkedCase(_Model):
    case_id: UUID
    crime_number: str
    source: Reference


class CaseMatch(_Model):
    """A value of this case that also stands in another case of the officer (FR-2.4)."""

    entity_type: str  # PHONE, IMEI, BANK_ACCOUNT, NAME or IP_ADDRESS
    value: str
    source: Reference
    other_cases: list[LinkedCase]


class Profile(_Model):
    number: str
    calls: CallProfile
    subscribers: list[Subscriber]
    sessions: SessionProfile
    payments: list[Payment]  # that mention the number
    payment_count: int
    other_cases: list[LinkedCase]
    limitations: list[Limitation]


class EventKind(StrEnum):
    CALL = "CALL"
    SMS = "SMS"
    SESSION = "SESSION"
    PAYMENT = "PAYMENT"


class TimelineRequest(Period):
    number: Number | None = None
    kinds: list[EventKind] = Field(default=list(EventKind), min_length=1, max_length=4)
    limit: int = Field(default=100, ge=1, le=MAX_PAGE)
    offset: int = Field(default=0, ge=0, le=MAX_OFFSET)


class Event(_Model):
    at: Moment
    kind: EventKind
    has_time: bool
    details: dict[str, Any]
    source: Reference


class DayEvents(_Model):
    day: date
    kind: EventKind
    count: int


class Timeline(_Model):
    events: list[Event]
    total: int
    by_day: list[DayEvents]  # everything that fits the filters, not only this page
    limitations: list[Limitation]


class PaymentRequest(Period):
    account: Account | None = None
    side: Annotated[str, Field(pattern="^(DEBIT|CREDIT)$")] | None = None
    min_paise: int | None = Field(default=None, ge=0)
    limit: int = Field(default=100, ge=1, le=MAX_PAGE)
    offset: int = Field(default=0, ge=0, le=MAX_OFFSET)


class Payments(_Model):
    results: list[Payment]
    total: int
    debit_paise: int
    credit_paise: int
    limitations: list[Limitation]


class LeadType(StrEnum):
    NIGHT_ACTIVITY = "NIGHT_ACTIVITY"
    ACTIVITY_SPIKE = "ACTIVITY_SPIKE"
    CALL_FORWARDING = "CALL_FORWARDING"
    RAPID_CREDIT_DEBIT = "RAPID_CREDIT_DEBIT"
    ROUND_AMOUNTS = "ROUND_AMOUNTS"
    CALL_NEAR_PAYMENT = "CALL_NEAR_PAYMENT"
    SHARED_IP = "SHARED_IP"


class Rules(_Model):
    """Every threshold is our proposal and can be changed for each search."""

    night_from: Clock = Field(default="23:00", validate_default=True)  # type: ignore[assignment]
    night_to: Clock = Field(default="05:00", validate_default=True)  # type: ignore[assignment]
    min_night_calls: int = Field(default=3, ge=1, le=10_000)
    spike_factor: float = Field(default=3.0, ge=1.1, le=100)
    min_spike_calls: int = Field(default=10, ge=2, le=100_000)
    forward_seconds: int = Field(default=10, ge=1, le=120)
    min_forwarded: int = Field(default=2, ge=1, le=10_000)
    rapid_minutes: int = Field(default=60, ge=1, le=10_080)
    rapid_percent: int = Field(default=80, ge=1, le=100)
    min_rapid_rupees: int = Field(default=1_000, ge=1, le=10**9)
    round_rupees: int = Field(default=1_000, ge=1, le=10**9)
    min_round_rupees: int = Field(default=10_000, ge=1, le=10**9)
    near_minutes: int = Field(default=15, ge=1, le=1_440)


class LeadRequest(Period):
    types: list[LeadType] = Field(default=list(LeadType), min_length=1, max_length=7)
    rules: Rules = Rules()


class Lead(_Model):
    type: LeadType
    subject: str  # a number, an account or an address
    facts: dict[str, Any]  # counted by the database
    text_en: str
    text_ta: str
    records: list[Reference]
    record_count: int


class Leads(_Model):
    leads: list[Lead]
    rules: Rules
    limitations: list[Limitation]


class Step(_Model):
    """A suggestion with the finding behind it and where that stands (FR-9.2)."""

    code: str
    subject: str
    text_en: str
    text_ta: str
    template: str | None  # a document that would help
    records: list[Reference]
    evidence_ids: list[UUID]


class SummaryFile(_Model):
    evidence_id: UUID
    original_filename: str
    sha256: str
    category: str | None
    processing_status: str
    rows_imported: int
    rows_rejected: int


class CaseSummary(_Model):
    files: list[SummaryFile]
    first_at: Moment | None
    last_at: Moment | None
    counts: dict[str, int]
    leads: list[Lead]
    links: list[CaseMatch]
    next_steps: list[Step]
    limitations: list[Limitation]


class CoveredPeriod(_Model):
    first_at: datetime | None
    last_at: datetime | None
