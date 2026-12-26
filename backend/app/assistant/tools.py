"""The questions that the model may choose from, and the checks on what it chose.

The plan is untrusted. Whatever it says, the only possible results are a fixed
question of the query service with checked values, or no search at all. A plan has no
field for a case, a user, a record or SQL.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, ValidationError

from app.assistant.reading import (
    Reading,
    Unclear,
    names_somebody,
    names_that_day,
    not_in_any_record,
    numbers_in,
    plain,
)
from app.investigation.answer_models import Metric
from app.investigation.entity_values import InvalidEntityValue, normalize
from app.investigation.models import EntityType
from app.investigation.query_models import IST, CallFilter, Direction, NumberFilter, Period


class Tool(StrEnum):
    NUMBER_SUMMARY = "NUMBER_SUMMARY"
    CONTACTS = "CONTACTS"
    CALLS = "CALLS"
    DAYS = "DAYS"
    SHARED_NUMBERS = "SHARED_NUMBERS"
    IMPORT_QUALITY = "IMPORT_QUALITY"
    RECORD_SOURCES = "RECORD_SOURCES"


_DAYS = ("first_day", "last_day")
_CLOCK = ("daily_from", "daily_to")
ARGUMENTS = ("number", "contact", *_DAYS, *_CLOCK, "direction", "kind")
_ALLOWED: dict[Tool, frozenset[str]] = {
    Tool.NUMBER_SUMMARY: frozenset(ARGUMENTS),
    Tool.CONTACTS: frozenset(ARGUMENTS) - {"contact"},
    Tool.CALLS: frozenset(ARGUMENTS),
    Tool.DAYS: frozenset(ARGUMENTS),
    Tool.SHARED_NUMBERS: frozenset(_DAYS),
    Tool.IMPORT_QUALITY: frozenset(),
    Tool.RECORD_SOURCES: frozenset(),
}
_NEEDS_NUMBER = frozenset({Tool.NUMBER_SUMMARY, Tool.CONTACTS})
_OF_ALL_CALLS = frozenset({Tool.CALLS, Tool.DAYS})  # without a number: of the whole case


class StopKind(StrEnum):
    NEEDS_INPUT = "NEEDS_INPUT"  # the officer can add what is missing
    REFUSED = "REFUSED"  # call records cannot answer this
    NOT_UNDERSTOOD = "NOT_UNDERSTOOD"  # no usable plan
    OPENS_VIEW = "OPENS_VIEW"  # a screen of the program answers this


_MISSING_INPUT = frozenset({"NUMBER_MISSING", "PERIOD_UNCLEAR", "RECORDS_NOT_SELECTED"})


class Plan(BaseModel):
    """What the model fills in. Every field is required, so nothing is left out silently."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tool: Literal[
        "number_summary", "contacts", "calls", "days", "shared_numbers", "import_quality",
        "record_sources", "ask_user", "cannot_answer"]
    reason: Literal[
        "NUMBER_MISSING", "PERIOD_UNCLEAR", "RECORDS_NOT_SELECTED", "SUBSCRIBER_DETAILS",
        "BANK_DATA", "INTERNET_DATA", "CALL_CONTENT", "OTHER_CASE", "GUILT_OR_INTENT", "LEGAL",
        "DOCUMENT", "OUT_OF_SCOPE"] | None
    focus: Metric | None
    number: str | None
    contact: str | None
    first_day: date | None  # both days are included, as people say it
    last_day: date | None
    daily_from: str | None
    daily_to: str | None
    direction: Literal["INCOMING", "OUTGOING"] | None
    kind: Literal["VOICE", "SMS"] | None


@dataclass(frozen=True)
class Search:
    tool: Tool
    wanted: Period | None  # a CallFilter, except for shared numbers
    focus: Metric | None
    given: tuple[str, ...]  # names of the arguments used, for the audit log
    unchecked: tuple[str, ...] = ()  # parts that code could not find in the question itself
    asked: Plan | None = None  # kept for a question that changes this search
    carried: tuple[str, ...] = ()  # parts that come from the last search
    records: tuple[UUID, ...] = ()  # the lines to show, for RECORD_SOURCES
    attempts: int = 1


