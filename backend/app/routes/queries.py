"""Fixed questions about imported calls. Searched numbers travel in the body, never in a URL."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.investigation.query_models import (
    MAX_OFFSET,
    MAX_PAGE,
    Call,
    CallFilter,
    Contact,
    Day,
    ImportQuality,
    NumberFilter,
    NumberSummary,
    Period,
    QueryResult,
    RecordSource,
    SharedNumber,
)
from app.investigation.query_service import MAX_LOOKUP
from app.routes.dependencies import Investigator, ServicesDep

router = APIRouter(prefix="/cases/{case_id}/queries")

Limit = Annotated[int, Query(ge=1, le=MAX_PAGE)]
Offset = Annotated[int, Query(ge=0, le=MAX_OFFSET)]


class RecordRequest(BaseModel):
    record_ids: list[UUID] = Field(min_length=1, max_length=MAX_LOOKUP)


@router.post("/number-summary")
def number_summary(
    case_id: UUID, body: NumberFilter, user: Investigator, services: ServicesDep
) -> QueryResult[NumberSummary]:
    return services.queries.number_summary(user.user_id, case_id, body)


@router.post("/contacts")
def contacts(
    case_id: UUID, body: NumberFilter, user: Investigator, services: ServicesDep,
    limit: Limit = 100, offset: Offset = 0,
) -> QueryResult[Contact]:
    return services.queries.contacts(user.user_id, case_id, body, limit=limit, offset=offset)


@router.post("/calls")
def calls(
    case_id: UUID, body: CallFilter, user: Investigator, services: ServicesDep,
    limit: Limit = 100, offset: Offset = 0,
) -> QueryResult[Call]:
    return services.queries.calls(user.user_id, case_id, body, limit=limit, offset=offset)


@router.post("/days")
def days(
    case_id: UUID, body: CallFilter, user: Investigator, services: ServicesDep,
    busiest_first: bool = False, limit: Limit = 100, offset: Offset = 0,
) -> QueryResult[Day]:
    return services.queries.days(
        user.user_id, case_id, body, busiest_first=busiest_first, limit=limit, offset=offset)


@router.post("/shared-numbers")
def shared_numbers(
    case_id: UUID, body: Period, user: Investigator, services: ServicesDep,
    limit: Limit = 100, offset: Offset = 0,
) -> QueryResult[SharedNumber]:
    return services.queries.shared_numbers(user.user_id, case_id, body, limit=limit, offset=offset)


@router.get("/import-quality")
def import_quality(
    case_id: UUID, user: Investigator, services: ServicesDep
) -> QueryResult[ImportQuality]:
    return services.queries.import_quality(user.user_id, case_id)


@router.post("/record-sources")
def record_sources(
    case_id: UUID, body: RecordRequest, user: Investigator, services: ServicesDep
) -> QueryResult[RecordSource]:
    return services.queries.record_sources(user.user_id, case_id, body.record_ids)
