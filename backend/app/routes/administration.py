"""For administrators only. Nothing here returns case data."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.auth.administration import AnonymisedExport, AuditCheck, AuditExport, AuditPage
from app.routes.dependencies import Administrator, ServicesDep

router = APIRouter(prefix="/admin")


@router.get("/audit")
def audit(
    user: Administrator, services: ServicesDep,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0, le=10_000_000)] = 0,
    action: Annotated[str | None, Query(pattern=r"^[A-Z][A-Z_]{2,49}$")] = None,
    outcome: Literal["SUCCESS", "DENIED", "FAILED"] | None = None,
) -> AuditPage:
    return services.administration.audit_events(user.user_id, limit, offset, action, outcome)


@router.get("/audit/verify")
def verify(user: Administrator, services: ServicesDep) -> AuditCheck:
    """Calculates the hash chain again."""
    return services.administration.check_audit(user.user_id)


@router.post("/audit/export")
def export(user: Administrator, services: ServicesDep) -> AuditExport:
    return services.administration.export_audit(user.user_id)


@router.post("/anonymised-export")
def anonymised(user: Administrator, services: ServicesDep) -> AnonymisedExport:
    """Look at the sample before giving the file to anyone (FR-15.6)."""
    return services.administration.export_anonymised(user.user_id)
