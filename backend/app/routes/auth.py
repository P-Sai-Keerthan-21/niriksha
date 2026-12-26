"""Login, session state, idle lock and own password."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks
from pydantic import BaseModel, Field, SecretStr

from app.auth.service import Principal
from app.routes.dependencies import AnySession, ServicesDep, UnlockedSession

router = APIRouter(prefix="/auth")

Password = Annotated[SecretStr, Field(min_length=1, max_length=256)]


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: Password


class UnlockRequest(BaseModel):
    password: Password


class PasswordChangeRequest(BaseModel):
    current_password: Password
    new_password: Password


class SessionState(BaseModel):
    user_id: UUID
    username: str
    display_name: str
    role: str
    locked: bool
    must_change_password: bool
    idle_lock_minutes: int
    idle_seconds_left: int

    @classmethod
    def of(cls, principal: Principal) -> SessionState:
        return cls(**{name: getattr(principal, name) for name in cls.model_fields})


class LoginResponse(BaseModel):
    session_token: str
    session: SessionState


@router.post("/login")
def login(body: LoginRequest, services: ServicesDep) -> LoginResponse:
    token, principal = services.auth.login(body.username, body.password.get_secret_value())
    return LoginResponse(session_token=token, session=SessionState.of(principal))


@router.get("/session")
def session(principal: AnySession) -> SessionState:
    """Does not count as activity, so the UI may poll it."""
    return SessionState.of(principal)


@router.post("/lock", status_code=204)
def lock(principal: AnySession, services: ServicesDep) -> None:
    services.auth.lock(principal)


@router.post("/unlock", status_code=204)
def unlock(body: UnlockRequest, principal: AnySession, services: ServicesDep) -> None:
    services.auth.unlock(principal, body.password.get_secret_value())


@router.post("/logout", status_code=204)
def logout(
    principal: AnySession, services: ServicesDep, background: BackgroundTasks
) -> None:
    services.auth.logout(principal)
    # The model's memory still holds the last question.
    background.add_task(services.assistant.release)


@router.post("/password", status_code=204)
def change_password(
    body: PasswordChangeRequest, principal: UnlockedSession, services: ServicesDep
) -> None:
    services.auth.change_password(
        principal, body.current_password.get_secret_value(), body.new_password.get_secret_value()
    )
