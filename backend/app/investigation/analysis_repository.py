"""SQL over all kinds of records. Every value is a bound parameter.

Two files may report the same event, for example two statements that overlap. Such an
event is counted once, as in ``query_repository``: a file does not repeat itself, so a
line that stands n times in one file means n events.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from app.investigation.access import CaseContext
from app.investigation.analysis_models import (
    MAX_RECORDS,
    EventKind,
    PaymentRequest,
    Rules,
    TimelineRequest,
)
from app.investigation.import_repository import CURRENT_RUN, RECORD_TABLES
from app.investigation.models import EvidenceCategory
from app.investigation.query_models import Period

Connection = psycopg.Connection
CDR, IPDR, CAF, BANK = (EvidenceCategory.CDR, EvidenceCategory.IPDR, EvidenceCategory.CAF,
                        EvidenceCategory.BANK_STATEMENT)
_TIME = {CDR: "started_at", IPDR: "started_at", BANK: "transaction_at"}
# Shorter numbers belong to services, which many people call.
_PERSONAL = "length(regexp_replace({0}, '\\D', '', 'g')) >= 10"
MAX_LEADS = 50


def _rows(db: Connection, statement: str, values: dict[str, Any]) -> list[dict[str, Any]]:
    with db.cursor(row_factory=dict_row) as cursor:
        return cursor.execute(statement, values).fetchall()  # type: ignore[arg-type]


def runs_in_use(db: Connection, cases: Sequence[UUID]) -> list[UUID]:
    return [row[0] for row in db.execute(
        f"SELECT r.id FROM app.import_runs r WHERE r.case_id = ANY(%s) AND {CURRENT_RUN}",
        (list(cases),))]


def _once(kind: EvidenceCategory, name: str, condition: str = "true") -> str:
    """Common table ``name``: the matching records of one type, each event once."""
    table = RECORD_TABLES[kind]
    same = ", ".join(table.same)
    return f"""{name}_lines AS (
        SELECT t.*, row_number() OVER (PARTITION BY t.run_id, {same} ORDER BY t.source_row) AS nth
        FROM {table.name} t
        WHERE t.case_id = %(case)s AND t.run_id = ANY(%(runs)s) AND {condition}
    ), {name} AS MATERIALIZED (
        SELECT DISTINCT ON ({same}, nth) * FROM {name}_lines ORDER BY {same}, nth, run_id)"""


def _within(kind: EvidenceCategory, wanted: Period, values: dict[str, Any]) -> str:
    column, conditions = _TIME[kind], ["true"]
    if wanted.start:
        conditions.append(f"t.{column} >= %(start)s")
        values["start"] = wanted.start
    if wanted.end:
        conditions.append(f"t.{column} < %(end)s")
        values["end"] = wanted.end
    return " AND ".join(conditions)


def references(
    db: Connection, kind: EvidenceCategory, ids: Iterable[UUID]
) -> dict[UUID, dict[str, Any]]:
    """Where the records stand. Row-level security hides those of other officers."""
    rows = _rows(db, f"""
        SELECT %(type)s AS record_type, t.id AS record_id, t.case_id, t.evidence_id, t.run_id,
            e.original_filename, t.source_row, t.source_place,
            o.confidence::float8 AS ocr_confidence
        FROM {RECORD_TABLES[kind].name} t
        JOIN app.evidence e ON e.case_id = t.case_id AND e.id = t.evidence_id
        LEFT JOIN app.ocr_pages o ON o.evidence_id = t.evidence_id
            AND t.source_place = 'p. ' || o.page
        WHERE t.id = ANY(%(ids)s)""", {"type": kind, "ids": list(ids)})
    return {row["record_id"]: row for row in rows}


def source_lines(
    db: Connection, case: CaseContext, kind: EvidenceCategory, ids: Sequence[UUID]
) -> list[dict[str, Any]]:
    """Also finds records of replaced imports, so that an old reference stays usable."""
    fields = ", ".join(f"'{name}', t.{name}" for name in RECORD_TABLES[kind].columns)
    return _rows(db, f"""
        SELECT %(type)s AS record_type, t.id AS record_id, t.case_id, t.evidence_id, t.run_id,
            e.original_filename, e.relative_path, r.source_sha256, r.parser_version,
            ({CURRENT_RUN}) AS is_current, t.source_row, t.source_place,
            o.confidence::float8 AS ocr_confidence, r.source_columns,
            t.source_values, jsonb_build_object({fields}) AS fields, t.warnings,
            coalesce((SELECT jsonb_agg(jsonb_build_object(
                'read_as', o.pieces -> c.piece ->> 'text', 'text', c.text,
                'by_name', u.display_name, 'at', c.corrected_at) ORDER BY c.piece)
                FROM app.ocr_corrections c JOIN app.users u ON u.id = c.corrected_by
                WHERE c.evidence_id = o.evidence_id AND c.page = o.page), '[]') AS corrections
        FROM {RECORD_TABLES[kind].name} t
        JOIN app.import_runs r ON r.case_id = t.case_id AND r.id = t.run_id
        JOIN app.evidence e ON e.case_id = t.case_id AND e.id = t.evidence_id
        LEFT JOIN app.ocr_pages o ON o.evidence_id = t.evidence_id
            AND t.source_place = 'p. ' || o.page
        WHERE t.case_id = %(case)s AND t.id = ANY(%(ids)s)
        ORDER BY e.relative_path, r.id, t.source_row""",
        {"type": kind, "case": case.case_id, "ids": list(ids)})


# ----- one number ---------------------------------------------------------------


def subscribers(
    db: Connection, case: CaseContext, runs: Sequence[UUID], number: str
) -> list[dict[str, Any]]:
    return _rows(db, f"WITH {_once(CAF, 'found', 't.phone = %(number)s')} "
                     "SELECT * FROM found ORDER BY activated_at DESC NULLS LAST, id LIMIT 20",
                 {"case": case.case_id, "runs": list(runs), "number": number})


def session_profile(
    db: Connection, case: CaseContext, runs: Sequence[UUID], number: str, wanted: Period
) -> dict[str, Any]:
    values: dict[str, Any] = {"case": case.case_id, "runs": list(runs), "number": number}
    condition = f"t.subscriber = %(number)s AND {_within(IPDR, wanted, values)}"
    return _rows(db, f"""WITH {_once(IPDR, 'found', condition)}
        SELECT count(*) AS sessions, min(started_at) AS first_at, max(started_at) AS last_at,
            coalesce(sum(upload_bytes), 0)::bigint AS upload_bytes,
            coalesce(sum(download_bytes), 0)::bigint AS download_bytes,
            coalesce((array_agg(DISTINCT host(public_ip)) FILTER (WHERE public_ip IS NOT NULL))
                     [1:{MAX_RECORDS}], '{{}}') AS public_ips
        FROM found""", values)[0]


def payments(
    db: Connection, case: CaseContext, runs: Sequence[UUID], wanted: PaymentRequest,
    mentions: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    values: dict[str, Any] = {"case": case.case_id, "runs": list(runs)}
    conditions = [_within(BANK, wanted, values)]
    if wanted.account:
        conditions.append("t.account_number = %(account)s")
        values["account"] = wanted.account
    if wanted.side:
        conditions.append(f"t.{'debit' if wanted.side == 'DEBIT' else 'credit'}_paise IS NOT NULL")
    if wanted.min_paise:
        conditions.append("coalesce(t.debit_paise, t.credit_paise) >= %(least)s")
        values["least"] = wanted.min_paise
    if mentions:
        # Statements write a number without its country code, often inside a UPI name.
        conditions.append("concat_ws(' ', t.description, t.reference, t.counterparty_account, "
                          "t.counterparty_name) ~ %(mentions)s")
        values["mentions"] = f"(^|\\D|\\D91){mentions[-10:]}(\\D|$)"
    head = f"WITH {_once(BANK, 'found', ' AND '.join(conditions))} "
    [totals] = _rows(db, head + """SELECT count(*) AS total,
        coalesce(sum(debit_paise), 0)::bigint AS debit_paise,
        coalesce(sum(credit_paise), 0)::bigint AS credit_paise FROM found""", values)
    rows = _rows(db, head + "SELECT * FROM found ORDER BY transaction_at, run_id, source_row "
                            "LIMIT %(limit)s OFFSET %(offset)s",
                 {**values, "limit": wanted.limit, "offset": wanted.offset})
    return rows, totals


# ----- timeline -----------------------------------------------------------------


def timeline(
    db: Connection, case: CaseContext, runs: Sequence[UUID], wanted: TimelineRequest
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    values: dict[str, Any] = {
        "case": case.case_id, "runs": list(runs), "number": wanted.number,
        "limit": wanted.limit, "offset": wanted.offset}
    parts, tables = [], []
    is_sms = "coalesce(call_type LIKE 'SMS%%', false)"
    if {EventKind.CALL, EventKind.SMS} & set(wanted.kinds):
        condition = _within(CDR, wanted, values)
        if wanted.number:
            condition += " AND %(number)s IN (t.calling_number, t.called_number)"
        if EventKind.SMS not in wanted.kinds:
            condition += f" AND NOT {is_sms.replace('call_type', 't.call_type')}"
        elif EventKind.CALL not in wanted.kinds:
            condition += f" AND {is_sms.replace('call_type', 't.call_type')}"
        tables.append(_once(CDR, "calls", condition))
        parts.append(f"SELECT id, started_at AS at, CASE WHEN {is_sms} THEN 'SMS' ELSE 'CALL' END "
                     "AS kind, true AS has_time, source_row FROM calls")
    if EventKind.SESSION in wanted.kinds:
        condition = _within(IPDR, wanted, values)
        if wanted.number:
            condition += " AND t.subscriber = %(number)s"
        tables.append(_once(IPDR, "sessions", condition))
        parts.append("SELECT id, started_at, 'SESSION', true, source_row FROM sessions")
    if EventKind.PAYMENT in wanted.kinds:
        condition = _within(BANK, wanted, values)
        if wanted.number:
            condition += (" AND concat_ws(' ', t.description, t.reference, t.counterparty_account, "
                          "t.counterparty_name) ~ %(mentions)s")
            values["mentions"] = f"(^|\\D|\\D91){wanted.number[-10:]}(\\D|$)"
        tables.append(_once(BANK, "payments", condition))
        parts.append("SELECT id, transaction_at, 'PAYMENT', has_time, source_row FROM payments")
    head = (f"WITH {', '.join(tables)}, events (id, at, kind, has_time, source_row) AS "
            f"({' UNION ALL '.join(parts)}) ")
    by_day = _rows(db, head + "SELECT (at AT TIME ZONE 'Asia/Kolkata')::date AS day, kind, "
                   "count(*) AS count FROM events GROUP BY 1, 2 ORDER BY 1, 2", values)
    page = _rows(db, head + """SELECT p.*, coalesce(
            (SELECT to_jsonb(x) FROM (SELECT calling_number, called_number, duration_seconds,
                call_type, cell_id, tower_location FROM app.cdr_records WHERE id = p.id) x),
            (SELECT to_jsonb(x) FROM (SELECT subscriber, host(public_ip) AS public_ip, public_port,
                host(destination_ip) AS destination_ip, destination_port, ended_at, upload_bytes,
                download_bytes FROM app.ipdr_records WHERE id = p.id) x),
            (SELECT to_jsonb(x) FROM (SELECT account_number, description, reference,
                counterparty_account, counterparty_name, debit_paise, credit_paise, channel
                FROM app.bank_records WHERE id = p.id) x)) AS details
        FROM (SELECT * FROM events ORDER BY at, kind, source_row, id
              LIMIT %(limit)s OFFSET %(offset)s) p ORDER BY at, kind, source_row, id""", values)
    return page, by_day


# ----- the same value in another case ---------------------------------------------

_NAME = "lower(regexp_replace(btrim({0}), '\\s+', ' ', 'g'))"


def _values(which: str) -> str:
    """Every value that can link two cases, with its record. ``which`` names the runs."""
    def part(kind: EvidenceCategory, entity: str, value: str, condition: str) -> str:
        return (f"SELECT '{entity}' AS entity_type, {value} AS value, id, case_id, "
                f"'{kind}' AS record_type FROM {RECORD_TABLES[kind].name} "
                f"WHERE run_id = ANY(%({which})s) AND {condition}")

    parts = [
        part(CDR, "PHONE", "calling_number", _PERSONAL.format("calling_number")),
        part(CDR, "PHONE", "called_number", _PERSONAL.format("called_number")),
        part(CDR, "IMEI", "imei", "imei IS NOT NULL"),
        part(IPDR, "PHONE", "subscriber", _PERSONAL.format("subscriber")),
        part(IPDR, "IMEI", "imei", "imei IS NOT NULL"),
        part(IPDR, "IP_ADDRESS", "host(public_ip)", "public_ip IS NOT NULL"),
        part(CAF, "PHONE", "phone", _PERSONAL.format("phone")),
        part(CAF, "PHONE", "alternate_phone", _PERSONAL.format("alternate_phone")),
        part(CAF, "IMEI", "imei", "imei IS NOT NULL"),
        part(CAF, "NAME", _NAME.format("subscriber_name"), "length(btrim(subscriber_name)) > 3"),
        part(BANK, "BANK_ACCOUNT", "account_number", "account_number IS NOT NULL"),
        part(BANK, "BANK_ACCOUNT", "counterparty_account", "counterparty_account IS NOT NULL"),
        part(BANK, "NAME", _NAME.format("holder_name"), "length(btrim(holder_name)) > 3"),
        part(BANK, "NAME", _NAME.format("counterparty_name"),
             "length(btrim(counterparty_name)) > 3"),
    ]
    return " UNION ALL ".join(parts)


def matches_in_other_cases(
    db: Connection, own_runs: Sequence[UUID], other_runs: Sequence[UUID],
    value: str | None = None, limit: int = 500,
) -> list[dict[str, Any]]:
    """One row per value and other case, each side with its first record."""
    if not own_runs or not other_runs:
        return []
    only = "AND value = %(value)s" if value else ""
    return _rows(db, f"""
        WITH mine AS MATERIALIZED (
            SELECT DISTINCT ON (entity_type, value) * FROM ({_values('own')}) v
            WHERE true {only} ORDER BY entity_type, value, id
        ), theirs AS (
            SELECT DISTINCT ON (entity_type, value, case_id) * FROM ({_values('others')}) v
            WHERE true {only} ORDER BY entity_type, value, case_id, id
        )
        SELECT entity_type, value, mine.id AS own_id, mine.record_type AS own_type,
            theirs.id AS other_id, theirs.record_type AS other_type,
            theirs.case_id AS other_case, c.crime_number
        FROM mine JOIN theirs USING (entity_type, value) JOIN app.cases c ON c.id = theirs.case_id
        ORDER BY array_position(ARRAY['PHONE', 'IMEI', 'BANK_ACCOUNT', 'IP_ADDRESS', 'NAME'],
                                entity_type), value, c.crime_number LIMIT %(limit)s""",
        {"own": list(own_runs), "others": list(other_runs), "value": value, "limit": limit})


# ----- leads --------------------------------------------------------------------
#
# Each returns: subject, facts, the ids of up to MAX_RECORDS records, and their number.
# ``more_ids`` are records of a second type.

_SIDES = f"""sides AS (
    SELECT id, calling_number AS number, started_at FROM calls
    WHERE {_PERSONAL.format('calling_number')}
    UNION ALL
    SELECT id, called_number, started_at FROM calls
    WHERE called_number <> calling_number AND {_PERSONAL.format('called_number')})"""
_FIRST_IDS = f"(array_agg(id ORDER BY started_at, id))[1:{MAX_RECORDS}]"


def _lead_values(case: CaseContext, runs: Sequence[UUID], rules: Rules) -> dict[str, Any]:
    return {**rules.model_dump(), "case": case.case_id, "runs": list(runs), "most": MAX_LEADS}


def night_activity(
    db: Connection, case: CaseContext, runs: Sequence[UUID], wanted: Period, rules: Rules
) -> list[dict[str, Any]]:
    values = _lead_values(case, runs, rules)
    both = "AND" if rules.night_from < rules.night_to else "OR"
    night = f"(started_at::time >= %(night_from)s {both} started_at::time < %(night_to)s)"
    return _rows(db, f"""
        WITH {_once(CDR, 'calls', _within(CDR, wanted, values))}, {_SIDES}
        SELECT number AS subject, (array_agg(id ORDER BY started_at, id) FILTER (WHERE {night}))
                [1:{MAX_RECORDS}] AS ids, count(*) FILTER (WHERE {night}) AS record_count,
            jsonb_build_object('night_calls', count(*) FILTER (WHERE {night}), 'calls', count(*),
                'nights', count(DISTINCT (started_at - %(night_to)s::time)::date)
                          FILTER (WHERE {night})) AS facts
        FROM sides GROUP BY number HAVING count(*) FILTER (WHERE {night}) >= %(min_night_calls)s
        ORDER BY record_count DESC, number LIMIT %(most)s""", values)


def activity_spikes(
    db: Connection, case: CaseContext, runs: Sequence[UUID], wanted: Period, rules: Rules
) -> list[dict[str, Any]]:
    """A day far above the average of the number's other active days, of which it needs three."""
    values = _lead_values(case, runs, rules)
    return _rows(db, f"""
        WITH {_once(CDR, 'calls', _within(CDR, wanted, values))}, {_SIDES}, days AS (
            SELECT number, started_at::date AS day, count(*) AS n, {_FIRST_IDS} AS ids
            FROM sides GROUP BY 1, 2
        ), compared AS (
            SELECT *, count(*) OVER same - 1 AS others,
                (sum(n) OVER same - n) / nullif(count(*) OVER same - 1, 0) AS average
            FROM days WINDOW same AS (PARTITION BY number))
        SELECT number AS subject, ids, n AS record_count, jsonb_build_object(
            'day', day, 'calls', n, 'other_days', others, 'average', round(average, 1)) AS facts
        FROM compared WHERE n >= %(min_spike_calls)s AND others >= 3
            AND n >= %(spike_factor)s * average
        ORDER BY n / average DESC, number, day LIMIT %(most)s""", values)


