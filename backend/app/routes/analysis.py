"""Questions that connect all kinds of records. Searched values travel in the body."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter

from app.investigation.analysis_models import (
    CaseMatch,
    CaseSummary,
    LeadRequest,
    Leads,
    PaymentRequest,
    Payments,
    Profile,
    ProfileRequest,
    SourceLineView,
    SourceRequest,
    Step,
    Timeline,
    TimelineRequest,
)
from app.investigation.legal import LegalAnswer
from app.routes.dependencies import Investigator, ServicesDep

router = APIRouter(prefix="/cases/{case_id}")


@router.post("/profile")
def profile(
    case_id: UUID, body: ProfileRequest, user: Investigator, services: ServicesDep
) -> Profile:
    return services.analysis.profile(user.user_id, case_id, body)


@router.get("/links")
def links(case_id: UUID, user: Investigator, services: ServicesDep) -> list[CaseMatch]:
    return services.analysis.links(user.user_id, case_id)


@router.post("/timeline")
def timeline(
    case_id: UUID, body: TimelineRequest, user: Investigator, services: ServicesDep
) -> Timeline:
    return services.analysis.timeline(user.user_id, case_id, body)


@router.post("/transactions")
def transactions(
    case_id: UUID, body: PaymentRequest, user: Investigator, services: ServicesDep
) -> Payments:
    return services.analysis.payments(user.user_id, case_id, body)


@router.post("/sources")
def sources(
    case_id: UUID, body: SourceRequest, user: Investigator, services: ServicesDep
) -> list[SourceLineView]:
    """The original line of any record, whatever its type."""
    return services.analysis.sources(user.user_id, case_id, body)


@router.post("/indicators")
def indicators(
    case_id: UUID, body: LeadRequest, user: Investigator, services: ServicesDep
) -> Leads:
    """Leads to verify, found by fixed rules. Never a conclusion about a person."""
    return services.analysis.leads(user.user_id, case_id, body)


@router.get("/guidance")
def guidance(case_id: UUID, user: Investigator, services: ServicesDep) -> list[Step]:
    return services.analysis.next_steps(user.user_id, case_id)


@router.get("/summary")
def summary(case_id: UUID, user: Investigator, services: ServicesDep) -> CaseSummary:
    return services.analysis.summary(user.user_id, case_id)


@router.get("/legal")
def legal(case_id: UUID, user: Investigator, services: ServicesDep) -> LegalAnswer:
    """Call this only when the officer asks for legal provisions (FR-10.1)."""
    return services.analysis.legal(user.user_id, case_id)
