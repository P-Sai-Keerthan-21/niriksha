"""What the assistant's routes accept and return."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import Annotated, Any, Self
from uuid import UUID

from pydantic import Field, StringConstraints

from app.assistant.document_request import DocumentRequest
from app.assistant.follow_up import Language
from app.assistant.records import RecordAnswer
from app.assistant.runtime import State
from app.assistant.tools import Search, Tool
from app.assistant.views import View
from app.investigation.answer_models import GroundedAnswer, Reason
from app.investigation.query_models import CallFilter, Direction, Kind, QueryResult, _Model

MAX_SELECTED = 20


class Question(_Model):
    """Unknown fields are refused, so no caller can name a model, a tool or a prompt."""

    question: Annotated[str, StringConstraints(
        strict=True, strip_whitespace=True, min_length=1, max_length=1000)]
    selected_record_ids: list[UUID] = Field(default=[], max_length=MAX_SELECTED)


class AssistantOutcome(StrEnum):
    ANSWERED = "ANSWERED"
    PARTLY_ANSWERED = "PARTLY_ANSWERED"
    REFUSED = "REFUSED"
    NEEDS_INPUT = "NEEDS_INPUT"
    NOT_UNDERSTOOD = "NOT_UNDERSTOOD"
    OPENS_VIEW = "OPENS_VIEW"


class Understood(_Model):
    """What was really searched. The screen must show it: a date can be misread."""

    tool: Tool
    number: str | None = None
    contact: str | None = None
    first_day: date | None = None
    last_day: date | None = None  # included
    daily_from: time | None = None
    daily_to: time | None = None
    direction: Direction | None = None
    kind: Kind | None = None
    unchecked: tuple[str, ...] = ()  # taken from the model alone: the officer should look twice
    carried: tuple[str, ...] = ()  # kept from the last search of the conversation

    @classmethod
    def of(cls, search: Search) -> Self:
        wanted = search.wanted
        if wanted is None:
            return cls(tool=search.tool, unchecked=search.unchecked, carried=search.carried)
        more = {name: getattr(wanted, name) for name in (
            "number", "contact", "daily_from", "daily_to", "direction", "kind")
        } if isinstance(wanted, CallFilter) else {}
        if wanted.start and wanted.end and wanted.start.time() != time():  # one night
            more |= {"daily_from": wanted.start.time(), "daily_to": wanted.end.time()}
            return cls(tool=search.tool, first_day=wanted.start.date(),
                       last_day=wanted.end.date(), unchecked=search.unchecked,
                       carried=search.carried, **more)
        return cls(
            tool=search.tool, unchecked=search.unchecked, carried=search.carried,
            first_day=wanted.start and wanted.start.date(),
            last_day=wanted.end and (wanted.end - timedelta(days=1)).date(), **more)


class ModelInfo(_Model):
    id: str
    display_name: str
    name: str
    digest: str
    prompt_version: str
    config_version: str
    evaluated: bool  # False until the comparison test has chosen this model


class ModelChoice(_Model):
    id: str
    display_name: str
    tag: str
    installed: bool  # downloaded on this computer
    selected: bool
    evaluated: bool


class AssistantStatus(_Model):
    state: State
    model: ModelInfo | None
    models: list[ModelChoice] = []


class AssistantAnswer(_Model):
    question_id: UUID
    case_id: UUID
    outcome: AssistantOutcome
    understood: Understood | None
    answer: GroundedAnswer | None  # show ``summary`` and each claim's ``statement``
    result: QueryResult[Any] | None
    refusal: Reason | None
    notices: list[Reason]
    opens: View | None = None  # the screen that answers this, also after some refusals
    records: RecordAnswer | None = None  # from statements, sessions, forms or the whole case
    document: DocumentRequest | None = None  # what the request already says, for the form
    ocr_confidence: float | None = None  # percent; set if a source was read from a scan (FR-6.5)
    model: ModelInfo
    timing_ms: dict[str, int]


# ----- conversations ---------------------------------------------------------------

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class NewConversation(_Model):
    title: Title | None = None  # otherwise the first question becomes the title


class ConversationChange(_Model):
    title: Title | None = None
    archived: bool | None = None


class Conversation(_Model):
    id: UUID
    title: str
    created_at: datetime
    last_message_at: datetime | None
    message_count: int
    archived_at: datetime | None


class ConversationQuestion(Question):
    language: Language | None = None  # None: that of the question


class Message(_Model):
    id: UUID
    position: int
    question: str
    asked_at: datetime
    asked_by_name: str
    language: Language
    response: dict[str, Any]  # an AssistantAnswer exactly as it was given
    evidence_replaced: bool  # a file behind the answer was imported again since


class Rating(StrEnum):
    HELPFUL = "HELPFUL"
    INCORRECT = "INCORRECT"
    INCOMPLETE = "INCOMPLETE"
    NEEDS_REVIEW = "NEEDS_REVIEW"


class Feedback(_Model):
    message_id: UUID
    rating: Rating
    comment: Annotated[str, StringConstraints(
        strip_whitespace=True, min_length=1, max_length=1000)] | None = None
