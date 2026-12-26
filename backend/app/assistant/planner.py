"""Asks the model which question of the query service fits, and checks its choice.

The model sees the question, today's date, the period that the imported calls cover
and how many records are selected. It never sees anything out of the evidence, so
text in a file cannot influence what is searched.
"""

from __future__ import annotations

import json
from dataclasses import replace
from collections.abc import Callable
from datetime import date
from typing import Any

from pydantic import ValidationError

from app.assistant.follow_up import Kept, NotKept, Previous, WhichNumber, keep
from app.assistant.model_client import BadOutput, Message, OllamaClient
from app.assistant.reading import (
    Covered,
    Reading,
    about_two_numbers,
    asks_how_many,
    asks_whose,
    asks_with_whom,
    read,
    speaks_of_sms,
)
from app.assistant.tools import (
    Plan,
    PlanProblem,
    Search,
    Stop,
    StopKind,
    Tool,
    interpret,
    stop_before_the_model,
    with_attempts,
)
from app.investigation.answer_models import Metric
from app.investigation.entity_values import InvalidEntityValue, normalize
from app.investigation.models import EntityType
from app.investigation.query_models import IST, Direction

PROMPT_VERSION = "P4"  # raise this with every change to the text or the examples
MAX_ATTEMPTS = 2
WARM_UP_LIMIT = 60.0  # seconds
SCHEMA: dict[str, Any] = Plan.model_json_schema()

_INSTRUCTIONS = """\
You choose one search for a police officer's question about the telephone call records of one \
case. You never answer the question. Reply only with JSON.

tool:
- number_summary: how many calls one number had, how long in total, when its first or last call was; \
with contact: the same between two numbers
- contacts: whom one number was in contact with, most calls first
- calls: a list of single calls, also with time, duration or tower
- days: calls per day, busiest day
- shared_numbers: numbers found in more than one file
- import_quality: how complete the imported files are, rejected lines
- record_sources: the original lines of the records selected on screen
- ask_user: needed information is missing; give the reason
- cannot_answer: call records cannot answer it; give the reason

reason for cannot_answer: SUBSCRIBER_DETAILS name or address of an owner, \
BANK_DATA money, payments, accounts, \
INTERNET_DATA websites, internet use, IP addresses, CALL_CONTENT what was said, \
OTHER_CASE only if another case is named, GUILT_OR_INTENT who did it or why, LEGAL sections of law, \
DOCUMENT writing a letter or notice, OUT_OF_SCOPE anything else.
reason for ask_user: NUMBER_MISSING, PERIOD_UNCLEAR, RECORDS_NOT_SELECTED.
focus: the one value that is asked for, if any. CALLS how many, FIRST_CALL_AT or LAST_CALL_AT \
when, TOP_CONTACT with whom most, BUSIEST_DAY which day.
Questions can be in Tamil, in Tamil written with English letters, or mixed.
number, contact: copy them exactly from the question.
first_day, last_day: YYYY-MM-DD, both included; one day has the same date twice.
daily_from, daily_to: HH:MM, only for a time of day.
Use null for everything that the question does not say.

"""
# Only for questions that mention SMS: in the instructions for all, it changed other answers.
_ABOUT_SMS = (
    "\n\n(Here an SMS or text message counts as a call with kind SMS. Choose the tool as for calls. "
    "For calls and SMS together, kind is null. The records do not hold what was written in an SMS, "
    "or whether it arrived.)")
# The only search that states this value.
_STATED_BY = {
    Metric.FIRST_CALL_AT: Tool.NUMBER_SUMMARY, Metric.LAST_CALL_AT: Tool.NUMBER_SUMMARY,
    Metric.TOP_CONTACT: Tool.CONTACTS, Metric.BUSIEST_DAY: Tool.DAYS,
}
_PARTS_OF_A_TOTAL = {Metric.CALLS, Metric.INCOMING, Metric.OUTGOING, Metric.VOICE, Metric.SMS}
_OF_CALLS = {Tool.NUMBER_SUMMARY, Tool.CONTACTS, Tool.CALLS, Tool.DAYS}
_FIELDS = tuple(Plan.model_fields)


def _example(**fields: str) -> str:
    return json.dumps({name: fields.get(name) for name in _FIELDS})


