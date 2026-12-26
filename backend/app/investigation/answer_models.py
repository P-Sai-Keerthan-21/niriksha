"""Claims, citations and the shape of a checked answer (FR-7.3, FR-7.4, ENH-001).

A draft is untrusted, whoever wrote it. Besides its wording, a factual claim must
say in fields what it asserts, because code can check fields but not sentences.
Rules: docs/planning/CITATION_VERIFICATION.md.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import (
    Field,
    StrictInt,
    StrictStr,
    TypeAdapter,
    ValidationInfo,
    field_validator,
    model_validator,
)

from app.investigation.query_models import (
    Call,
    CallFilter,
    EvidenceSource,
    Limitation,
    Moment,
    Number,
    QueryResult,
    QueryType,
    RecordReference,
    Searched,
    _Model,
)

MAX_CLAIMS = 20
MAX_CITATIONS = 50


class Origin(StrEnum):
    """Who drafted the answer. Set by the calling code, never read from a request."""

    AI = "AI"
    INVESTIGATOR = "INVESTIGATOR"


class ClaimKind(StrEnum):
    OBSERVED_FACT = "OBSERVED_FACT"  # stands in the cited lines
    CALCULATED_SUMMARY = "CALCULATED_SUMMARY"  # counted over many lines
    HYPOTHESIS = "HYPOTHESIS"  # a possible explanation; never verified
    INVESTIGATOR_CONCLUSION = "INVESTIGATOR_CONCLUSION"  # a person's judgement; never verified


class ClaimStatus(StrEnum):
    VERIFIED = "VERIFIED"
    NOT_VERIFIABLE = "NOT_VERIFIABLE"  # an opinion with genuine citations
    PARTIALLY_SUPPORTED = "PARTIALLY_SUPPORTED"
    UNSUPPORTED = "UNSUPPORTED"
    INVALID_CITATION = "INVALID_CITATION"


class CallFacts(_Model):
    """Fields of one call record. Only the fields given are asserted."""

    calling_number: Number | None = None
    called_number: Number | None = None
    started_at: Moment | None = None
    duration_seconds: Annotated[int, Field(strict=True, ge=0)] | None = None
    call_type: Literal["VOICE_OUT", "VOICE_IN", "SMS_OUT", "SMS_IN"] | None = None
    imei: Annotated[str, Field(min_length=1, max_length=20)] | None = None
    imsi: Annotated[str, Field(min_length=1, max_length=20)] | None = None
    cell_id: Annotated[str, Field(min_length=1, max_length=100)] | None = None
    tower_location: Annotated[str, Field(min_length=1, max_length=500)] | None = None

    @model_validator(mode="after")
    def _says_something(self) -> CallFacts:
        # A null would otherwise look checked although nothing was compared.
        if not self.model_fields_set or None in self.stated().values():
            raise ValueError("at least one field is needed, and none may be null")
        return self

    def stated(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in type(self).model_fields
                if name in self.model_fields_set}


class Citation(_Model):
    """Points to one line of evidence. Every part is compared with the database.

    ``operation`` is the query that returned the record. It is information for the
    reader: nothing depends on it.
    """

    case_id: UUID
    evidence_id: UUID
    run_id: UUID
    record_id: UUID
    original_filename: str = Field(max_length=500)
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_row: int = Field(strict=True, ge=1, le=2_147_483_647)
    operation: Literal[QueryType.CALLS, QueryType.NUMBER_SUMMARY, QueryType.RECORD_SOURCES]
    quoted: CallFacts | None = None  # the values that this line is cited for


class Metric(StrEnum):
    CALLS = "CALLS"
    INCOMING = "INCOMING"
    OUTGOING = "OUTGOING"
    VOICE = "VOICE"
    SMS = "SMS"
    TOTAL_DURATION_SECONDS = "TOTAL_DURATION_SECONDS"
    CONTACTS = "CONTACTS"
    ACTIVE_DAYS = "ACTIVE_DAYS"
    FILES = "FILES"  # evidence files that contain matching calls
    FIRST_CALL_AT = "FIRST_CALL_AT"
    LAST_CALL_AT = "LAST_CALL_AT"
    TOP_CONTACT = "TOP_CONTACT"
    BUSIEST_DAY = "BUSIEST_DAY"


WITHOUT_NUMBER = frozenset({Metric.CALLS, Metric.ACTIVE_DAYS, Metric.BUSIEST_DAY})
_COUNT: TypeAdapter[Any] = TypeAdapter(Annotated[int, Field(strict=True, ge=0)])
_VALUE_TYPES: dict[Metric, TypeAdapter[Any]] = {
    Metric.FIRST_CALL_AT: TypeAdapter(Moment),
    Metric.LAST_CALL_AT: TypeAdapter(Moment),
    Metric.TOP_CONTACT: TypeAdapter(Number),
    Metric.BUSIEST_DAY: TypeAdapter(date),
}


class _Claim(_Model):
    text: str = Field(min_length=1, max_length=1000)
    citations: list[Citation] = Field(default=[], max_length=MAX_CITATIONS)


class ObservedClaim(_Claim):
    kind: Literal[ClaimKind.OBSERVED_FACT]
    facts: CallFacts


class CalculatedClaim(_Claim):
    kind: Literal[ClaimKind.CALCULATED_SUMMARY]
    filter: CallFilter
    metric: Metric
    value: StrictInt | StrictStr

    @field_validator("metric")
    @classmethod
    def _has_number(cls, metric: Metric, info: ValidationInfo) -> Metric:
        wanted = info.data.get("filter")
        if wanted is not None and wanted.number is None and metric not in WITHOUT_NUMBER:
            raise ValueError("this needs a number in the filter")
        return metric

    @field_validator("value")
    @classmethod
    def _fits_metric(cls, value: int | str, info: ValidationInfo) -> int | str:
        if "metric" in info.data:
            _VALUE_TYPES.get(info.data["metric"], _COUNT).validate_python(value)
        return value

    def typed_value(self) -> int | str | datetime | date:
        return _VALUE_TYPES.get(self.metric, _COUNT).validate_python(self.value)


class OpinionClaim(_Claim):
    kind: Literal[ClaimKind.HYPOTHESIS, ClaimKind.INVESTIGATOR_CONCLUSION]


Claim = Annotated[ObservedClaim | CalculatedClaim | OpinionClaim, Field(discriminator="kind")]


class DraftAnswer(_Model):
    """No claims means that the author found nothing to say; the answer is a refusal."""

    claims: list[Claim] = Field(max_length=MAX_CLAIMS)


class Reason(_Model):
    code: str
    text: str


class SourceLine(_Model):
    """A cited line as the database knows it. Never filled from the draft."""

    reference: str
    label: str
    evidence_id: UUID
    run_id: UUID
    record_id: UUID
    original_filename: str
    evidence_sha256: str
    source_row: int
    is_current: bool


class CheckedCitation(_Model):
    is_valid: bool
    problems: list[Reason]
    source: SourceLine | None  # None if the citation is not valid


class CheckedClaim(_Model):
    kind: ClaimKind
    status: ClaimStatus
    text: str  # as drafted; its wording is not proven, even if VERIFIED
    statement: str | None  # written by code from the checked values; show this as the fact
    statement_ta: str | None = None  # the same in Tamil, from the same values
    explanation: list[Reason]
    citations: list[CheckedCitation]
    measure: str | None = None  # what was counted, also if the status is not VERIFIED
    measure_ta: str | None = None
    calculated_value: int | str | None = None
    supporting_filter: CallFilter | None = None  # ``calls`` returns every line behind a summary


class ExecutedQuery(_Model):
    query: QueryType
    filter: CallFilter | None
    result_count: int
    call_count: int | None
    record_count: int | None
    searched: Searched
    evidence_sources: list[EvidenceSource]


class Outcome(StrEnum):
    ANSWERED = "ANSWERED"  # every factual claim is verified
    PARTLY_ANSWERED = "PARTLY_ANSWERED"
    REFUSED = "REFUSED"  # nothing factual is supported


class GroundedAnswer(_Model):
    case_id: UUID
    origin: Origin
    outcome: Outcome
    refusal: Reason | None
    summary: list[str]  # the statements of VERIFIED claims, nothing else
    claims: list[CheckedClaim]
    status_counts: dict[ClaimStatus, int]
    missing_evidence: list[Limitation]
    limitations: list[Limitation]
    queries: list[ExecutedQuery]


def cite(result: QueryResult[Any], calls: Iterable[Call] | None = None) -> list[Citation]:
    """Citations for the lines behind a T9 answer, or behind some of its calls.

    Works for the queries that return lines: ``calls``, ``number_summary`` (its first
    and last call) and ``record_sources``. For other answers, first run ``calls``
    with their filter.
    """
    hashes = {source.run_id: source.source_sha256 for source in result.evidence_sources}
    lines: dict[UUID, RecordReference | Any] = {}
    if calls is None and result.query is QueryType.RECORD_SOURCES:
        lines = {line.record_id: line for line in result.results}
    else:
        if calls is None and result.query is QueryType.NUMBER_SUMMARY:
            calls = [c for r in result.results for c in (r.first_call, r.last_call) if c]
        for call in result.results if calls is None else calls:
            lines.update((line.record_id, line) for line in call.records)
    return [
        Citation(
            case_id=result.case_id, evidence_id=line.evidence_id, run_id=line.run_id,
            record_id=line.record_id, original_filename=line.original_filename,
            evidence_sha256=hashes[line.run_id], source_row=line.source_row,
            operation=result.query)  # type: ignore[arg-type]
        for line in lines.values()
    ]
