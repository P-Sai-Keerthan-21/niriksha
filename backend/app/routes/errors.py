"""Turns refusals into HTTP answers: a status, a stable code and a safe message."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg import OperationalError
from psycopg.errors import LockNotAvailable, QueryCanceled
from psycopg_pool import PoolTimeout

from app.assistant.model_client import Cancelled, ModelFailed, TooSlow
from app.assistant.runtime import ModelUnavailable
from app.assistant.service import AssistantBusy
from app.auth.errors import (
    AuthError,
    InvalidCredentials,
    NotLoggedIn,
    PasswordChangeRequired,
    SessionLocked,
    WeakPassword,
)
from app.documents.render import TemplateProblem
from app.documents.service import MissingFields
from app.investigation.access import AccessDenied
from app.investigation.evidence_files import EvidenceFileError
from app.investigation.service import Conflict
from app.parsers.source_file import ImportFileError

logger = logging.getLogger("tn.api")

_AUTH_STATUS: dict[type[AuthError], int] = {
    InvalidCredentials: 401,
    NotLoggedIn: 401,
    SessionLocked: 423,
    PasswordChangeRequired: 403,
    WeakPassword: 422,
}


def _answer(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"code": code, "detail": message}, status_code=status)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AuthError)
    async def auth_error(_request: Request, exc: AuthError) -> JSONResponse:
        return _answer(_AUTH_STATUS[type(exc)], exc.code, str(exc))

    @app.exception_handler(AccessDenied)
    async def access_denied(_request: Request, exc: AccessDenied) -> JSONResponse:
        return _answer(403, "not_permitted", str(exc))

    @app.exception_handler(Conflict)
    async def conflict(_request: Request, exc: Conflict) -> JSONResponse:
        return _answer(409, exc.code, str(exc))

    @app.exception_handler(MissingFields)
    async def missing_fields(_request: Request, exc: MissingFields) -> JSONResponse:
        return _answer(422, "missing_fields", ", ".join(exc.fields))

    @app.exception_handler(TemplateProblem)
    async def template_problem(_request: Request, exc: TemplateProblem) -> JSONResponse:
        return _answer(422, exc.code.lower(), "this template cannot be used")

    @app.exception_handler(EvidenceFileError)
    async def evidence_file(_request: Request, exc: EvidenceFileError) -> JSONResponse:
        return _answer(409, "evidence_unavailable", str(exc))

    @app.exception_handler(ImportFileError)
    async def unreadable_scan(_request: Request, exc: ImportFileError) -> JSONResponse:
        return _answer(422, exc.code.lower(), "this file could not be read")

    @app.exception_handler(AssistantBusy)
    async def assistant_busy(_request: Request, _exc: AssistantBusy) -> JSONResponse:
        return _answer(409, "ai_busy", "the NIRIKSHA AI Engine is still answering another question")

    @app.exception_handler(Cancelled)
    async def assistant_cancelled(_request: Request, _exc: Cancelled) -> JSONResponse:
        return _answer(409, "ai_cancelled", "the question was stopped")

    # ``GET /assistant/status`` tells which check failed.
    @app.exception_handler(ModelUnavailable)
    @app.exception_handler(ModelFailed)
    async def assistant_unavailable(_request: Request, _exc: Exception) -> JSONResponse:
        return _answer(503, "ai_unavailable",
                       "the NIRIKSHA AI Engine is not available; the search forms still work")

    @app.exception_handler(TooSlow)
    async def assistant_too_slow(_request: Request, _exc: TooSlow) -> JSONResponse:
        return _answer(504, "ai_timeout",
                       "the NIRIKSHA AI Engine took too long; the search forms still work")

    @app.exception_handler(LockNotAvailable)
    async def busy(_request: Request, _exc: LockNotAvailable) -> JSONResponse:
        return _answer(409, "conflict", "another operation, such as an import, is using this record")

    @app.exception_handler(QueryCanceled)
    async def too_slow(_request: Request, _exc: QueryCanceled) -> JSONResponse:
        return _answer(503, "too_slow", "this took too long; choose a shorter period")

    # Both are more general than the two above, which are still used where they fit.
    @app.exception_handler(OperationalError)
    @app.exception_handler(PoolTimeout)
    async def database_lost(_request: Request, exc: Exception) -> JSONResponse:
        logger.error("the database is not available: %s", type(exc).__name__)
        return _answer(503, "database_unavailable",
                       "the database is not available; nothing was changed or answered")

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
        # FastAPI's own answer repeats the input, which could be a password.
        fields = sorted({".".join(str(part) for part in error["loc"][1:]) for error in exc.errors()
                         if error["type"] != "json_invalid"})
        return _answer(422, "invalid_request", "check: " + (", ".join(fields) or "request body"))
