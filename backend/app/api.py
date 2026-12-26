"""FastAPI application factory."""

from __future__ import annotations

import platform
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from psycopg_pool import ConnectionPool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.assistant.planner import warm_up
from app.assistant.runtime import ModelRuntime
from app.assistant.service import AssistantService
from app.auth.administration import AdministrationService
from app.auth.passwords import Passwords
from app.auth.service import AuthService
from app.auth.sessions import SessionStore
from app.auth.users import UserService
from app.db.credentials import SecretValue
from app.db.paths import EXPORTS, OUTPUT, PG_HOST, app_folder
from app.documents.service import DocumentService
from app.investigation.analysis_service import AnalysisService
from app.investigation.answer_service import AnswerService
from app.investigation.overview_service import OverviewService
from app.investigation.query_service import QueryService
from app.investigation.service import InvestigationService
from app.ocr.service import OcrService
from app.progress import Progress
from app.routes import (
    administration,
    analysis,
    answers,
    assistant,
    auth,
    cases,
    documents,
    ocr,
    overview,
    queries,
    users,
)
from app.routes.dependencies import Services
from app.routes.errors import install_error_handlers
from app.runtime import SidecarRuntime
from app.security import APP_ORIGIN, TOKEN_HEADER, LaunchTokenMiddleware

API_HOST = PG_HOST  # both services are loopback-only


def build_services(pool: ConnectionPool, sessions: SessionStore | None = None) -> Services:
    sessions = sessions or SessionStore()
    passwords = Passwords()
    computer = platform.node() or "unknown"
    query_service = QueryService(pool, computer)
    answer_service = AnswerService(pool, query_service, computer)
    analysis_service = AnalysisService(pool, computer)
    folder = app_folder()
    progress = Progress()
    cases_service = InvestigationService(pool, computer, progress)
    return Services(
        auth=AuthService(pool, sessions, passwords, computer),
        users=UserService(pool, sessions, passwords, computer),
        cases=cases_service,
        queries=query_service,
        answers=answer_service,
        # Starts nothing yet: the model is loaded when the assistant is first used.
        assistant=AssistantService(
            pool, ModelRuntime(warm_up=warm_up), query_service, answer_service, computer,
            analysis_service, progress),
        overview=OverviewService(pool, computer),
        analysis=analysis_service,
        documents=DocumentService(pool, analysis_service, folder / OUTPUT, computer,
                                  progress=progress),
        administration=AdministrationService(pool, folder / EXPORTS, computer),
        ocr=OcrService(pool, cases_service, progress, computer),
        progress=progress,
    )


def create_app(runtime: SidecarRuntime, token: SecretValue) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Blocking on purpose: no request can be served before this completes.
        runtime.start()
        try:
            app.state.services = build_services(runtime.pool)
            try:
                yield
            finally:
                app.state.services.assistant.stop()
        finally:
            runtime.stop()

    app = FastAPI(
        title="NIRIKSHA Backend",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    # Last added runs first: host check, then CORS (which must answer browser
    # preflights, sent without custom headers), then the token check.
    app.add_middleware(LaunchTokenMiddleware, token=token)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[APP_ORIGIN],
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=[TOKEN_HEADER, "Authorization"],
        allow_credentials=False,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[API_HOST])

    install_error_handlers(app)
    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(cases.router)
    app.include_router(queries.router)
    app.include_router(answers.router)
    app.include_router(assistant.router)
    app.include_router(overview.router)
    app.include_router(analysis.router)
    app.include_router(documents.router)
    app.include_router(administration.router)
    app.include_router(ocr.router)

    @app.get("/health")
    def health() -> dict[str, str]:
        if not runtime.database_ready():
            raise HTTPException(status_code=503, detail="database unavailable")
        return {"status": "ready"}

    return app
