"""User and setting administration, for administrators only."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.investigation.models import Role
from app.routes.auth import Password
from app.assistant.models import ModelChoice
from app.investigation.service import Conflict
from app.routes.dependencies import Administrator, ServicesDep

router = APIRouter(prefix="/admin")


class UserView(BaseModel):
    id: UUID
    username: str
    display_name: str
    role: str
    is_active: bool
    created_at: datetime


class NewUserRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    display_name: str = Field(min_length=1, max_length=200)
    role: Role
    temporary_password: Password


class CreatedUser(BaseModel):
    id: UUID


class ActiveRequest(BaseModel):
    active: bool


class PasswordResetRequest(BaseModel):
    temporary_password: Password


class OcrConfidenceRequest(BaseModel):
    percent: int


class AssistantModelRequest(BaseModel):
    model_id: str = Field(min_length=1, max_length=40)


class IdleLockRequest(BaseModel):
    minutes: int


@router.get("/users")
def list_users(admin: Administrator, services: ServicesDep) -> list[UserView]:
    return [UserView(**vars(user)) for user in services.users.list_users(admin.user_id)]


@router.post("/users", status_code=201)
def create_user(body: NewUserRequest, admin: Administrator, services: ServicesDep) -> CreatedUser:
    return CreatedUser(id=services.users.create_user(
        admin.user_id, body.username, body.display_name, body.role,
        body.temporary_password.get_secret_value(),
    ))


@router.post("/users/{user_id}/active", status_code=204)
def set_active(
    user_id: UUID, body: ActiveRequest, admin: Administrator, services: ServicesDep
) -> None:
    services.users.set_active(admin.user_id, user_id, body.active)


@router.post("/users/{user_id}/password", status_code=204)
def reset_password(
    user_id: UUID, body: PasswordResetRequest, admin: Administrator, services: ServicesDep
) -> None:
    services.users.reset_password(
        admin.user_id, user_id, body.temporary_password.get_secret_value()
    )


@router.post("/settings/idle-lock", status_code=204)
def set_idle_lock(body: IdleLockRequest, admin: Administrator, services: ServicesDep) -> None:
    services.users.set_idle_lock_minutes(admin.user_id, body.minutes)


@router.post("/settings/ocr-confidence", status_code=204)
def set_ocr_confidence(
    body: OcrConfidenceRequest, admin: Administrator, services: ServicesDep
) -> None:
    services.users.set_ocr_confidence(admin.user_id, body.percent)


@router.get("/settings/assistant-model")
def assistant_models(_admin: Administrator, services: ServicesDep) -> list[ModelChoice]:
    return services.assistant.choices()


@router.post("/settings/assistant-model", status_code=204)
def set_assistant_model(
    body: AssistantModelRequest, admin: Administrator, services: ServicesDep
) -> None:
    """Only a model of the list that is downloaded can be chosen."""
    chosen = next((m for m in services.assistant.choices() if m.id == body.model_id), None)
    if chosen is None:
        raise Conflict("choose a model from the list")
    if not chosen.installed:
        raise Conflict("this model is not downloaded on this computer")
    services.users.set_assistant_model(admin.user_id, chosen.id)