def call_forwarding(
    db: Connection, case: CaseContext, runs: Sequence[UUID], wanted: Period, rules: Rules
) -> list[dict[str, Any]]:
    """An incoming call followed within seconds by an outgoing one, repeatedly to one number."""
    values = _lead_values(case, runs, rules)
    condition = _within(CDR, wanted, values) + " AND coalesce(t.call_type NOT LIKE 'SMS%%', true)"
    # Only calls in the same or the next slot of time can belong together. The database
    # cannot estimate the size of ``calls`` and would otherwise compare all with all.
    db.execute("SET LOCAL enable_nestloop = off")
    found = _rows(db, f"""
        WITH {_once(CDR, 'calls', condition)}, slots AS (
            SELECT *, floor(extract(epoch FROM started_at) / %(forward_seconds)s)::bigint AS slot
            FROM calls
        ), pairs AS (
            SELECT a.called_number AS number, b.called_number AS target, a.id AS a, b.id AS b,
                b.started_at
            FROM (SELECT *, slot + unnest(ARRAY[0, 1]) AS near FROM slots) a
            JOIN slots b ON b.calling_number = a.called_number AND b.slot = a.near
                AND b.started_at >= a.started_at
                AND b.started_at <= a.started_at + make_interval(secs => %(forward_seconds)s)
                AND b.called_number NOT IN (a.calling_number, a.called_number)
            WHERE a.calling_number <> a.called_number)
        SELECT number AS subject, ids[1:{MAX_RECORDS}] AS ids, 2 * n AS record_count,
            jsonb_build_object('target', target, 'times', n, 'seconds', %(forward_seconds)s)
                AS facts
        FROM (SELECT number, target, count(*) AS n,
                  array_agg(a ORDER BY started_at) || array_agg(b ORDER BY started_at) AS ids
              FROM pairs GROUP BY 1, 2) x
        WHERE n >= %(min_forwarded)s ORDER BY n DESC, number, target LIMIT %(most)s""", values)
    db.execute("SET LOCAL enable_nestloop = on")
    return found


