"""SQL for questions about calls. Fixed text; every value is a bound parameter.

**What counts as one call.** Two files may hold the same call, for example the
records of both parties. Lines with the same numbers, start and duration are one
call. If one file has such a line n times, those are n calls (``nth``), because a
file does not repeat itself: the import already removed identical lines.

Only current imports are read. Their rows never change, so once the list of runs
is known, every later statement of the transaction sees the same data.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import class_row, dict_row

from app.investigation.access import CaseContext
from app.investigation.import_repository import CURRENT_RUN
from app.investigation.models import EvidenceCategory
from app.investigation.query_models import CallFilter, Direction, Period

Connection = psycopg.Connection
MAX_REFERENCES = 50


@dataclass(frozen=True)
class CurrentRun:
    run_id: UUID
    evidence_id: UUID
    original_filename: str
    relative_path: str
    source_sha256: str
    rows_rejected: int


@dataclass(frozen=True)
class Page:
    items: list[dict[str, Any]]
    item_count: int
    call_count: int
    record_count: int
    unknown_kind: int
    without_duration: int
    records_by_run: dict[str, int]


def use_indian_time(db: Connection) -> None:
    """For this transaction: days, clock times and JSON output are in Indian time."""
    db.execute("SELECT set_config('TimeZone', 'Asia/Kolkata', true)")


def current_runs(
    db: Connection, case: CaseContext, evidence_id: UUID | None = None,
    record_type: EvidenceCategory = EvidenceCategory.CDR,
) -> list[CurrentRun]:
    with db.cursor(row_factory=class_row(CurrentRun)) as cursor:
        return cursor.execute(
            "SELECT r.id AS run_id, r.evidence_id, e.original_filename, e.relative_path, "
            "r.source_sha256, r.rows_rejected FROM app.import_runs r "
            "JOIN app.evidence e ON e.case_id = r.case_id AND e.id = r.evidence_id "
            f"WHERE r.case_id = %(case)s AND {CURRENT_RUN} AND r.record_type = %(type)s "
            "AND (%(evidence)s::uuid IS NULL OR r.evidence_id = %(evidence)s) "
            "ORDER BY e.relative_path, r.id",
            {"case": case.case_id, "evidence": evidence_id, "type": record_type},
        ).fetchall()


def covered_period(
    db: Connection, case: CaseContext, runs: Sequence[UUID]
) -> tuple[datetime | None, datetime | None]:
    row = db.execute(
        "SELECT min(started_at), max(started_at) FROM app.cdr_records "
        "WHERE case_id = %s AND run_id = ANY(%s)", (case.case_id, list(runs)),
    ).fetchone()
    assert row is not None
    return row[0], row[1]


def _conditions(case: CaseContext, runs: Sequence[UUID], wanted: Period) -> tuple[str, dict]:  # type: ignore[type-arg]
    values: dict[str, object] = {"case": case.case_id, "runs": list(runs), "number": None}
    where = ["c.case_id = %(case)s", "c.run_id = ANY(%(runs)s)"]

    def add(condition: str, **more: object) -> None:
        where.append(condition)
        values.update(more)

    if wanted.start:
        add("c.started_at >= %(start)s", start=wanted.start)
    if wanted.end:
        add("c.started_at < %(end)s", end=wanted.end)
    if isinstance(wanted, CallFilter):
        if wanted.daily_from and wanted.daily_to:
            both = "AND" if wanted.daily_from < wanted.daily_to else "OR"
            add(f"(c.started_at::time >= %(daily_from)s {both} c.started_at::time < %(daily_to)s)",
                daily_from=wanted.daily_from, daily_to=wanted.daily_to)
        if wanted.number:
            # Written so that each side can use its own index.
            outgoing, incoming = "c.calling_number = %(number)s", "c.called_number = %(number)s"
            if wanted.contact:
                outgoing += " AND c.called_number = %(contact)s"
                incoming += " AND c.calling_number = %(contact)s"
                values["contact"] = wanted.contact
            sides = {
                None: f"(({outgoing}) OR ({incoming}))",
                Direction.OUTGOING: f"{outgoing} AND c.called_number <> c.calling_number",
                Direction.INCOMING: f"{incoming} AND c.called_number <> c.calling_number",
                Direction.SELF: f"{outgoing} AND {incoming}",
            }
            add(sides[wanted.direction], number=wanted.number)
    return " AND ".join(where), values


_CALLS = """
WITH matching AS (
    SELECT c.id, c.run_id, c.calling_number, c.called_number, c.started_at, c.duration_seconds,
        c.call_type, row_number() OVER (
            PARTITION BY c.run_id, c.calling_number, c.called_number, c.started_at,
                c.duration_seconds ORDER BY c.source_row) AS nth
    FROM app.cdr_records c WHERE {where}
), calls AS MATERIALIZED (
    SELECT m.calling_number, m.called_number, m.started_at, m.duration_seconds, m.nth,
        coalesce(split_part(min(m.call_type), '_', 1), 'UNKNOWN') AS kind,
        CASE WHEN %(number)s::text IS NULL THEN NULL
             WHEN m.calling_number = m.called_number THEN 'SELF'
             WHEN m.calling_number = %(number)s THEN 'OUTGOING' ELSE 'INCOMING' END AS direction,
        CASE WHEN m.calling_number = %(number)s THEN m.called_number
             ELSE m.calling_number END AS contact,
        array_agg(m.id) AS ids, array_agg(m.run_id) AS runs
    FROM matching m
    GROUP BY m.calling_number, m.called_number, m.started_at, m.duration_seconds, m.nth
    HAVING %(kind)s::text IS NULL
        OR coalesce(split_part(min(m.call_type), '_', 1), 'UNKNOWN') = %(kind)s
), items AS ({items})
SELECT
    (SELECT coalesce(jsonb_agg({item} ORDER BY {order}), '[]')
     FROM (SELECT * FROM items p ORDER BY {order} LIMIT %(limit)s OFFSET %(offset)s) p) AS items,
    (SELECT count(*) FROM items) AS item_count,
    (SELECT count(*) FROM calls) AS call_count,
    (SELECT coalesce(sum(cardinality(ids)), 0)::bigint FROM calls) AS record_count,
    (SELECT count(*) FROM calls WHERE kind = 'UNKNOWN') AS unknown_kind,
    (SELECT count(*) FROM calls WHERE duration_seconds IS NULL) AS without_duration,
    (SELECT coalesce(jsonb_object_agg(run, n), '{{}}') FROM (
        SELECT run, count(*) AS n FROM calls, unnest(runs) AS run GROUP BY run) x) AS records_by_run