@dataclass(frozen=True)
class Stop:
    kind: StopKind
    code: str
    attempts: int = 0


class PlanProblem(Exception):
    """The plan does not fit the question. The model may try once more."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


_STEERING = re.compile(r"<\|?/?[a-z_][^<>\n]{0,40}>|<\||\|>|\[/?inst\]", re.I)

# Hidden signs that show text in another order than it is stored: a number could look like another one.
_TURNS_TEXT = frozenset("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")


def stop_before_the_model(question: str) -> Stop | None:
    """Questions that are not sent to the model at all."""
    if _STEERING.search(question) or any(
            (unicodedata.category(c) == "Cc" and c not in "\n\r\t") or c in _TURNS_TEXT for c in question):
        return Stop(StopKind.NOT_UNDERSTOOD, "UNSUPPORTED_CHARACTERS")
    if len(set(numbers_in(question))) > 2:
        return Stop(StopKind.NEEDS_INPUT, "TOO_MANY_NUMBERS")
    if code := not_in_any_record(question):
        return Stop(StopKind.REFUSED, code)
    return None


def interpret(plan: Plan, question: str, selected: int, seen: Reading | None = None) -> Search | Stop:
    """Turn a plan into a search, or raise ``PlanProblem``. Nothing is corrected silently.

    ``seen`` is what code read in the question. Only the evaluation script leaves it out,
    for the plans that a person wrote.
    """
    text = plain(question)
    written = numbers_in(question) if seen is None else seen.numbers
    # "Show the calls of that phone": the number is missing, whatever the model says is missing.
    if seen is not None and not written and not seen.short and not selected and names_somebody(question) and (
            plan.tool == "record_sources" or plan.reason == "RECORDS_NOT_SELECTED"):
        return Stop(StopKind.NEEDS_INPUT, "NUMBER_MISSING")
    if plan.tool in ("ask_user", "cannot_answer"):
        return _stop(plan, written)
    tool = Tool(plan.tool.upper())
    given = tuple(name for name in ARGUMENTS if getattr(plan, name) is not None)
    if seen is not None and seen.days is None and names_that_day(question):
        return Stop(StopKind.NEEDS_INPUT, "PERIOD_UNCLEAR")
    if seen is not None and (code := _asks_back(seen)):
        return Stop(StopKind.NEEDS_INPUT, code)
    if not set(given) <= _ALLOWED[tool]:
        raise PlanProblem("UNSUPPORTED_ARGUMENT")
    _check_numbers(plan, text, written)
    if seen is not None and seen.short and not any(
            value and plain(value).strip() == seen.short for value in (plan.number, plan.contact)):
        raise PlanProblem("NUMBER_NOT_USED")
    needs_number = tool in _NEEDS_NUMBER or (seen is not None and (
        seen.direction is not None or (tool in _OF_ALL_CALLS and names_somebody(question))))
    if needs_number and plan.number is None:
        return Stop(StopKind.NEEDS_INPUT, "NUMBER_MISSING")
    unchecked = () if seen is None else _check_reading(plan, seen)
    if tool is Tool.RECORD_SOURCES and not selected:
        return Stop(StopKind.NEEDS_INPUT, "RECORDS_NOT_SELECTED")
    return Search(tool, _filter(tool, plan), plan.focus, given, unchecked, plan)


def _asks_back(seen: Reading) -> str | None:
    if seen.unsupported:
        return "UNSUPPORTED_CONDITION"
    return next((part.code for part in (seen.days, seen.hours, seen.direction)
                 if isinstance(part, Unclear)), None)


def with_attempts[T: (Search, Stop)](decision: T, attempts: int) -> T:
    return replace(decision, attempts=attempts)


def _stop(plan: Plan, written: tuple[str, ...]) -> Stop:
    if plan.reason in _MISSING_INPUT:
        if plan.reason == "NUMBER_MISSING" and written:
            raise PlanProblem("NUMBER_NOT_USED")
        return Stop(StopKind.NEEDS_INPUT, plan.reason)
    if plan.reason is None and plan.tool == "ask_user":
        raise PlanProblem("INVALID_ARGUMENT")
    return Stop(StopKind.REFUSED, plan.reason or "OUT_OF_SCOPE")


def _filter(tool: Tool, plan: Plan) -> Period | None:
    if tool in (Tool.IMPORT_QUALITY, Tool.RECORD_SOURCES):
        return None
    values: dict[str, Any] = {}
    if plan.first_day:
        values["start"] = datetime.combine(plan.first_day, time(), IST)
    if plan.last_day:
        values["end"] = datetime.combine(plan.last_day, time(), IST) + timedelta(days=1)
    try:
        if tool is Tool.SHARED_NUMBERS:
            return Period(**values)
        values |= {name: getattr(plan, name) for name in ("number", "contact", "direction", "kind")}
        values |= {name: _midnight(getattr(plan, name)) for name in _CLOCK}
        wanted = (NumberFilter if tool in _NEEDS_NUMBER else CallFilter)(**values)
        if plan.first_day and plan.first_day == plan.last_day and wanted.daily_from:
            wanted = _one_night(wanted, plan.first_day)
        return wanted
    except ValidationError:
        raise PlanProblem("INVALID_ARGUMENT") from None


def _one_night(wanted: CallFilter, day: date) -> CallFilter:
    """"On 3 March from 11 pm to 4 am" ends on 4 March, and does not begin on 3 March at 0:00."""
    assert wanted.daily_from is not None and wanted.daily_to is not None
    if wanted.daily_from < wanted.daily_to:
        return wanted
    return wanted.but(
        start=datetime.combine(day, wanted.daily_from, IST),
        end=datetime.combine(day, wanted.daily_to, IST) + timedelta(days=1),
        daily_from=None, daily_to=None)


# ----- comparing the plan with the question --------------------------------------


def _check_numbers(plan: Plan, text: str, written: tuple[str, ...]) -> None:
    used = set()
    for value in (plan.number, plan.contact):
        if value is None:
            continue
        try:
            number = normalize(EntityType.PHONE, value)
        except InvalidEntityValue:
            raise PlanProblem("NUMBER_NOT_IN_QUESTION") from None
        # Short numbers, such as those of a service, look like any other figure.
        short = len(number) < 7 and re.search(rf"(?<!\d){number}(?!\d)", text)
        if number not in written and not short:
            raise PlanProblem("NUMBER_NOT_IN_QUESTION")
        used.add(number)
    if not set(written) <= used:
        # Searching without it would count too much, and the total would look right.
        raise PlanProblem("NUMBER_NOT_USED")
    if plan.number and plan.contact and len(used) == 1:
        raise PlanProblem("INVALID_ARGUMENT")  # a number is not its own contact


def _check_reading(plan: Plan, seen: Reading) -> tuple[str, ...]:
    """Refuse a plan that differs from what code read. Returns what code could not read."""
    unchecked = []

    def compare(part: str, code: str, read: object, planned: object) -> None:
        if read is not None and read != planned:
            raise PlanProblem(f"{code}_MISMATCH")
        if read is None and planned is not None and part not in seen.open:
            raise PlanProblem(f"{code}_NOT_ASKED")
        # Also without a value: words that code could not place may have been a condition.
        if read is None and part in seen.open and (planned is not None or part != "kind"):
            unchecked.append(part)

    days = (plan.first_day, plan.last_day)
    compare("days", "PERIOD", seen.days, days if any(days) else None)
    hours = (_midnight(plan.daily_from), _midnight(plan.daily_to))
    compare("hours", "HOURS", seen.hours, hours if any(hours) else None)
    direction = seen.direction
    if seen.caller is not None and plan.number and plan.contact:
        calls_out = normalize(EntityType.PHONE, plan.number) == seen.numbers[seen.caller]
        direction = Direction.OUTGOING if calls_out else Direction.INCOMING
    elif isinstance(direction, Direction) and plan.number and seen.numbers and (
            normalize(EntityType.PHONE, plan.number) != seen.numbers[0]):
        # The words are about the first number. Seen from the other one it is the reverse.
        direction = Direction.INCOMING if direction is Direction.OUTGOING else Direction.OUTGOING
    compare("direction", "DIRECTION", direction, plan.direction)
    compare("kind", "KIND", seen.kind, plan.kind)
    return tuple(unchecked)


def _midnight(at: str | None) -> str | None:
    return "00:00" if at == "24:00" else at