def rapid_credit_debit(
    db: Connection, case: CaseContext, runs: Sequence[UUID], wanted: Period, rules: Rules
) -> list[dict[str, Any]]:
    """Money that leaves soon after it came. Without clock times: on the same day, further down."""
    values = _lead_values(case, runs, rules)
    return _rows(db, f"""
        WITH {_once(BANK, 'payments', _within(BANK, wanted, values))}
        SELECT c.account_number AS subject, (c.id || d.ids)[1:{MAX_RECORDS}] AS ids,
            1 + d.n AS record_count, jsonb_build_object('credit_paise', c.credit_paise,
                'debit_paise', d.total, 'debits', d.n, 'at', c.transaction_at,
                'minutes', d.minutes, 'same_day_only', NOT c.has_time) AS facts
        FROM payments c CROSS JOIN LATERAL (
            SELECT array_agg(o.id ORDER BY o.transaction_at, o.source_row) AS ids, count(*) AS n,
                sum(o.debit_paise)::bigint AS total, CASE WHEN c.has_time THEN
                    (extract(epoch FROM max(o.transaction_at) - c.transaction_at) / 60)::int
                    END AS minutes
            FROM payments o
            WHERE o.account_number = c.account_number AND o.debit_paise IS NOT NULL AND (
                CASE WHEN c.has_time AND o.has_time THEN
                    (o.transaction_at > c.transaction_at
                     OR (o.transaction_at = c.transaction_at AND o.run_id = c.run_id
                         AND o.source_row > c.source_row))
                    AND o.transaction_at <= c.transaction_at
                        + make_interval(mins => %(rapid_minutes)s)
                ELSE o.transaction_at::date = c.transaction_at::date AND o.run_id = c.run_id
                    AND o.source_row > c.source_row END)) d
        WHERE c.credit_paise >= %(min_rapid_rupees)s * 100::bigint
            AND d.total * 100 >= c.credit_paise * %(rapid_percent)s::bigint
        ORDER BY c.credit_paise DESC, c.transaction_at, c.id LIMIT %(most)s""", values)


