"""Reports, letters and email drafts. Nothing here can send anything (FR-12.5)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter

from app.documents.service import DocumentView, NewDocument, NewTemplate, Preview, TemplateView
from app.routes.dependencies import Investigator, ServicesDep

router = APIRouter()


@router.post("/document-templates", status_code=201)
def add_template(
    body: NewTemplate, user: Investigator, services: ServicesDep
) -> dict[str, UUID]:
    """Stores a DOCX (or text for an email) with {{placeholders}} for later use."""
    return {"id": services.documents.add_template(user.user_id, body)}


@router.get("/cases/{case_id}/document-templates")
def list_templates(
    case_id: UUID, user: Investigator, services: ServicesDep
) -> list[TemplateView]:
    return services.documents.list_templates(user.user_id, case_id)


@router.get("/cases/{case_id}/documents")
def list_documents(
    case_id: UUID, user: Investigator, services: ServicesDep
) -> list[DocumentView]:
    return services.documents.list_documents(user.user_id, case_id)


@router.post("/cases/{case_id}/documents", status_code=201)
def create_document(
    case_id: UUID, body: NewDocument, user: Investigator, services: ServicesDep
) -> DocumentView:
    """422 ``missing_fields`` names what the officer still has to give."""
    return services.documents.create(user.user_id, case_id, body)


@router.get("/cases/{case_id}/documents/{document_id}/preview")
def preview(
    case_id: UUID, document_id: UUID, user: Investigator, services: ServicesDep
) -> Preview:
    return services.documents.preview(user.user_id, case_id, document_id)


@router.post("/cases/{case_id}/documents/{document_id}/review")
def review(
    case_id: UUID, document_id: UUID, user: Investigator, services: ServicesDep
) -> DocumentView:
    return services.documents.review(user.user_id, case_id, document_id)


@router.post("/cases/{case_id}/documents/open-folder", status_code=204)
def open_folder(case_id: UUID, user: Investigator, services: ServicesDep) -> None:
    services.documents.show_folder(user.user_id, case_id)