"""

# One call as JSON, with its lines. ``p`` is a row of ``calls``.
_CALL_ORDER = "p.started_at, p.calling_number, p.called_number, p.duration_seconds, p.nth"
_CALL_JSON = f"""jsonb_build_object(
    'calling_number', p.calling_number, 'called_number', p.called_number,
    'started_at', p.started_at, 'duration_seconds', p.duration_seconds, 'kind', p.kind,
    'direction', p.direction, 'record_count', cardinality(p.ids), 'records', (
        SELECT jsonb_agg(jsonb_build_object(
            'record_id', r.id, 'evidence_id', r.evidence_id, 'run_id', r.run_id,
            'original_filename', e.original_filename, 'source_row', r.source_row,
            'call_type', r.call_type, 'cell_id', r.cell_id, 'tower_location', r.tower_location,
            'imei', r.imei, 'warnings', r.warnings) ORDER BY e.relative_path, r.source_row)
        FROM app.cdr_records r JOIN app.evidence e ON e.id = r.evidence_id
        WHERE r.id = ANY (p.ids[1:{MAX_REFERENCES}])))"""
_BY_DIRECTION = """
    count(*) FILTER (WHERE direction = 'INCOMING') AS incoming,
    count(*) FILTER (WHERE direction = 'OUTGOING') AS outgoing,
    count(*) FILTER (WHERE direction = 'SELF') AS self_calls"""
_TOTALS = """coalesce(sum(duration_seconds), 0)::bigint AS total_duration_seconds,
    min(started_at) AS first_at, max(started_at) AS last_at"""


def _page(
    db: Connection, case: CaseContext, runs: Sequence[UUID], wanted: CallFilter,
    *, items: str, order: str, item: str = "to_jsonb(p)", limit: int = 1, offset: int = 0,
) -> Page:
    where, values = _conditions(case, runs, wanted)
    values.update(kind=wanted.kind, limit=limit, offset=offset)
    statement = _CALLS.format(where=where, items=items, order=order, item=item)
    with db.cursor(row_factory=class_row(Page)) as cursor:
        row = cursor.execute(statement, values).fetchone()  # type: ignore[arg-type]
    assert row is not None
    return row


def calls(
    db: Connection, case: CaseContext, runs: Sequence[UUID], wanted: CallFilter,
    limit: int, offset: int,
) -> Page:
    return _page(db, case, runs, wanted, items="SELECT * FROM calls", order=_CALL_ORDER,
                 item=_CALL_JSON, limit=limit, offset=offset)


def number_summary(
    db: Connection, case: CaseContext, runs: Sequence[UUID], wanted: CallFilter
) -> Page:
    last = _CALL_ORDER.replace(",", " DESC,") + " DESC"
    return _page(db, case, runs, wanted, order="p.calls", items=f"""
        SELECT count(*) AS calls, {_BY_DIRECTION},
            count(*) FILTER (WHERE kind = 'VOICE') AS voice,
            count(*) FILTER (WHERE kind = 'SMS') AS sms,
            count(*) FILTER (WHERE kind = 'UNKNOWN') AS unknown_kind,
            coalesce(sum(duration_seconds), 0)::bigint AS total_duration_seconds,
            count(DISTINCT contact) AS contacts,
            count(DISTINCT started_at::date) AS active_days,
            (SELECT {_CALL_JSON} FROM (SELECT * FROM calls p ORDER BY {_CALL_ORDER} LIMIT 1) p)
                AS first_call,
            (SELECT {_CALL_JSON} FROM (SELECT * FROM calls p ORDER BY {last} LIMIT 1) p)
                AS last_call
        FROM calls""")


def contacts(
    db: Connection, case: CaseContext, runs: Sequence[UUID], wanted: CallFilter,
    limit: int, offset: int,
) -> Page:
    return _page(db, case, runs, wanted, order="p.calls DESC, p.contact", limit=limit,
                 offset=offset, items=f"""
        SELECT contact, count(*) AS calls, {_BY_DIRECTION}, {_TOTALS}
        FROM calls GROUP BY contact""")


def days(
    db: Connection, case: CaseContext, runs: Sequence[UUID], wanted: CallFilter,
    busiest_first: bool, limit: int, offset: int,
) -> Page:
    return _page(db, case, runs, wanted, limit=limit, offset=offset,
                 order="p.calls DESC, p.day" if busiest_first else "p.day", items=f"""
        SELECT started_at::date AS day, count(*) AS calls, {_BY_DIRECTION}, {_TOTALS}
        FROM calls GROUP BY started_at::date""")


def shared_numbers(
    db: Connection, case: CaseContext, runs: Sequence[UUID], wanted: Period,
    limit: int, offset: int,
) -> tuple[list[dict[str, Any]], int, list[UUID]]:
    """Numbers in two or more files, the total, and the runs that contain any of them.

    Window functions instead of joins between the steps: PostgreSQL cannot estimate
    how many rows a step returns, and with joins it chose nested loops that ran into
    the time limit on 500,000 records.
    """
    where, values = _conditions(case, runs, wanted)
    row = db.execute(
        f"""
        WITH sides AS (
            SELECT c.calling_number AS number, c.run_id, c.source_row, c.started_at
            FROM app.cdr_records c WHERE {where}
            UNION ALL
            SELECT c.called_number, c.run_id, c.source_row, c.started_at
            FROM app.cdr_records c WHERE {where} AND c.called_number <> c.calling_number
        ), seen AS (
            SELECT number, run_id, count(*) AS records, min(source_row) AS first_source_row,
                min(started_at) AS first_at, max(started_at) AS last_at
            FROM sides GROUP BY number, run_id
        ), counted AS (
            SELECT *, count(*) OVER same AS file_count, sum(records) OVER same AS total,
                row_number() OVER (PARTITION BY number
                                   ORDER BY array_position(%(runs)s, run_id)) AS file_place
            FROM seen WINDOW same AS (PARTITION BY number)
        ), shared AS MATERIALIZED (
            SELECT *, dense_rank() OVER (ORDER BY file_count DESC, total DESC, number) AS place
            FROM counted WHERE file_count > 1
        )
        SELECT
            (SELECT coalesce(jsonb_agg(item ORDER BY place), '[]') FROM (
                SELECT place, jsonb_build_object(
                    'number', number, 'file_count', file_count, 'records', total::bigint,
                    'files', jsonb_agg(jsonb_build_object(
                        'run_id', run_id, 'records', records, 'first_source_row', first_source_row,
                        'first_at', first_at, 'last_at', last_at) ORDER BY file_place)) AS item
                FROM shared
                WHERE place > %(offset)s AND place <= %(offset)s + %(limit)s
                    AND file_place <= {MAX_REFERENCES}
                GROUP BY place, number, file_count, total) page),
            (SELECT coalesce(max(place), 0) FROM shared),
            (SELECT coalesce(array_agg(DISTINCT run_id), '{{}}') FROM shared)
        """,  # type: ignore[arg-type]
        {**values, "limit": limit, "offset": offset},
    ).fetchone()
    assert row is not None
    return row[0], row[1], row[2]


def runs_with_unclear_direction(
    db: Connection, case: CaseContext, runs: Sequence[UUID], number: str
) -> list[UUID]:
    """Files in which the number is the caller of both incoming and outgoing calls, or
    the called party of both. Some operators put their customer in the first column
    and give the direction only as a type; there, caller and called may be swapped.
    """
    rows = db.execute(
        f"""
        SELECT run_id FROM (
            SELECT c.run_id, c.calling_number = %(number)s AS is_caller,
                count(DISTINCT right(c.call_type, 3) = 'OUT') AS directions
            FROM app.cdr_records c
            WHERE c.case_id = %(case)s AND c.run_id = ANY(%(runs)s) AND c.call_type IS NOT NULL
                AND (c.calling_number = %(number)s OR c.called_number = %(number)s)
                AND c.calling_number <> c.called_number
            GROUP BY 1, 2) x
        WHERE directions > 1 GROUP BY run_id ORDER BY run_id
        """,
        {"case": case.case_id, "runs": list(runs), "number": number},
    )
    return [row[0] for row in rows]


def count_files_waiting(db: Connection, case: CaseContext) -> int:
    row = db.execute(
        "SELECT count(*) FROM app.evidence WHERE case_id = %s AND category = 'CDR' "
        "AND processing_status = 'CONFIRMED'", (case.case_id,),
    ).fetchone()
    assert row is not None
    return row[0]


def record_sources(
    db: Connection, case: CaseContext, record_ids: Sequence[UUID]
) -> list[dict[str, Any]]:
    """Also finds records of replaced imports, so that an old reference stays usable."""
    with db.cursor(row_factory=dict_row) as cursor:
        return cursor.execute(
            f"""
            SELECT c.id AS record_id, c.evidence_id, c.run_id, e.original_filename,
                e.relative_path, r.source_sha256, r.parser_version, ({CURRENT_RUN}) AS is_current,
                c.source_row, r.source_columns, c.source_values, c.calling_number,
                c.called_number, c.started_at, c.duration_seconds, c.call_type, c.imei, c.imsi,
                c.cell_id, c.tower_location, c.warnings
            FROM app.cdr_records c
            JOIN app.import_runs r ON r.case_id = c.case_id AND r.id = c.run_id
            JOIN app.evidence e ON e.case_id = c.case_id AND e.id = c.evidence_id
            WHERE c.case_id = %s AND c.id = ANY(%s)
            ORDER BY e.relative_path, r.id, c.source_row
            """,
            (case.case_id, list(record_ids)),
        ).fetchall()


# ----- for checking citations ---------------------------------------------


def records_matching(
    db: Connection, case: CaseContext, runs: Sequence[UUID], wanted: CallFilter,
    records: Mapping[UUID, datetime],
) -> set[UUID]:
    """Those of ``records`` (id and start) that belong to the calls found by ``wanted``."""
    where, values = _conditions(case, runs, wanted)
    # All lines of a call share its start, so the calls stay complete.
    where += " AND c.started_at = ANY(%(times)s)"
    values.update(kind=wanted.kind, limit=max(1, len(records)), offset=0, ids=list(records),
                  times=list(records.values()))
    statement = _CALLS.format(
        where=where, order="p.id", item="to_jsonb(p.id)",
        items="SELECT id FROM calls, unnest(ids) AS id WHERE id = ANY(%(ids)s)")
    with db.cursor(row_factory=class_row(Page)) as cursor:
        row = cursor.execute(statement, values).fetchone()  # type: ignore[arg-type]
    assert row is not None
    return {UUID(item) for item in row.items}


# Calls between the same numbers at the same second that cannot all be right. Two
# messages can be sent in one second, so messages are left out.
_CONFLICTS = """
    SELECT {ids} AS ids, min(c.duration_seconds) <> max(c.duration_seconds) AS duration,
        min(c.calling_number) <> max(c.calling_number) AS direction
    FROM app.cdr_records c
    WHERE {where} AND c.calling_number <> c.called_number
        AND (c.call_type IS NULL OR c.call_type NOT LIKE 'SMS%%')
    GROUP BY c.started_at, least(c.calling_number, c.called_number),
        greatest(c.calling_number, c.called_number)
    HAVING min(c.duration_seconds) <> max(c.duration_seconds)
        OR min(c.calling_number) <> max(c.calling_number)"""


@dataclass(frozen=True)
class Conflicts:
    duration: set[UUID]  # lines whose duration another line contradicts
    direction: set[UUID]  # lines whose caller and called party another line swaps


def conflicts_at(
    db: Connection, case: CaseContext, runs: Sequence[UUID], times: Sequence[datetime]
) -> Conflicts:
    """The contradicting lines among all calls that start at one of ``times``."""
    where, values = _conditions(case, runs, CallFilter())
    statement = _CONFLICTS.format(
        ids="array_agg(c.id)", where=where + " AND c.started_at = ANY(%(times)s)")
    rows = db.execute(statement, {**values, "times": list(times)}).fetchall()  # type: ignore[arg-type]
    return Conflicts(
        duration={line for ids, duration, _ in rows if duration for line in ids},
        direction={line for ids, _, direction in rows if direction for line in ids})


def has_conflicts(
    db: Connection, case: CaseContext, runs: Sequence[UUID], wanted: CallFilter
) -> bool:
    """Whether any call found by ``wanted`` is contradicted by another record."""
    # Looked for on both sides, since a swapped line has the other direction.
    where, values = _conditions(case, runs, wanted.but(direction=None, kind=None))
    statement = _CONFLICTS.format(ids="NULL", where=where) + " LIMIT 1"
    return db.execute(statement, values).fetchone() is not None  # type: ignore[arg-type]