def round_amounts(
    db: Connection, case: CaseContext, runs: Sequence[UUID], wanted: Period, rules: Rules
) -> list[dict[str, Any]]:
    values = _lead_values(case, runs, rules)
    return _rows(db, f"""
        WITH {_once(BANK, 'payments', _within(BANK, wanted, values))}, amounts AS (
            SELECT *, coalesce(debit_paise, credit_paise) AS paise FROM payments)
        SELECT account_number AS subject, count(*) AS record_count,
            (array_agg(id ORDER BY transaction_at, id))[1:{MAX_RECORDS}] AS ids,
            jsonb_build_object('payments', count(*), 'total_paise', sum(paise)::bigint) AS facts
        FROM amounts WHERE account_number IS NOT NULL
            AND paise >= %(min_round_rupees)s * 100::bigint
            AND paise %% (%(round_rupees)s * 100::bigint) = 0
        GROUP BY account_number ORDER BY count(*) DESC, account_number LIMIT %(most)s""", values)


def calls_near_payments(
    db: Connection, case: CaseContext, runs: Sequence[UUID], wanted: Period, rules: Rules
) -> list[dict[str, Any]]:
    """Only payments with a clock time: a date alone cannot be compared with a call."""
    values = _lead_values(case, runs, rules)
    slot = "floor(extract(epoch FROM {0}) / (%(near_minutes)s * 60))::bigint"
    db.execute("SET LOCAL enable_nestloop = off")  # as in call_forwarding
    found = _rows(db, f"""
        WITH {_once(BANK, 'payments', _within(BANK, wanted, values) + ' AND t.has_time')},
        calls AS MATERIALIZED (
            SELECT t.id, t.started_at, {slot.format('t.started_at')} AS slot
            FROM app.cdr_records t WHERE t.case_id = %(case)s AND t.run_id = ANY(%(runs)s)
        ), near AS (
            SELECT p.id, count(*) AS n, (array_agg(c.id ORDER BY c.started_at, c.id))
                [1:{MAX_RECORDS - 1}] AS ids
            FROM (SELECT id, transaction_at,
                      {slot.format('transaction_at')} + unnest(ARRAY[-1, 0, 1]) AS slot
                  FROM payments) p
            JOIN calls c ON c.slot = p.slot
                AND c.started_at BETWEEN p.transaction_at - make_interval(mins => %(near_minutes)s)
                    AND p.transaction_at + make_interval(mins => %(near_minutes)s)
            GROUP BY p.id
        )
        SELECT coalesce(p.account_number, p.reference, '-') AS subject, ARRAY[p.id] AS ids,
            c.ids AS more_ids, 1 + c.n AS record_count, jsonb_build_object(
                'at', p.transaction_at, 'debit_paise', p.debit_paise,
                'credit_paise', p.credit_paise, 'calls', c.n,
                'minutes', %(near_minutes)s) AS facts
        FROM payments p JOIN near c ON c.id = p.id
        ORDER BY coalesce(p.debit_paise, p.credit_paise) DESC, p.transaction_at, p.id
        LIMIT %(most)s""", values)
    db.execute("SET LOCAL enable_nestloop = on")
    return found


