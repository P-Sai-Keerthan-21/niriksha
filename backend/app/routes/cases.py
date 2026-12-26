"""Cases, assignments and the evidence inventory, for investigators only."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field, StringConstraints

from app.investigation.models import (
    Assignment,
    CallRecord,
    Case,
    CaseStatus,
    Colleague,
    Evidence,
    EvidenceCategory,
    ImportSummary,
    NewCase,
    RejectedLine,
    ScanResult,
)
from app.routes.dependencies import Investigator, ServicesDep

router = APIRouter()


def _line(max_length: int):  # type: ignore[no-untyped-def]
    return StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)


class NewCaseRequest(BaseModel):
    crime_number: Annotated[str, _line(100)]
    incident_date: date
    station: Annotated[str, _line(200)]
    district: Annotated[str, _line(200)]
    description: str = Field(default="", max_length=10_000)


class CaseStatusRequest(BaseModel):
    status: CaseStatus


class FolderRequest(BaseModel):
    path: Annotated[str, _line(1000)]


class AssignmentRequest(BaseModel):
    user_id: UUID


class ConfirmRequest(BaseModel):
    evidence_ids: list[UUID] = Field(min_length=1, max_length=10_000)


class CategoryRequest(BaseModel):
    category: EvidenceCategory


class ImportRequest(BaseModel):
    replace_earlier_version: bool = False


class IntegrityResult(BaseModel):
    matches_original: bool


@router.get("/investigators")
def list_investigators(user: Investigator, services: ServicesDep) -> list[Colleague]:
    """Colleagues a case can be assigned to."""
    return services.cases.list_colleagues(user.user_id)


@router.get("/cases")
def list_cases(user: Investigator, services: ServicesDep) -> list[Case]:
    """The user's own and assigned cases, most recently active first."""
    return services.cases.list_cases(user.user_id)


@router.post("/cases", status_code=201)
def create_case(body: NewCaseRequest, user: Investigator, services: ServicesDep) -> Case:
    return services.cases.create_case(user.user_id, NewCase(**dict(body)))


@router.get("/cases/{case_id}")
def open_case(case_id: UUID, user: Investigator, services: ServicesDep) -> Case:
    """Recorded in the audit log as opening the case."""
    return services.cases.open_case(user.user_id, case_id)


@router.post("/cases/{case_id}/status", status_code=204)
def set_status(
    case_id: UUID, body: CaseStatusRequest, user: Investigator, services: ServicesDep
) -> None:
    services.cases.set_case_status(user.user_id, case_id, body.status)


@router.get("/cases/{case_id}/assignments")
def list_assignments(
    case_id: UUID, user: Investigator, services: ServicesDep
) -> list[Assignment]:
    return services.cases.list_assignments(user.user_id, case_id)


@router.post("/cases/{case_id}/assignments", status_code=204)
def assign(
    case_id: UUID, body: AssignmentRequest, user: Investigator, services: ServicesDep
) -> None:
    services.cases.assign_investigator(user.user_id, case_id, body.user_id)


@router.post("/cases/{case_id}/assignments/{user_id}/revoke", status_code=204)
def revoke(case_id: UUID, user_id: UUID, user: Investigator, services: ServicesDep) -> None:
    services.cases.revoke_assignment(user.user_id, case_id, user_id)


@router.post("/cases/{case_id}/folder")
def set_folder(
    case_id: UUID, body: FolderRequest, user: Investigator, services: ServicesDep
) -> ScanResult:
    """Link the case to its one folder, then scan it (FR-2.2, FR-3.1).

    If the scan fails the folder stays linked; repeat with ``/scan``.
    """
    services.cases.set_evidence_folder(user.user_id, case_id, Path(body.path))
    return services.cases.scan_folder(user.user_id, case_id)


@router.post("/cases/{case_id}/scan")
def scan(case_id: UUID, user: Investigator, services: ServicesDep) -> ScanResult:
    return services.cases.scan_folder(user.user_id, case_id)


@router.get("/cases/{case_id}/evidence")
def list_evidence(case_id: UUID, user: Investigator, services: ServicesDep) -> list[Evidence]:
    """The inventory table (FR-3.2)."""
    return services.cases.list_evidence(user.user_id, case_id)


@router.post("/cases/{case_id}/evidence/confirm", status_code=204)
def confirm_evidence(
    case_id: UUID, body: ConfirmRequest, user: Investigator, services: ServicesDep
) -> None:
    services.cases.confirm_evidence(user.user_id, case_id, body.evidence_ids)


@router.post("/cases/{case_id}/evidence/{evidence_id}/category", status_code=204)
def correct_category(
    case_id: UUID, evidence_id: UUID, body: CategoryRequest, user: Investigator,
    services: ServicesDep,
) -> None:
    services.cases.correct_evidence_category(user.user_id, case_id, evidence_id, body.category)


@router.post("/cases/{case_id}/evidence/{evidence_id}/verify")
def verify_integrity(
    case_id: UUID, evidence_id: UUID, user: Investigator, services: ServicesDep
) -> IntegrityResult:
    """Hash the original file again and compare."""
    return IntegrityResult(matches_original=services.cases.verify_evidence_integrity(
        user.user_id, case_id, evidence_id))


@router.post("/cases/{case_id}/evidence/{evidence_id}/import")
def import_evidence(
    case_id: UUID, evidence_id: UUID, body: ImportRequest, user: Investigator,
    services: ServicesDep,
) -> ImportSummary:
    """Parse a confirmed file. A file that cannot be read gives status FAILED and a code."""
    return services.cases.import_evidence(
        user.user_id, case_id, evidence_id, replace_earlier_version=body.replace_earlier_version)


@router.get("/cases/{case_id}/imports")
def list_imports(case_id: UUID, user: Investigator, services: ServicesDep) -> list[ImportSummary]:
    """Every attempt, newest first (FR-5.6)."""
    return services.cases.list_imports(user.user_id, case_id)


@router.get("/cases/{case_id}/imports/{run_id}")
def get_import(
    case_id: UUID, run_id: UUID, user: Investigator, services: ServicesDep
) -> ImportSummary:
    return services.cases.get_import(user.user_id, case_id, run_id)


Limit = Annotated[int, Query(ge=1, le=500)]
Offset = Annotated[int, Query(ge=0, le=10_000_000)]


@router.get("/cases/{case_id}/imports/{run_id}/rejects")
def list_rejects(
    case_id: UUID, run_id: UUID, user: Investigator, services: ServicesDep,
    limit: Limit = 100, offset: Offset = 0,
) -> list[RejectedLine]:
    """Line numbers and reasons, without the content of the lines."""
    return services.cases.list_import_rejects(
        user.user_id, case_id, run_id, limit=limit, offset=offset)


@router.get("/cases/{case_id}/imports/{run_id}/calls")
def list_calls(
    case_id: UUID, run_id: UUID, user: Investigator, services: ServicesDep,
    limit: Limit = 100, offset: Offset = 0,
) -> list[CallRecord]:
    return services.cases.list_imported_calls(
        user.user_id, case_id, run_id, limit=limit, offset=offset)
