"""Writes audit events. The database adds sequence, time, actor and hash chain.

An event is written in the same transaction as the change it describes, so
neither can exist without the other.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from enum import StrEnum
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb


class Outcome(StrEnum):
    SUCCESS = "SUCCESS"
    DENIED = "DENIED"
    FAILED = "FAILED"


# Metadata is limited to these keys, and to codes, counts and flags. Names,
# numbers, paths and descriptions do not fit, so case content cannot slip in.
_KEYS = frozenset(
    {"from_status", "to_status", "category", "file_type", "entity_type", "finding_type",
     "origin", "source_count", "link_count", "matches_original", "role", "minutes",
     "new_count", "unchanged_count", "changed_count", "missing_count", "unreadable_count",
     "read_count", "imported_count", "rejected_count", "duplicate_count", "warning_count",
     "failure_code", "parser_version", "replaced_earlier", "query_type", "result_count",
     "answer_outcome", "claim_count", "verified_count", "invalid_citation_count",
     "refusal_code", "attempts", "duration_ms", "selected_count", "has_number", "has_contact",
     "has_period", "has_daily_times", "has_direction", "has_kind", "model_digest",
     "prompt_version", "config_version", "question_id", "evidence_ids",
     "archived", "rating", "document_kind", "version", "engine", "page_count", "failed_count",
     "confidence", "min_confidence"}
)
_CODE = re.compile(r"[A-Z][A-Z0-9_]{0,49}")
MAX_EVIDENCE_IDS = 20  # the event itself has room for 2000 characters
Value = str | int | bool | UUID | Iterable[UUID]

# Set while the assistant answers one question. Every event written meanwhile carries it, so
# the question, its search and its check can be found together.
_question: ContextVar[UUID | None] = ContextVar("question", default=None)
_DIGEST = re.compile(r"[0-9a-f]{64}")  # names the exact model; only for ``model_digest``


@contextmanager
def part_of_question(question_id: UUID) -> Iterator[None]:
    token = _question.set(question_id)
    try:
        yield
    finally:
        _question.reset(token)


def _checked(key: str, value: Value) -> str | int | bool | list[str]:
    """Only codes, counts, flags and our own ids. Everything else is refused."""
    if key == "evidence_ids" and not isinstance(value, str | int | UUID):
        ids = sorted(set(value), key=str)
        if all(isinstance(one, UUID) for one in ids):
            return [str(one) for one in ids[:MAX_EVIDENCE_IDS]]
    elif key == "question_id" and isinstance(value, UUID):
        return str(value)
    elif key in _KEYS - {"evidence_ids", "question_id"}:
        if isinstance(value, int):
            return value
        if isinstance(value, str) and (
                _DIGEST if key == "model_digest" else _CODE).fullmatch(value):
            return value
    raise ValueError(f"audit metadata is not allowed: {key}")


def record(
    connection: psycopg.Connection,
    *,
    computer_name: str,
    action: str,
    outcome: Outcome = Outcome.SUCCESS,
    case_id: UUID | None = None,
    target_type: str | None = None,
    target_id: UUID | None = None,
    metadata: Mapping[str, Value] | None = None,
) -> None:
    values = {key: _checked(key, value) for key, value in (metadata or {}).items()}
    if (question := _question.get()) and target_type != "question":
        values["question_id"] = str(question)
    connection.execute(
        "INSERT INTO app.audit_events (computer_name, action, outcome, case_id, target_type, "
        "target_id, metadata) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (computer_name, action, outcome, case_id, target_type, target_id, Jsonb(values)),
    )
