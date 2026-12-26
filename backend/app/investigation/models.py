"""Stored records, allowed values and allowed status changes.

The database enforces the same values and finding transitions; a test compares
the two.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID


class Role(StrEnum):
    INVESTIGATOR = "IO"
    ADMINISTRATOR = "ADMIN"


class CaseStatus(StrEnum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"


class EvidenceCategory(StrEnum):
    CDR = "CDR"
    IPDR = "IPDR"
    CAF = "CAF"
    BANK_STATEMENT = "BANK_STATEMENT"
    OTHER = "OTHER"


class FileType(StrEnum):
    CSV = "CSV"
    EXCEL = "EXCEL"
    PDF_TEXT = "PDF_TEXT"
    PDF_SCANNED = "PDF_SCANNED"
    IMAGE = "IMAGE"
    TEXT = "TEXT"
    UNSUPPORTED = "UNSUPPORTED"


class ProcessingStatus(StrEnum):
    REGISTERED = "REGISTERED"
    CONFIRMED = "CONFIRMED"
    PROCESSING = "PROCESSING"
    PROCESSED = "PROCESSED"
    FAILED = "FAILED"
    NEEDS_OCR = "NEEDS_OCR"
    UNSUPPORTED = "UNSUPPORTED"


class EntityType(StrEnum):
    PERSON = "PERSON"
    PHONE = "PHONE"
    EMAIL = "EMAIL"
    IP_ADDRESS = "IP_ADDRESS"
    BANK_ACCOUNT = "BANK_ACCOUNT"
    DEVICE = "DEVICE"
    DOMAIN = "DOMAIN"


class ExtractionMethod(StrEnum):
    MANUAL = "MANUAL"
    PARSER = "PARSER"
    OCR = "OCR"


class FindingStatus(StrEnum):
    AI_GENERATED = "AI_GENERATED"
    INVESTIGATOR_REVIEWED = "INVESTIGATOR_REVIEWED"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"
    SUPERSEDED = "SUPERSEDED"


# FR-3.3: a file is confirmed by the officer before it can be processed.
EVIDENCE_TRANSITIONS: dict[ProcessingStatus, frozenset[ProcessingStatus]] = {
    ProcessingStatus.REGISTERED: frozenset(
        {ProcessingStatus.CONFIRMED, ProcessingStatus.NEEDS_OCR, ProcessingStatus.UNSUPPORTED}
    ),
    ProcessingStatus.NEEDS_OCR: frozenset({ProcessingStatus.CONFIRMED}),
    ProcessingStatus.CONFIRMED: frozenset({ProcessingStatus.PROCESSING}),
    ProcessingStatus.PROCESSING: frozenset({ProcessingStatus.PROCESSED, ProcessingStatus.FAILED}),
    ProcessingStatus.FAILED: frozenset({ProcessingStatus.CONFIRMED}),
    ProcessingStatus.PROCESSED: frozenset(),
    ProcessingStatus.UNSUPPORTED: frozenset(),
}

# An AI finding can never go straight to VERIFIED: a person reviews it first.
FINDING_TRANSITIONS: dict[FindingStatus, frozenset[FindingStatus]] = {
    FindingStatus.AI_GENERATED: frozenset(
        {FindingStatus.INVESTIGATOR_REVIEWED, FindingStatus.REJECTED, FindingStatus.SUPERSEDED}
    ),
    FindingStatus.INVESTIGATOR_REVIEWED: frozenset(
        {FindingStatus.VERIFIED, FindingStatus.REJECTED, FindingStatus.SUPERSEDED}
    ),
    FindingStatus.VERIFIED: frozenset({FindingStatus.SUPERSEDED}),
    FindingStatus.REJECTED: frozenset(),
    FindingStatus.SUPERSEDED: frozenset(),
}


@dataclass(frozen=True)
class NewCase:
    crime_number: str
    incident_date: date
    station: str
    district: str
    description: str = ""


@dataclass(frozen=True)
class Case:
    id: UUID
    owner_id: UUID
    crime_number: str
    incident_date: date
    station: str
    district: str
    description: str
    status: str
    evidence_folder: str | None
    created_at: datetime
    updated_at: datetime
    last_activity_at: datetime


@dataclass(frozen=True)
class Colleague:
    """An investigator a case can be assigned to."""

    id: UUID
    display_name: str
    username: str


@dataclass(frozen=True)
class Assignment:
    user_id: UUID
    display_name: str
    assigned_at: datetime


@dataclass(frozen=True)
class Evidence:
    id: UUID
    case_id: UUID
    original_filename: str
    relative_path: str
    file_format: str
    size_bytes: int
    sha256: str
    file_type: str
    category: str | None
    source_modified_at: datetime | None
    provenance_note: str | None
    ingested_at: datetime
    ingested_by: UUID
    processing_status: str
    status_reason: str | None


@dataclass(frozen=True)
class UnreadableFile:
    relative_path: str
    reason: str


@dataclass(frozen=True)
class ScanResult:
    """What a folder scan found. Nothing is parsed until files are confirmed."""

    new: int
    unchanged: int
    changed: list[str]  # content differs from what was registered before
    missing: list[str]  # registered before, but no longer in the folder
    unreadable: list[UnreadableFile]


@dataclass(frozen=True)
class RejectedLine:
    """A line that did not become a record. Its content is stored, but not listed here."""

    source_row: int  # line number in the file
    reason: str
    field: str | None
    duplicate_of: int | None


@dataclass(frozen=True)
class ImportSummary:
    """The result of one import attempt (FR-5.6). Every number is counted, none estimated."""

    id: UUID
    case_id: UUID
    evidence_id: UUID
    original_filename: str
    relative_path: str
    record_type: str
    source_sha256: str
    parser_version: str
    imported_by: UUID
    started_at: datetime
    finished_at: datetime
    status: str  # SUCCEEDED or FAILED
    failure_code: str | None
    failure_fields: list[str]
    header_row: int | None
    rows_read: int  # always imported + rejected + duplicate
    rows_imported: int
    rows_rejected: int
    rows_duplicate: int
    warning_count: int
    warnings: dict[str, int]
    reject_reasons: dict[str, int]
    sample_rejects: list[RejectedLine]  # the first three of each reason
    superseded_by: UUID | None


@dataclass(frozen=True)
class CallRecord:
    id: UUID
    evidence_id: UUID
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
    warnings: list[str]
    source_values: list[str]


@dataclass(frozen=True)
class NewOccurrence:
    evidence_id: UUID
    entity_type: EntityType
    observed_value: str
    source_reference: str
    occurred_at: datetime | None = None
    extraction_method: ExtractionMethod = ExtractionMethod.MANUAL
    extractor_version: str | None = None


@dataclass(frozen=True)
class Occurrence:
    id: UUID
    entity_id: UUID
    entity_type: str
    normalized_value: str
    case_id: UUID
    evidence_id: UUID
    source_reference: str
    observed_value: str
    occurred_at: datetime | None
    extraction_method: str
    extractor_version: str | None
    recorded_at: datetime
    recorded_by: UUID


@dataclass(frozen=True)
class CaseLink:
    """The same entity in another case that this user may also open (FR-2.4)."""

    entity_type: str
    normalized_value: str
    other_case_id: UUID
    other_crime_number: str
    other_evidence_id: UUID
    other_source_reference: str


@dataclass(frozen=True)
class SourceReference:
    evidence_id: UUID
    source_reference: str


@dataclass(frozen=True)
class NewFinding:
    finding_type: str
    description: str
    sources: tuple[SourceReference, ...] = ()
    confidence: Decimal | None = None


@dataclass(frozen=True)
class Finding:
    id: UUID
    case_id: UUID
    finding_type: str
    description: str
    origin: str
    model_version: str | None
    confidence: Decimal | None
    status: str
    superseded_by: UUID | None
    created_by: UUID
    created_at: datetime
    reviewed_by: UUID | None
    reviewed_at: datetime | None
    updated_at: datetime


@dataclass(frozen=True)
class AuditEvent:
    seq: int
    occurred_at: datetime
    actor_id: UUID | None
    computer_name: str
    action: str
    outcome: str
    case_id: UUID | None
    target_type: str | None
    target_id: UUID | None
    metadata: dict[str, Any]
