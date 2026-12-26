"""SQL for conversations. Every function needs a CaseContext, as in ``repositories``."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

import psycopg
from psycopg.rows import class_row
from psycopg.types.json import Jsonb

from app.assistant.follow_up import Language, Previous
from app.assistant.models import (
    AssistantAnswer,
    Conversation,
    ConversationChange,
    Feedback,
    Message,
)
from app.assistant.records import Request, for_reader
from app.assistant.tools import Search, Stop
from app.investigation.access import CaseContext, accessible_case_ids

Connection = psycopg.Connection
UNTITLED = "New conversation"  # replaced by the first question
_TITLE = 80
_MAX_CITED = 20  # as many lines as the officer may select on screen

_CONVERSATION = """
    SELECT c.id, c.title, c.created_at, c.archived_at,
        (SELECT max(m.asked_at) FROM app.messages m WHERE m.conversation_id = c.id)
            AS last_message_at,
        (SELECT count(*) FROM app.messages m WHERE m.conversation_id = c.id) AS message_count
    FROM app.conversations c WHERE c.case_id = %s"""
_MESSAGE = """
    SELECT m.id, m.position, m.question, m.asked_at, m.language, m.response,
        coalesce(p.display_name, '') AS asked_by_name,
        EXISTS (SELECT FROM app.import_runs r WHERE r.case_id = m.case_id
                AND r.id = ANY (m.run_ids) AND r.superseded_by IS NOT NULL) AS evidence_replaced
    FROM app.messages m LEFT JOIN app.users p ON p.id = m.asked_by
    WHERE m.case_id = %s"""


def add_conversation(db: Connection, case: CaseContext, title: str) -> Conversation:
    row = db.execute(
        "INSERT INTO app.conversations (case_id, created_by, title) VALUES (%s, %s, %s) "
        "RETURNING id", (case.case_id, case.user_id, title)).fetchone()
    assert row is not None
    new = get_conversation(db, case, row[0])
    assert new is not None
    return new


def get_conversation(
    db: Connection, case: CaseContext, conversation: UUID
) -> Conversation | None:
    with db.cursor(row_factory=class_row(Conversation)) as cursor:
        return cursor.execute(
            f"{_CONVERSATION} AND c.id = %s", (case.case_id, conversation)).fetchone()


def list_conversations(
    db: Connection, case: CaseContext, archived: bool
) -> list[Conversation]:
    with db.cursor(row_factory=class_row(Conversation)) as cursor:
        return cursor.execute(
            f"{_CONVERSATION} AND (c.archived_at IS NOT NULL) = %s "
            "ORDER BY coalesce((SELECT max(m.asked_at) FROM app.messages m "
            "WHERE m.conversation_id = c.id), c.created_at) DESC, c.id DESC LIMIT 500",
            (case.case_id, archived)).fetchall()


def change_conversation(
    db: Connection, case: CaseContext, conversation: UUID, change: ConversationChange
) -> Conversation | None:
    db.execute(
        "UPDATE app.conversations SET title = coalesce(%(title)s, title), archived_at = CASE "
        "WHEN %(archived)s::boolean IS NULL THEN archived_at "
        "WHEN %(archived)s THEN coalesce(archived_at, now()) END "
        "WHERE case_id = %(case)s AND id = %(id)s",
        {"title": change.title, "archived": change.archived, "case": case.case_id,
         "id": conversation})
    return get_conversation(db, case, conversation)


def last_search(db: Connection, case: CaseContext, conversation: UUID) -> Previous | None:
    """The last question of this conversation that led to a search."""
    row = db.execute(
        "SELECT search, response FROM app.messages WHERE case_id = %s AND conversation_id = %s "
        "AND search IS NOT NULL ORDER BY position DESC LIMIT 1",
        (case.case_id, conversation)).fetchone()
    if row is None:
        return None
    cited = (citation["source"] for claim in (row[1].get("answer") or {}).get("claims", ())
             for citation in claim["citations"] if citation["source"])
    records = dict.fromkeys(UUID(source["record_id"]) for source in cited)
    return Previous(row[0], tuple(records)[:_MAX_CITED])


def add_message(
    db: Connection, case: CaseContext, conversation: UUID, question: str, language: Language,
    decision: Search | Stop | Request, answer: AssistantAnswer,
) -> Message:
    # Two questions at once would otherwise get the same position.
    db.execute("SELECT FROM app.conversations WHERE case_id = %s AND id = %s FOR UPDATE",
               (case.case_id, conversation))
    asked = decision.asked if isinstance(decision, Search) else None
    search = (asked.model_dump(mode="json") if asked is not None
              else decision.stored() if isinstance(decision, Request) else None)
    runs = [source.run_id for source in answer.result.evidence_sources] if answer.result else []
    if answer.records:
        runs = list({r.run_id for line in answer.records.lines for r in line.sources})
    row = db.execute(
        "INSERT INTO app.messages (case_id, conversation_id, position, question_id, asked_by, "
        "question, language, search, response, run_ids) "
        "SELECT %s, %s, 1 + coalesce(max(position), 0), %s, %s, %s, %s, %s, %s, %s "
        "FROM app.messages WHERE conversation_id = %s RETURNING id",
        (case.case_id, conversation, answer.question_id, case.user_id, question, language,
         None if search is None else Jsonb(search),
         Jsonb(answer.model_dump(mode="json")), runs, conversation)).fetchone()
    assert row is not None
    db.execute("UPDATE app.conversations SET title = %s, archived_at = NULL "
               "WHERE case_id = %s AND id = %s AND title = %s",
               (question[:_TITLE], case.case_id, conversation, UNTITLED))
    with db.cursor(row_factory=class_row(Message)) as cursor:
        new = cursor.execute(f"{_MESSAGE} AND m.id = %s", (case.case_id, row[0])).fetchone()
    assert new is not None
    return new


def list_messages(db: Connection, case: CaseContext, conversation: UUID) -> list[Message]:
    with db.cursor(row_factory=class_row(Message)) as cursor:
        messages = cursor.execute(
            f"{_MESSAGE} AND m.conversation_id = %s ORDER BY m.position LIMIT 1000",
            (case.case_id, conversation)).fetchall()
    own = {row[0] for row in db.execute(
        "SELECT id FROM app.messages WHERE case_id = %s AND conversation_id = %s AND asked_by = %s",
        (case.case_id, conversation, case.user_id))}
    may_open = set(accessible_case_ids(db, case.user_id))
    return [message if not message.response.get("records") else message.model_copy(update={
        "response": {**message.response, "records": for_reader(
            message.response["records"], case.case_id, may_open, message.id in own)}})
        for message in messages]


def earlier_questions(
    db: Connection, case: CaseContext, words: str | None, limit: int
) -> tuple[list[tuple[datetime, str, str]], int]:
    """What this officer asked in any conversation of this case, newest first (FR-11.2)."""
    rows = db.execute(
        "SELECT m.asked_at, m.question, m.response ->> 'outcome', count(*) OVER () "
        "FROM app.messages m WHERE m.case_id = %s AND m.asked_by = %s "
        "AND (%s::text IS NULL OR regexp_replace(m.question, '\\D', '', 'g') LIKE %s) "
        "ORDER BY m.asked_at DESC, m.id DESC LIMIT %s",
        (case.case_id, case.user_id, words, f"%{words}%", limit)).fetchall()
    return [(at, question, outcome) for at, question, outcome, _ in rows], rows[0][3] if rows else 0


def add_feedback(db: Connection, case: CaseContext, feedback: Feedback) -> bool:
    return db.execute(
        "INSERT INTO app.message_feedback (case_id, message_id, given_by, rating, comment) "
        "SELECT %s, id, %s, %s, %s FROM app.messages WHERE case_id = %s AND id = %s RETURNING id",
        (case.case_id, case.user_id, feedback.rating, feedback.comment, case.case_id,
         feedback.message_id)).fetchone() is not None
