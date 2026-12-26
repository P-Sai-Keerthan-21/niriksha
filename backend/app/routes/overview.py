"""The first screen, the state of the program, and the history of a case."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.investigation.models import Case
from app.investigation.overview_service import CaseChange, HistoryEntry, Overview, SystemStatus
from app.routes.dependencies import AnyUser, Investigator, ServicesDep

router = APIRouter()


@router.get("/overview")
def overview(user: Investigator, services: ServicesDep) -> Overview:
    return services.overview.overview(user.user_id)


@router.get("/system/status")
def system_status(user: AnyUser, services: ServicesDep) -> SystemStatus:
    """Holds no case data. The state of the assistant has its own route."""
    return services.overview.system_status(user.user_id)


@router.get("/cases/{case_id}/history")
def history(
    case_id: UUID, user: Investigator, services: ServicesDep,
    limit: Annotated[int, Query(ge=1, le=500)] = 100, offset: Annotated[int, Query(ge=0)] = 0,
) -> list[HistoryEntry]:
    return services.overview.history(user.user_id, case_id, limit, offset)


@router.patch("/cases/{case_id}")
def change_case(
    case_id: UUID, body: CaseChange, user: Investigator, services: ServicesDep
) -> Case:
    services.overview.change_case(user.user_id, case_id, body)
    return services.cases.open_case(user.user_id, case_id)
