"""Questions in ordinary language, answered by the local model and checked by code."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter

from app.assistant.models import (
    AssistantAnswer,
    AssistantStatus,
    Conversation,
    ConversationChange,
    ConversationQuestion,
    Feedback,
    Message,
    NewConversation,
    Question,
)
from app.routes.dependencies import Investigator, ServicesDep, TokenDep, WatchingInvestigator

router = APIRouter()


@router.get("/assistant/status")
def status(_user: WatchingInvestigator, services: ServicesDep) -> AssistantStatus:
    return services.assistant.status()


@router.post("/assistant/prepare", status_code=202)
def prepare(_user: Investigator, services: ServicesDep) -> None:
    """Loads the model in the background. Call it when the chat opens."""
    services.assistant.prepare()


@router.post("/cases/{case_id}/assistant/cancel", status_code=204)
def cancel(case_id: UUID, user: Investigator, services: ServicesDep) -> None:
    services.assistant.cancel(user.user_id, case_id)


@router.post("/cases/{case_id}/assistant/questions")
def ask(
    case_id: UUID, body: Question, user: Investigator, services: ServicesDep, token: TokenDep
) -> AssistantAnswer:
    return services.assistant.ask(
        user.user_id, case_id, body.question, body.selected_record_ids,
        lambda: services.auth.resolve(token, counts_as_activity=False))[0]


@router.get("/cases/{case_id}/conversations")
def list_conversations(
    case_id: UUID, user: Investigator, services: ServicesDep, archived: bool = False
) -> list[Conversation]:
    return services.assistant.list_conversations(user.user_id, case_id, archived)


@router.post("/cases/{case_id}/conversations", status_code=201)
def start_conversation(
    case_id: UUID, body: NewConversation, user: Investigator, services: ServicesDep
) -> Conversation:
    return services.assistant.start_conversation(user.user_id, case_id, body.title)


@router.patch("/cases/{case_id}/conversations/{conversation_id}")
def change_conversation(
    case_id: UUID, conversation_id: UUID, body: ConversationChange, user: Investigator,
    services: ServicesDep,
) -> Conversation:
    return services.assistant.change_conversation(user.user_id, case_id, conversation_id, body)


@router.get("/cases/{case_id}/conversations/{conversation_id}/messages")
def list_messages(
    case_id: UUID, conversation_id: UUID, user: Investigator, services: ServicesDep
) -> list[Message]:
    return services.assistant.list_messages(user.user_id, case_id, conversation_id)


@router.post("/cases/{case_id}/conversations/{conversation_id}/questions", status_code=201)
def ask_in_conversation(
    case_id: UUID, conversation_id: UUID, body: ConversationQuestion, user: Investigator,
    services: ServicesDep, token: TokenDep,
) -> Message:
    _answer, message = services.assistant.ask(
        user.user_id, case_id, body.question, body.selected_record_ids,
        lambda: services.auth.resolve(token, counts_as_activity=False),
        conversation_id, body.language)
    assert message is not None
    return message


@router.post("/cases/{case_id}/feedback", status_code=204)
def give_feedback(
    case_id: UUID, body: Feedback, user: Investigator, services: ServicesDep
) -> None:
    services.assistant.give_feedback(user.user_id, case_id, body)
