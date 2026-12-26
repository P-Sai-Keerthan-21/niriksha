"""Who is calling, for every route.

A route takes one of the annotated types below. ``test_every_route_...`` fails if
a route has none, so a new route cannot be left open by accident.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request

from app.assistant.service import AssistantService
from app.auth.administration import AdministrationService
from app.auth.service import AuthService, Principal
from app.auth.users import UserService
from app.documents.service import DocumentService
from app.investigation.access import AccessDenied
from app.investigation.analysis_service import AnalysisService
from app.investigation.answer_service import AnswerService
from app.investigation.models import Role
from app.investigation.overview_service import OverviewService
from app.investigation.query_service import QueryService
from app.investigation.service import InvestigationService
from app.ocr.service import OcrService
from app.progress import Progress


@dataclass(frozen=True)
class Services:
    auth: AuthService
    users: UserService
    cases: InvestigationService
    queries: QueryService
    answers: AnswerService
    assistant: AssistantService
    overview: OverviewService
    analysis: AnalysisService
    documents: DocumentService
    administration: AdministrationService
    ocr: OcrService
    progress: Progress


def get_services(request: Request) -> Services:
    return request.app.state.services


ServicesDep = Annotated[Services, Depends(get_services)]


def bearer_token(request: Request) -> str | None:
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    return token if scheme.lower() == "bearer" and token else None


TokenDep = Annotated[str | None, Depends(bearer_token)]


def any_session(services: ServicesDep, token: TokenDep) -> Principal:
    """Logged in, even if locked or still on a temporary password."""
    return services.auth.resolve(
        token, allow_locked=True, allow_password_change=True, counts_as_activity=False
    )


def unlocked_session(services: ServicesDep, token: TokenDep) -> Principal:
    """Logged in and unlocked, even if still on a temporary password."""
    return services.auth.resolve(token, allow_password_change=True)


def administrator(services: ServicesDep, token: TokenDep) -> Principal:
    principal = services.auth.resolve(token)
    if principal.role is not Role.ADMINISTRATOR:
        raise AccessDenied
    return principal


def investigator(services: ServicesDep, token: TokenDep) -> Principal:
    """Administrators may not open cases (FR-1.3)."""
    principal = services.auth.resolve(token)
    if principal.role is not Role.INVESTIGATOR:
        raise AccessDenied
    return principal


def watching_investigator(services: ServicesDep, token: TokenDep) -> Principal:
    """For requests that a screen repeats by itself. They never keep the session awake."""
    principal = services.auth.resolve(token, counts_as_activity=False)
    if principal.role is not Role.INVESTIGATOR:
        raise AccessDenied
    return principal


AnySession = Annotated[Principal, Depends(any_session)]
UnlockedSession = Annotated[Principal, Depends(unlocked_session)]
Administrator = Annotated[Principal, Depends(administrator)]
AnyUser = Annotated[Principal, Depends(unlocked_session)]
Investigator = Annotated[Principal, Depends(investigator)]
WatchingInvestigator = Annotated[Principal, Depends(watching_investigator)]
