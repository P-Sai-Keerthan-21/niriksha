"""Text recognition of scanned files, started and reviewed by the officer."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.ocr.service import OcrView, PagePicture, Review
from app.progress import Activity
from app.routes.dependencies import Investigator, ServicesDep, TokenDep, WatchingInvestigator

router = APIRouter(prefix="/cases/{case_id}")
Page = Annotated[int, Query(ge=1, le=5000)]


@router.get("/activity")
def activity(case_id: UUID, user: WatchingInvestigator, services: ServicesDep) -> list[Activity]:
    """What runs for this officer in this case right now. Counts and steps, no content."""
    return services.cases.activity(user.user_id, case_id)


@router.post("/evidence/{evidence_id}/ocr")
def run(
    case_id: UUID, evidence_id: UUID, user: Investigator, services: ServicesDep, token: TokenDep
) -> OcrView:
    """Reads the missing pages. Returns when all are done, or after ``/ocr/stop``."""
    return services.ocr.run(
        user.user_id, case_id, evidence_id,
        lambda: services.auth.resolve(token, allow_locked=True, counts_as_activity=False))


@router.post("/evidence/{evidence_id}/ocr/stop", status_code=204)
def stop(case_id: UUID, evidence_id: UUID, user: Investigator, services: ServicesDep) -> None:
    services.ocr.stop(user.user_id, case_id, evidence_id)


@router.get("/evidence/{evidence_id}/ocr")
def view(case_id: UUID, evidence_id: UUID, user: Investigator, services: ServicesDep) -> OcrView:
    return services.ocr.view(user.user_id, case_id, evidence_id)


@router.get("/evidence/{evidence_id}/ocr/picture")
def picture(
    case_id: UUID, evidence_id: UUID, user: Investigator, services: ServicesDep, page: Page = 1
) -> PagePicture:
    return services.ocr.picture(user.user_id, case_id, evidence_id, page)


@router.post("/evidence/{evidence_id}/ocr/review")
def review(
    case_id: UUID, evidence_id: UUID, body: Review, user: Investigator, services: ServicesDep,
    page: Page = 1,
) -> OcrView:
    return services.ocr.review(user.user_id, case_id, evidence_id, page, body)
