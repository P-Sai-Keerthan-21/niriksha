"""Answers one question: authorise, plan, check, search, build facts, verify, record.

The model takes part in one step only, choosing the search. No database connection is
held while it works. Nothing it writes reaches the officer.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from datetime import date, datetime
from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg import OperationalError
from psycopg.errors import QueryCanceled
from psycopg_pool import ConnectionPool

from app.assistant import conversation_store as store
from app.assistant import wording
from app.assistant.config import ConfigInvalid
from app.assistant.facts import FactBuilder, shown
from app.assistant.document_request import DocumentRequest, read_request
from app.assistant.follow_up import (
    Language,
    Previous,
    language_asked,
    language_of,
    refers_back,
)
from app.assistant.model_client import Cancelled, ModelFailed, OllamaClient, PromptTooLong, TooSlow
from app.assistant.models import (
    ModelChoice,
    AssistantAnswer,
    AssistantOutcome,
    AssistantStatus,
    Conversation,
    ConversationChange,
    Feedback,
    Message,
    ModelInfo,
    Understood,
)
from app.assistant.planner import PROMPT_VERSION, Covered, Planner
from app.assistant.records import (
    FROM_REFUSAL,
    SHOWN,
    VIEW_OF,
    RecordAnswer,
    RecordAnswers,
    Refuse,
    Request,
    Topic,
    earlier,
    request,
    speaks_of_calls,
    topic_of,
)
from app.assistant.runtime import ModelRuntime, ModelUnavailable, State
from app.assistant.tools import Search, Stop, StopKind, Tool, stop_before_the_model
from app.assistant.views import AFTER_REFUSAL, View, view_for
from app.auth.errors import AuthError
from app.db.session import user_transaction
from app.investigation import audit
from app.investigation import query_repository as queries
from app.investigation.access import AccessDenied
from app.investigation.analysis_models import Reference
from app.investigation.analysis_repository import references
from app.investigation.analysis_service import AnalysisService
from app.investigation.answer_models import DraftAnswer, GroundedAnswer, Origin
from app.investigation.answer_service import AnswerService
from app.investigation.case_operations import CaseOperations, found
from app.investigation.models import EvidenceCategory
from app.investigation.query_models import IST, CallFilter, NumberFilter, Period, QueryResult
from app.investigation.query_service import QueryService
from app.progress import Progress, Running, Step, Work

logger = logging.getLogger("tn.assistant")

LOAD_LIMIT = 120.0  # seconds; a cold start can take a minute if the computer is busy
PLAN_LIMIT = 20.0  # for each attempt
QUESTION_LIMIT = 90.0

_ASKED = "ASSISTANT_ASKED"
_ANSWERED = "ASSISTANT_ANSWERED"


class AssistantBusy(Exception):
    pass


class AssistantService(CaseOperations):
    def __init__(
        self, pool: ConnectionPool, runtime: ModelRuntime, query_service: QueryService,
        answer_service: AnswerService, computer_name: str | None = None,
        analysis: AnalysisService | None = None, progress: Progress | None = None,
    ) -> None:
        super().__init__(pool, computer_name)
        self._runtime = runtime
        self._queries = query_service
        self._answers = answer_service
        self._records = RecordAnswers(analysis or AnalysisService(pool, computer_name))
        self._progress = progress or Progress()
        self._turn = threading.Lock()
        runtime.selection = self.selected_model
        self._running_lock = threading.Lock()
        self._running: tuple[UUID, UUID] | None = None  # who may stop the question
        self._cancelled = threading.Event()
        self._client: OllamaClient | None = None

    # ----- the model ------------------------------------------------------

    def status(self) -> AssistantStatus:
        return AssistantStatus(state=self._runtime.state(), model=self._model(), models=self.choices())

    def choices(self) -> list[ModelChoice]:
        registry = self._runtime.registry()
        if registry is None:
            return []
        chosen = self._runtime.config
        return [ModelChoice(
            id=m.id, display_name=m.display_name, tag=m.model, installed=self._runtime.installed(m.model),
            selected=chosen is not None and m.id == chosen.id, evaluated=m.evaluated) for m in registry.models]

    def selected_model(self) -> str | None:
        """What the administrator chose. A database that cannot be read never means the default."""
        try:
            with self._pool.connection() as db:
                row = db.execute("SELECT text_value FROM app.settings WHERE key = 'assistant_model'").fetchone()
        except psycopg.Error as exc:
            logger.error("the selected model could not be read: %s", type(exc).__name__)
            raise ConfigInvalid("the selected model could not be read") from None
        return row[0] if row else None

    def cancel(self, user_id: UUID, case_id: UUID) -> None:
        """Stops the officer's own running question. Another officer's question is left alone."""
        with self._case(user_id, case_id, _ASKED):
            pass
        with self._running_lock:
            if self._running == (user_id, case_id):
                self._cancelled.set()
                if self._client is not None:
                    self._client.cancel()

    def prepare(self) -> None:
        """Load the model in the background, so that the first question is faster."""
        def load() -> None:
            try:
                self._runtime.ready(LOAD_LIMIT)
            except (ModelUnavailable, ModelFailed):
                pass  # ``status`` tells why
        if self._runtime.state() not in (State.READY, State.LOADING):
            threading.Thread(target=load, name="model-load", daemon=True).start()

    def release(self) -> None:
        """Unload the model, unless a question is being answered."""
        if self._turn.acquire(blocking=False):
            try:
                self._runtime.unload()
            finally:
                self._turn.release()

    def stop(self) -> None:
        self._runtime.stop()

    # ----- a question -----------------------------------------------------

    def ask(
        self, user_id: UUID, case_id: UUID, question: str, selected: list[UUID],
        check_session: Callable[[], object], conversation: UUID | None = None,
        language: Language | None = None,
    ) -> tuple[AssistantAnswer, Message | None]:
        """``check_session`` raises if the officer has logged out in the meantime."""
        question_id = uuid4()
        previous = None
        with self._case(user_id, case_id, _ASKED) as (db, case):
            if conversation:
                found(store.get_conversation(db, case, conversation))
                previous = store.last_search(db, case, conversation)
            runs = queries.current_runs(db, case)
            covered = queries.covered_period(db, case, [run.run_id for run in runs])
        if not self._turn.acquire(blocking=False):
            raise AssistantBusy
        with self._running_lock:
            self._running = (user_id, case_id)
            self._cancelled.clear()
        try:
            with self._case(user_id, case_id, _ASKED) as (db, _case):
                self._audit(db, _ASKED, case_id, "question", question_id,
                            origin=Origin.INVESTIGATOR, selected_count=len(selected))
            with (audit.part_of_question(question_id),
                  self._failures_audited(user_id, case_id, question_id),
                  self._progress.of(user_id, case_id, Work.QUESTION, Step.UNDERSTANDING,
                                    conversation) as work):
                answer, details, decision = self._answer(
                    user_id, case_id, question_id, question, selected, covered, previous, work)
                work.step(Step.SAVING)
                check_session()
                # Authorises once more. If this cannot be recorded, nothing is answered.
                message = None
                with self._case(user_id, case_id, _ANSWERED) as (db, case):
                    self._audit(db, _ANSWERED, case_id, "question", question_id, **details)
                    if conversation:
                        message = store.add_message(
                            db, case, conversation, question, language_asked(question)
                            or language or language_of(question), decision, answer)
                return answer, message
        finally:
            with self._running_lock:
                self._running = self._client = None
            self._turn.release()

    def _answer(
        self, user_id: UUID, case_id: UUID, question_id: UUID, question: str,
        selected: list[UUID], covered: Covered, previous: Previous | None, work: Running,
    ) -> tuple[AssistantAnswer, dict[str, str | int | bool], Search | Stop | Request]:
        began = time.monotonic()
        deadline = began + QUESTION_LIMIT
        clock = _Stopwatch(deadline)
        decision = self._decide(question, covered, len(selected), clock, previous, work)
        model = self._model()
        if model is None:
            raise ModelUnavailable(State.NOT_CONFIGURED)
        clock.lap("plan")

        result: QueryResult[Any] | None = None
        grounded: GroundedAnswer | None = None
        notices: list[str] = []
        opens: View | None = None
        records: RecordAnswer | None = None
        document: DocumentRequest | None = None
        if isinstance(decision, Request):
            work.step(Step.SEARCHING)
            records = self._record_answer(user_id, case_id, question, decision)
            clock.lap("query")
            opens = VIEW_OF.get(decision.topic)
            found_some = bool(records.lines)
            outcome = AssistantOutcome.ANSWERED if found_some else AssistantOutcome.REFUSED
            refusal = None if found_some else wording.reason(f"NOTHING_{decision.topic}")
        elif isinstance(decision, Stop):
            outcome = AssistantOutcome(decision.kind)
            if decision.kind is StopKind.OPENS_VIEW:
                refusal, opens = None, View(decision.code)
                if opens is View.DOCUMENTS:
                    document = read_request(question, datetime.now(IST).date(), covered)
            else:
                refusal, opens = wording.reason(decision.code), AFTER_REFUSAL.get(decision.code)
        else:
            work.step(Step.SEARCHING)
            result = self._search(
                user_id, case_id, decision, list(decision.records) or selected)
            claims = FactBuilder(self._queries, user_id, case_id).claims(decision, result)
            clock.lap("query")
            work.step(Step.CHECKING)
            if decision.tool is Tool.IMPORT_QUALITY:
                outcome, refusal = AssistantOutcome.ANSWERED, None
            else:
                grounded = self._answers.verify(
                    user_id, case_id, DraftAnswer(claims=claims), origin=Origin.AI)
                outcome, refusal = AssistantOutcome(grounded.outcome), grounded.refusal
            clock.lap("verify")
            if decision.tool in (Tool.IMPORT_QUALITY, Tool.SHARED_NUMBERS):
                notices.append("SYSTEM_COUNT")
            if result.result_count > shown(decision.tool):
                notices.append("LIST_SHORTENED")

        ocr_confidence = self._ocr_confidence(user_id, case_id, grounded, records)
        answer = AssistantAnswer(
            question_id=question_id, case_id=case_id, outcome=outcome,
            understood=Understood.of(decision) if isinstance(decision, Search) else None,
            answer=grounded, result=result, refusal=refusal,
            notices=[wording.notice(code) for code in notices] + (
                [] if ocr_confidence is None else [wording.ocr_notice(ocr_confidence)]),
            model=model, timing_ms=clock.laps, opens=opens, records=records, document=document,
            ocr_confidence=ocr_confidence)
        details = {
            "answer_outcome": outcome,
            "attempts": 0 if isinstance(decision, Request) else decision.attempts,
            "selected_count": len(selected), "model_digest": model.digest,
            "prompt_version": PROMPT_VERSION, "config_version": model.config_version,
            "duration_ms": int((time.monotonic() - began) * 1000),
            **({"refusal_code": refusal.code} if refusal else {}),
            **(_used(decision) if isinstance(decision, Search) else {}),
            **({"query_type": f"RECORDS_{records.topic}", "result_count": records.total}
               if records else {}),
            **({"claim_count": len(grounded.claims),
                "verified_count": len(grounded.summary)} if grounded else {}),
        }
        return answer, details, decision

    def _decide(
        self, question: str, covered: Covered, selected: int, clock: _Stopwatch,
        previous: Previous | None, work: Running,
    ) -> Search | Stop | Request:
        view = view_for(question)
        today = datetime.now(IST).date()
        before = previous.asked if previous else {}
        back = refers_back(question)
        topic = topic_of(question, view)
        if topic is None and view is None and back and before.get("records") and not (
                speaks_of_calls(question)):
            topic = Topic(before["records"])
        if topic is not None:
            if stop := stop_before_the_model(question):
                return stop
            return self._request(question, topic, today, covered, before, back)
        if view:
            return Stop(StopKind.OPENS_VIEW, view)
        if before.get("records"):
            previous = None  # its filters belong to another kind of record

        def complete(messages: list[dict[str, str]], schema: dict[str, Any]) -> str:
            # Only now: a question that merely changes a filter needs no model.
            work.step(Step.CHOOSING)
            asked = time.monotonic()
            client = self._runtime.ready(LOAD_LIMIT)
            clock.extend(time.monotonic() - asked)  # loading is not the question's fault
            client.reset()
            with self._running_lock:
                self._client = client
            if self._cancelled.is_set():
                raise Cancelled("the question was stopped")
            left = min(PLAN_LIMIT, client.config.timeout_s, clock.deadline - time.monotonic())
            return client.complete(messages, schema, left)
        try:
            decision = Planner(complete).decide(question, today, covered, selected, previous)
        except PromptTooLong:
            return Stop(StopKind.NOT_UNDERSTOOD, "QUESTION_TOO_LONG")
        # The model says that call records cannot answer this. Other records may.
        if isinstance(decision, Stop) and (other := FROM_REFUSAL.get(decision.code)) and not (
                speaks_of_calls(question)):
            wanted = self._request(question, other, today, covered, {}, False)
            return wanted if isinstance(wanted, Request) else decision
        return decision

    @staticmethod
    def _request(
        question: str, topic: Topic, today: date, covered: Covered, before: Mapping[str, Any],
        back: bool,
    ) -> Request | Stop:
        kept: Mapping[str, Any] | None = None
        if before.get("records") == topic and back:
            kept = before
        elif before.get("number") and not before.get("contact") and (
                back or topic is Topic.SUBSCRIBER):
            kept = {"number": before["number"]}  # "Whose number is it?" after a search
        wanted = request(question, topic, today, covered, kept)
        return Stop(StopKind.NEEDS_INPUT, wanted.code) if isinstance(wanted, Refuse) else wanted

    def _record_answer(
        self, user_id: UUID, case_id: UUID, question: str, wanted: Request
    ) -> RecordAnswer:
        if wanted.topic is not Topic.EARLIER:
            return self._records.answer(user_id, case_id, wanted)
        with self._case(user_id, case_id, "CONVERSATION_READ") as (db, case):
            return earlier(*store.earlier_questions(
                db, case, wanted.number and wanted.number[-10:], SHOWN))

    def _ocr_confidence(
        self, user_id: UUID, case_id: UUID, grounded: GroundedAnswer | None,
        records: RecordAnswer | None,
    ) -> float | None:
        """The lowest confidence of a scanned page behind this answer (FR-6.5)."""
        if records:
            sources = [r for line in records.lines for r in line.sources]
        elif grounded:
            cited = {c.source.record_id for claim in grounded.claims for c in claim.citations
                     if c.source}
            with self._case(user_id, case_id, _ANSWERED) as (db, _case):
                sources = [Reference(**row) for row in references(
                    db, EvidenceCategory.CDR, cited).values()]
        else:
            return None
        return min((r.ocr_confidence for r in sources if r.ocr_confidence is not None),
                   default=None)

    def _search(
        self, user_id: UUID, case_id: UUID, search: Search, selected: list[UUID]
    ) -> QueryResult[Any]:
        """The only place where a plan leads to a query."""
        service, wanted = self._queries, search.wanted
        match search.tool:
            case Tool.IMPORT_QUALITY:
                return service.import_quality(user_id, case_id)
            case Tool.RECORD_SOURCES:
                return service.record_sources(user_id, case_id, selected)
            case Tool.SHARED_NUMBERS:
                assert isinstance(wanted, Period)
                return service.shared_numbers(user_id, case_id, wanted)
            case Tool.NUMBER_SUMMARY:
                assert isinstance(wanted, NumberFilter)
                return service.number_summary(user_id, case_id, wanted)
            case Tool.CONTACTS:
                assert isinstance(wanted, NumberFilter)
                return service.contacts(user_id, case_id, wanted)
            case Tool.DAYS:
                assert isinstance(wanted, CallFilter)
                return service.days(user_id, case_id, wanted, busiest_first=True)
            case Tool.CALLS:
                assert isinstance(wanted, CallFilter)
                return service.calls(user_id, case_id, wanted)

    # ----- conversations --------------------------------------------------

    def start_conversation(
        self, user_id: UUID, case_id: UUID, title: str | None
    ) -> Conversation:
        with self._case(user_id, case_id, "CONVERSATION_STARTED") as (db, case):
            new = store.add_conversation(db, case, title or store.UNTITLED)
            self._audit(db, "CONVERSATION_STARTED", case_id, "conversation", new.id)
            return new

    def list_conversations(
        self, user_id: UUID, case_id: UUID, archived: bool
    ) -> list[Conversation]:
        with self._case(user_id, case_id, "CONVERSATIONS_LISTED") as (db, case):
            return store.list_conversations(db, case, archived)

    def change_conversation(
        self, user_id: UUID, case_id: UUID, conversation: UUID, change: ConversationChange
    ) -> Conversation:
        """There is no deletion: what an officer was told stays part of the case."""
        with self._case(user_id, case_id, "CONVERSATION_CHANGED") as (db, case):
            changed = found(store.change_conversation(db, case, conversation, change))
            self._audit(db, "CONVERSATION_CHANGED", case_id, "conversation", conversation,
                        **({} if change.archived is None else {"archived": change.archived}))
            return changed

    def list_messages(
        self, user_id: UUID, case_id: UUID, conversation: UUID
    ) -> list[Message]:
        with self._case(user_id, case_id, "CONVERSATION_READ") as (db, case):
            found(store.get_conversation(db, case, conversation))
            self._audit(db, "CONVERSATION_READ", case_id, "conversation", conversation)
            return store.list_messages(db, case, conversation)

    def give_feedback(self, user_id: UUID, case_id: UUID, feedback: Feedback) -> None:
        with self._case(user_id, case_id, "ANSWER_RATED") as (db, case):
            found(store.add_feedback(db, case, feedback) or None)
            self._audit(db, "ANSWER_RATED", case_id, "message", feedback.message_id,
                        rating=feedback.rating)

    # ----- helpers --------------------------------------------------------

    def _model(self) -> ModelInfo | None:
        config = self._runtime.config
        return config and ModelInfo(
            id=config.id, display_name=config.display_name, name=config.model, digest=config.digest, prompt_version=PROMPT_VERSION,
            config_version=config.config_version, evaluated=config.evaluated)

    @contextmanager
    def _failures_audited(
        self, user_id: UUID, case_id: UUID, question_id: UUID
    ) -> Iterator[None]:
        try:
            yield
        except Exception as exc:
            denied = isinstance(exc, AccessDenied)
            try:
                with user_transaction(self._pool, user_id) as db:
                    self._audit(
                        db, _ANSWERED,
                        # Without access, the officer may not add events to the case.
                        None if denied else case_id, "question", question_id,
                        audit.Outcome.DENIED if denied else audit.Outcome.FAILED,
                        failure_code=_failure_code(exc))
            except Exception as second:
                # The database is probably the cause. The first error matters more.
                logger.error("a failed question was not recorded: %s", type(second).__name__)
            raise


class _Stopwatch:
    """Times each step, and ends the question if the steps together take too long."""

    def __init__(self, deadline: float) -> None:
        self.laps: dict[str, int] = {}
        self.deadline = deadline
        self._last = time.monotonic()

    def extend(self, seconds: float) -> None:
        self.deadline += seconds

    def lap(self, name: str) -> None:
        now = time.monotonic()
        self.laps[name], self._last = int((now - self._last) * 1000), now
        if now > self.deadline:
            raise TooSlow("the question took too long")


def _used(search: Search) -> dict[str, str | int | bool]:
    """Which arguments were used, never their values."""
    given = set(search.given)
    return {
        "query_type": search.tool, "has_number": "number" in given,
        "has_contact": "contact" in given, "has_period": bool({"first_day", "last_day"} & given),
        "has_daily_times": "daily_from" in given, "has_direction": "direction" in given,
        "has_kind": "kind" in given,
    }


def _failure_code(exc: Exception) -> str:
    for kind, code in (
        (Cancelled, "CANCELLED"), (AccessDenied, "ACCESS_DENIED"), (AuthError, "SESSION_ENDED"), (TooSlow, "AI_TIMEOUT"),
        (ModelUnavailable, "AI_UNAVAILABLE"), (ModelFailed, "AI_UNAVAILABLE"),
        (QueryCanceled, "DATABASE_TIMEOUT"), (OperationalError, "DATABASE_UNAVAILABLE"),
    ):
        if isinstance(exc, kind):
            return code
    return "INTERNAL_ERROR"