def shared_addresses(
    db: Connection, case: CaseContext, runs: Sequence[UUID], wanted: Period, rules: Rules
) -> list[dict[str, Any]]:
    values = _lead_values(case, runs, rules)
    return _rows(db, f"""
        WITH {_once(IPDR, 'sessions', _within(IPDR, wanted, values))}
        SELECT host(public_ip) AS subject, {_FIRST_IDS} AS ids, count(*) AS record_count,
            jsonb_build_object('sessions', count(*), 'subscribers',
                (array_agg(DISTINCT subscriber))[1:{MAX_RECORDS}]) AS facts
        FROM sessions WHERE public_ip IS NOT NULL AND subscriber IS NOT NULL
        GROUP BY public_ip HAVING count(DISTINCT subscriber) > 1
        ORDER BY count(DISTINCT subscriber) DESC, public_ip LIMIT %(most)s""", values)


# ----- gaps, for next steps ---------------------------------------------------------


def contacts_without(
    db: Connection, case: CaseContext, runs: Sequence[UUID], limit: int
) -> list[dict[str, Any]]:
    """The numbers with most calls, whether they have a subscriber form, and whether one
    call file is about them (they take part in more than half of its lines)."""
    return _rows(db, f"""
        WITH {_once(CDR, 'calls')}, {_SIDES}, sizes AS (
            SELECT run_id, count(*) AS n FROM app.cdr_records
            WHERE case_id = %(case)s AND run_id = ANY(%(runs)s) GROUP BY run_id
        ), busiest AS (
            SELECT number, count(*) AS calls, {_FIRST_IDS} AS ids FROM sides
            GROUP BY number ORDER BY count(*) DESC, number LIMIT %(limit)s)
        SELECT b.*,
            EXISTS (SELECT FROM app.caf_records f WHERE f.case_id = %(case)s
                    AND f.run_id = ANY(%(runs)s) AND f.phone = b.number) AS has_form,
            EXISTS (SELECT FROM sizes s WHERE 2 * (
                SELECT count(*) FROM app.cdr_records t WHERE t.case_id = %(case)s
                AND t.run_id = s.run_id AND b.number IN (t.calling_number, t.called_number)
                ) > s.n) AS has_own_file
        FROM busiest b ORDER BY calls DESC, number""",
        {"case": case.case_id, "runs": list(runs), "limit": limit})