_EXAMPLES = (
    ("How often did +919876500001 and +919876500002 speak in February 2026?", _example(
        tool="number_summary", focus="CALLS", number="+919876500001", contact="+919876500002",
        first_day="2026-02-01", last_day="2026-02-28")),
    ("Show incoming calls of 98765 00001 after 10 pm until 6 am", _example(
        tool="calls", number="98765 00001", daily_from="22:00", daily_to="06:00",
        direction="INCOMING")),
    ("Whose SIM card is 9876500003?", _example(
        tool="cannot_answer", reason="SUBSCRIBER_DETAILS")),
    ("When was she most active?", _example(tool="ask_user", reason="NUMBER_MISSING")),
)
_REPAIR = {
    "INVALID_PLAN": "It was not the required JSON.",
    "INVALID_ARGUMENT": "A date, time or direction was not valid, or a reason was missing.",
    "UNSUPPORTED_ARGUMENT": "It filled in a field that this tool does not use.",
    "NUMBER_NOT_IN_QUESTION": "It used a number that is not in the question.",
    "NUMBER_NOT_USED": "It left out a number that is in the question.",
    "PERIOD_MISMATCH": "Its days are not the days in the question.",
    "PERIOD_NOT_ASKED": "It filled in days that the question does not mention.",
    "HOURS_MISMATCH": "Its times of day are not those in the question.",
    "HOURS_NOT_ASKED": "It filled in times of day that the question does not mention.",
    "DIRECTION_MISMATCH": "Its direction is not the one in the question.",
    "DIRECTION_NOT_ASKED": "It filled in a direction that the question does not mention.",
    "KIND_MISMATCH": "Its kind is not the one in the question.",
    "KIND_NOT_ASKED": "It filled in a kind that the question does not mention.",
}


def messages_for(
    question: str, today: date, covered: Covered, selected: int, problem: str | None = None,
    seen: Reading | None = None,
) -> list[Message]:
    first, last = (at.astimezone(IST).date().isoformat() if at else None for at in covered)
    facts = f"Today is {today.isoformat()}. " + (
        f"The imported calls are from {first} to {last}. " if first else "")
    messages = [{"role": "system", "content": (
        f"{_INSTRUCTIONS}{facts}Records selected on screen: {selected}.")}]
    for asked, answer in _EXAMPLES:
        messages += [{"role": "user", "content": asked}, {"role": "assistant", "content": answer}]
    if known := _known(seen):
        question += f"\n\n(Already read in the question: {known}. Copy these if you search.)"
    if seen is not None and speaks_of_sms(seen):
        question += _ABOUT_SMS
    if problem:
        question += f"\n\n(Your last reply was refused. {_REPAIR[problem]} Correct it.)"
    return [*messages, {"role": "user", "content": question}]


def warm_up(client: OllamaClient) -> None:
    """Makes the model read the fixed instructions once, with a question that is made up."""
    client.complete(messages_for("List calls", date.today(), (None, None), 0), SCHEMA, WARM_UP_LIMIT)


def _known(seen: Reading | None) -> str:
    """Values that code found in the question. They never come from the evidence."""
    if seen is None:
        return ""
    parts: dict[str, object] = {}
    if isinstance(seen.days, tuple):
        parts |= dict(zip(("first_day", "last_day"), seen.days, strict=True))
    if isinstance(seen.hours, tuple):
        parts |= dict(zip(("daily_from", "daily_to"), seen.hours, strict=True))
    parts |= {"direction": seen.direction if isinstance(seen.direction, Direction) else None,
              "kind": seen.kind}
    if seen.caller is None:
        parts |= dict(zip(("number", "contact"), seen.numbers, strict=False))
    if seen.caller is not None:
        parts |= {"number": seen.numbers[seen.caller], "contact": seen.numbers[1 - seen.caller],
                  "direction": Direction.OUTGOING}
    return ", ".join(f"{name} {value}" for name, value in parts.items() if value is not None)


