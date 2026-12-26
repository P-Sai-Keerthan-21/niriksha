"""Checks a drafted answer against the evidence. Nothing in the draft is trusted."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter

from app.investigation.answer_models import DraftAnswer, GroundedAnswer, Origin
from app.routes.dependencies import Investigator, ServicesDep

router = APIRouter(prefix="/cases/{case_id}/answers")


@router.post("/verify")
def verify(
    case_id: UUID, body: DraftAnswer, user: Investigator, services: ServicesDep
) -> GroundedAnswer:
    # Whatever arrives here was sent by a logged-in person. Drafts of the language
    # model will be checked inside the backend, with Origin.AI.
    return services.answers.verify(user.user_id, case_id, body, origin=Origin.INVESTIGATOR)