def largest_recipients(
    db: Connection, case: CaseContext, runs: Sequence[UUID], limit: int
) -> list[dict[str, Any]]:
    """Accounts that received most, and have no statement in this case."""
    return _rows(db, f"""
        WITH {_once(BANK, 'payments', 't.debit_paise > 0 AND t.counterparty_account IS NOT NULL')}
        SELECT counterparty_account AS subject, sum(debit_paise)::bigint AS paise,
            count(*) AS payments, (array_agg(id ORDER BY debit_paise DESC, id))
                [1:{MAX_RECORDS}] AS ids
        FROM payments p WHERE NOT EXISTS (
            SELECT FROM app.bank_records o WHERE o.case_id = %(case)s AND o.run_id = ANY(%(runs)s)
            AND o.account_number = p.counterparty_account)
        GROUP BY counterparty_account ORDER BY sum(debit_paise) DESC, 1 LIMIT %(limit)s""",
        {"case": case.case_id, "runs": list(runs), "limit": limit})


def forms_with_address(
    db: Connection, case: CaseContext, runs: Sequence[UUID], limit: int
) -> list[dict[str, Any]]:
    return _rows(db, f"""
        WITH {_once(CAF, 'forms', 't.address IS NOT NULL')}
        SELECT phone AS subject, ARRAY[id] AS ids FROM forms ORDER BY phone, id LIMIT %(limit)s""",
        {"case": case.case_id, "runs": list(runs), "limit": limit})