class Planner:
    def __init__(self, complete: Callable[[list[Message], dict[str, Any]], str]) -> None:
        self._complete = complete

    def decide(
        self, question: str, today: date, covered: Covered, selected: int,
        previous: Previous | None = None,
    ) -> Search | Stop:
        """A checked search, or why there is none. Failures of the runtime are raised."""
        if stop := stop_before_the_model(question):
            return stop
        if asks_whose(question):
            return Stop(StopKind.REFUSED, "SUBSCRIBER_DETAILS")
        problem = None
        seen = read(question, today, covered)
        kept = None
        if previous is not None:
            try:
                kept = keep(question, seen, previous)
            except WhichNumber:
                return Stop(StopKind.NEEDS_INPUT, "WHICH_NUMBER")
            except NotKept as exc:
                return Stop(StopKind.NEEDS_INPUT, exc.code)
        if kept and kept.original_lines:
            if not previous.record_ids:  # type: ignore[union-attr]
                return Stop(StopKind.NEEDS_INPUT, "RECORDS_NOT_SELECTED")
            return Search(Tool.RECORD_SOURCES, None, None, (), records=previous.record_ids)  # type: ignore[union-attr]
        if kept:
            seen = kept.seen
        elif not seen.numbers and asks_with_whom(question):
            return Stop(StopKind.NEEDS_INPUT, "NUMBER_MISSING")
        if kept and kept.tool:
            return self._changed(kept, previous, question, selected)  # type: ignore[arg-type]
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                plan = Plan.model_validate_json(self._complete(
                    messages_for(question, today, covered, selected, problem, seen), SCHEMA))
                plan = _caller_first(_total(_of_both(plan, question), question), seen)
                found = with_attempts(interpret(plan, question, selected, seen), attempt)
                found = _agreeing(found, plan, question, selected, seen, attempt)
                return _naming(found, kept)
            except (ValidationError, BadOutput):
                problem = "INVALID_PLAN"
            except PlanProblem as exc:
                problem = exc.code
        assert problem is not None
        return Stop(StopKind.NOT_UNDERSTOOD, problem, MAX_ATTEMPTS)

    @staticmethod
    def _changed(kept: Kept, previous: Previous, question: str, selected: int) -> Search | Stop:
        """The last search with other filters. Nothing is left for the model to decide."""
        seen = kept.seen
        days = seen.days if isinstance(seen.days, tuple) else (None, None)
        hours = seen.hours if isinstance(seen.hours, tuple) else (None, None)
        numbers = (*seen.numbers, None, None)
        direction = seen.direction if isinstance(seen.direction, Direction) else None
        if seen.caller is not None:
            direction = Direction.OUTGOING if seen.caller == 0 else Direction.INCOMING
        plan = Plan.model_validate({
            **dict.fromkeys(_FIELDS), "tool": kept.tool, "focus": previous.asked.get("focus"),
            "number": numbers[0], "contact": numbers[1], "first_day": days[0], "last_day": days[1],
            "daily_from": hours[0], "daily_to": hours[1], "direction": direction,
            "kind": seen.kind})
        try:
            return _naming(interpret(plan, question, selected, seen), kept)
        except PlanProblem as exc:
            return Stop(StopKind.NOT_UNDERSTOOD, exc.code)


def _of_both(plan: Plan, question: str) -> Plan:
    """"Contacts" with two numbers does not exist. Between two numbers, the summary answers it.

    Seen with all three models. They write the same plan for the common contacts of two
    numbers, which no search finds, so the words of the question decide and not the plan.
    """
    if plan.tool != "contacts" or not (plan.number and plan.contact) or not about_two_numbers(question):
        return plan
    focus = None if plan.focus is Metric.TOP_CONTACT else plan.focus
    return plan.model_copy(update={"tool": "number_summary", "focus": focus})


def _total(plan: Plan, question: str) -> Plan:
    """"How many calls" is one number. The models list calls or days instead.

    Every condition of the plan stays and is checked as before. Without a number there is no
    summary; the list of calls states the total then, but the list of days does not.
    """
    if plan.tool not in ("calls", "days") or not asks_how_many(question):
        return plan
    focus = plan.focus if plan.focus in _PARTS_OF_A_TOTAL else Metric.CALLS
    return plan.model_copy(update={"tool": "number_summary" if plan.number else "calls", "focus": focus})


def _caller_first(plan: Plan, seen: Reading) -> Plan:
    """The two numbers of the question, exchanged by the model, in the roles that code read.

    The model is told "direction OUTGOING, number <caller>, contact <the other>". Some copy
    the direction, but write the numbers in the order of the question. No number is replaced
    by another one: both must be there already, and any other fault is refused as before.
    """
    if seen.caller is None or plan.direction != Direction.OUTGOING or not (plan.number and plan.contact):
        return plan
    caller, called = seen.numbers[seen.caller], seen.numbers[1 - seen.caller]
    try:
        given = [normalize(EntityType.PHONE, value) for value in (plan.number, plan.contact)]
    except InvalidEntityValue:
        return plan
    if caller == called or given != [called, caller]:
        return plan
    return plan.model_copy(update={"number": caller, "contact": called})


def _agreeing(
    found: Search | Stop, plan: Plan, question: str, selected: int, seen: Reading | None, attempt: int,
) -> Search | Stop:
    """If the plan names a value that only another search states, use that search.

    Seen with all three models: a list of calls for "when was the last call". Every condition
    must fit the other search too; otherwise the plan stays as it is.
    """
    other = _STATED_BY.get(found.focus) if isinstance(found, Search) and found.focus else None
    if other is None or other is found.tool or found.tool not in _OF_CALLS:  # type: ignore[union-attr]
        return found
    try:
        better = interpret(plan.model_copy(update={"tool": other.value.lower()}), question, selected, seen)
    except PlanProblem:
        return found
    return with_attempts(better, attempt) if isinstance(better, Search) else found


def _naming(found: Search | Stop, kept: Kept | None) -> Search | Stop:
    if kept and isinstance(found, Search):
        return replace(found, carried=kept.carried)
    return found
