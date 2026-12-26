"""Turns a query result into claims with citations, which T10 then checks.

Code does this, not the model: a value or a citation cannot be invented here.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from typing import Any
from uuid import UUID

from app.assistant.tools import Search, Tool
from app.investigation.answer_models import (
    MAX_CITATIONS,
    CalculatedClaim,
    CallFacts,
    Citation,
    ClaimKind,
    Metric,
    ObservedClaim,
    cite,
)
from app.investigation.query_models import (
    Call,
    CallFilter,
    Direction,
    Kind,
    NumberFilter,
    NumberSummary,
    QueryResult,
    RecordSource,
)
from app.investigation.query_service import QueryService

Claim = ObservedClaim | CalculatedClaim
SHOWN_CALLS = 10
SHOWN_ITEMS = 5  # contacts, days or shared numbers
_TEXT = "Taken from the imported call records."  # never shown; T10 writes the statement, or names the measure

_ALWAYS = (Metric.CALLS, Metric.INCOMING, Metric.OUTGOING, Metric.TOTAL_DURATION_SECONDS,
           Metric.FIRST_CALL_AT, Metric.LAST_CALL_AT)
_OF_A_NUMBER = frozenset(Metric) - {Metric.TOP_CONTACT, Metric.BUSIEST_DAY}
_PART: dict[Metric, dict[str, Any]] = {
    Metric.INCOMING: {"direction": Direction.INCOMING},
    Metric.OUTGOING: {"direction": Direction.OUTGOING},
    Metric.VOICE: {"kind": Kind.VOICE},
    Metric.SMS: {"kind": Kind.SMS},
}


def shown(tool: Tool) -> int:
    """How many results get their own statement."""
    return {Tool.CALLS: SHOWN_CALLS, Tool.CONTACTS: SHOWN_ITEMS, Tool.DAYS: SHOWN_ITEMS,
            Tool.SHARED_NUMBERS: SHOWN_ITEMS}.get(tool, 1_000_000)


class FactBuilder:
    """Every query runs as this officer, for this case."""

    def __init__(self, queries: QueryService, user_id: UUID, case_id: UUID) -> None:
        self._queries = queries
        self._user_id = user_id
        self._case_id = case_id

    def claims(self, search: Search, result: QueryResult[Any]) -> list[Claim]:
        match search.tool:
            case Tool.IMPORT_QUALITY:
                return []  # T10 has no such claim; the result itself is shown
            case Tool.RECORD_SOURCES:
                return [_original(result, line) for line in result.results]
            case Tool.SHARED_NUMBERS:
                return [self._shared(search, item) for item in result.results[:SHOWN_ITEMS]]
        wanted = search.wanted
        assert isinstance(wanted, CallFilter)
        if result.call_count == 0:
            # T10 decides whether the data reaches far enough to say "none".
            return [_total(Metric.CALLS, 0, wanted, [])]
        match search.tool:
            case Tool.NUMBER_SUMMARY:
                return self._summary(search, wanted, result)
            case Tool.CONTACTS:
                return self._contacts(search, wanted, result)
            case Tool.DAYS:
                return self._days(search, wanted, result)
            case _:
                return [
                    _total(Metric.CALLS, result.call_count or 0, wanted, cite(result)),
                    *(_observed(result, call) for call in result.results[:SHOWN_CALLS])]

    def _summary(
        self, search: Search, wanted: CallFilter, result: QueryResult[NumberSummary]
    ) -> list[Claim]:
        [summary] = result.results
        page = self._calls(wanted)
        focus = search.focus if search.focus in _OF_A_NUMBER else None
        # A part of a part, such as the outgoing among the incoming calls, says nothing.
        skipped: set[Metric] = set()
        if wanted.direction:
            skipped |= {Metric.INCOMING, Metric.OUTGOING}
        if wanted.kind:
            skipped |= {Metric.VOICE, Metric.SMS}
        if wanted.contact:
            skipped.add(Metric.CONTACTS)
        claims: list[Claim] = []
        for metric in dict.fromkeys((focus, *_ALWAYS)):
            if metric is None or metric in skipped:
                continue
            if metric in (Metric.FIRST_CALL_AT, Metric.LAST_CALL_AT):
                first = metric is Metric.FIRST_CALL_AT
                call = summary.first_call if first else summary.last_call
                assert call is not None
                claims += [_total(metric, call.started_at.isoformat(), wanted,
                                  cite(result, [call])), _observed(result, call)]
                continue
            value = (len(result.evidence_sources) if metric is Metric.FILES
                     else getattr(summary, metric.value.lower()))
            claims.append(_total(metric, value, wanted,
                                 self._part(page, wanted, _PART.get(metric, {})) if value else []))
        return claims

    def _part(
        self, page: QueryResult[Call], wanted: CallFilter, part: dict[str, Any]
    ) -> list[Citation]:
        """Lines behind one part of the calls, such as the incoming ones."""
        if part and page.has_more:
            return cite(self._calls(wanted.but(**part)))
        return cite(page, [call for call in page.results
                           if all(getattr(call, name) == value for name, value in part.items())])

    def _contacts(
        self, search: Search, wanted: CallFilter, result: QueryResult[Any]
    ) -> list[Claim]:
        claims: list[Claim] = []
        for item in result.results[:SHOWN_ITEMS]:
            lines = cite(self._calls(item.supporting_filter))
            if not claims and search.focus is Metric.TOP_CONTACT:
                claims.append(_total(Metric.TOP_CONTACT, item.contact, wanted, lines))
            claims.append(_total(Metric.CALLS, item.calls, item.supporting_filter, lines))
        if search.focus is Metric.CONTACTS:
            [summary] = self._queries.number_summary(
                self._user_id, self._case_id, NumberFilter(**wanted.model_dump())).results
            claims.insert(0, _total(
                Metric.CONTACTS, summary.contacts, wanted, cite(self._calls(wanted))))
        return claims

    def _days(self, search: Search, wanted: CallFilter, result: QueryResult[Any]) -> list[Claim]:
        claims: list[Claim] = [
            _total(Metric.ACTIVE_DAYS, result.result_count, wanted, cite(self._calls(wanted)))]
        for item in result.results[:SHOWN_ITEMS]:
            lines = cite(self._calls(item.supporting_filter))
            if len(claims) == 1 and search.focus is Metric.BUSIEST_DAY:
                claims.insert(0, _total(Metric.BUSIEST_DAY, item.day.isoformat(), wanted, lines))
            claims.append(_total(Metric.CALLS, item.calls, item.supporting_filter, lines))
        return claims

    def _shared(self, search: Search, item: Any) -> Claim:
        period = search.wanted.model_dump() if search.wanted else {}
        wanted = CallFilter(number=item.number, **period)
        page = self._calls(wanted)
        lines = cite(page)
        # Every file must be cited, also one whose calls are not among the first.
        seen = {line.run_id for line in lines}
        others = [self._calls(file.supporting_filter, 1) for file in item.files
                  if file.run_id not in seen]
        more = [line for other in others for line in cite(other)][: MAX_CITATIONS // 2]
        return _total(Metric.FILES, item.file_count, wanted,
                      [*more, *lines[: MAX_CITATIONS - len(more)]])

    def _calls(self, wanted: CallFilter, limit: int = MAX_CITATIONS) -> QueryResult[Call]:
        plain = CallFilter(**wanted.model_dump())
        return self._queries.calls(self._user_id, self._case_id, plain, limit=limit)


def _total(
    metric: Metric, value: int | str, wanted: CallFilter, lines: Iterable[Citation]
) -> CalculatedClaim:
    return CalculatedClaim(
        kind=ClaimKind.CALCULATED_SUMMARY, text=_TEXT, metric=metric, value=value,
        filter=CallFilter(**wanted.model_dump()), citations=list(lines)[:MAX_CITATIONS])


def _observed(result: QueryResult[Any], call: Call) -> ObservedClaim:
    return ObservedClaim(
        kind=ClaimKind.OBSERVED_FACT, text=_TEXT, facts=_facts(call),
        citations=cite(result, [call])[:MAX_CITATIONS])


def _original(result: QueryResult[Any], line: RecordSource) -> ObservedClaim:
    [citation] = [c for c in cite(result) if c.record_id == line.record_id]
    return ObservedClaim(
        kind=ClaimKind.OBSERVED_FACT, text=_TEXT, citations=[citation],
        facts=_facts(line, "cell_id"))


def _facts(source: Call | RecordSource, *more: str) -> CallFacts:
    names = ("calling_number", "called_number", "started_at", "duration_seconds", *more)
    values: dict[str, int | str | date] = {
        name: value for name in names if (value := getattr(source, name)) not in (None, "")}
    return CallFacts.model_validate(values)