def addresses_without_subscriber(
    db: Connection, case: CaseContext, runs: Sequence[UUID], limit: int
) -> list[dict[str, Any]]:
    return _rows(db, f"""
        WITH {_once(IPDR, 'sessions', 't.public_ip IS NOT NULL')}
        SELECT host(public_ip) AS subject, count(*) AS sessions, {_FIRST_IDS} AS ids
        FROM sessions GROUP BY public_ip HAVING bool_and(subscriber IS NULL)
        ORDER BY count(*) DESC, public_ip LIMIT %(limit)s""",
        {"case": case.case_id, "runs": list(runs), "limit": limit})


def files(db: Connection, case: CaseContext) -> list[dict[str, Any]]:
    return _rows(db, f"""
        SELECT e.id AS evidence_id, e.original_filename, e.sha256, e.category,
            e.processing_status, coalesce(r.rows_imported, 0) AS rows_imported,
            coalesce(r.rows_rejected, 0) AS rows_rejected
        FROM app.evidence e LEFT JOIN app.import_runs r ON r.case_id = e.case_id
            AND r.evidence_id = e.id AND {CURRENT_RUN}
        WHERE e.case_id = %(case)s ORDER BY e.relative_path, e.ingested_at""",
        {"case": case.case_id})


def covered(db: Connection, case: CaseContext, runs: Sequence[UUID]) -> dict[str, Any]:
    parts = " UNION ALL ".join(
        f"SELECT '{kind}' AS kind, count(*) AS n, min({column}) AS first, max({column}) AS last "
        f"FROM {RECORD_TABLES[kind].name} WHERE case_id = %(case)s AND run_id = ANY(%(runs)s)"
        for kind, column in _TIME.items())
    [row] = _rows(db, f"SELECT min(first) AS first_at, max(last) AS last_at, "
                      f"jsonb_object_agg(kind, n) AS counts FROM ({parts}) x",
                  {"case": case.case_id, "runs": list(runs)})
    return row
