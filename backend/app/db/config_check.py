"""The approved server settings, and read-only checks that they are in force.

``REQUIRED_SETTINGS`` is passed on the PostgreSQL command line at every launch,
which overrides postgresql.conf, included files and ALTER SYSTEM. After startup
the server is asked what it is really using. Configuration files are never
modified.
"""

from __future__ import annotations

import re

import psycopg

from app.db.errors import ConfigError
from app.db.paths import PG_HOST, PG_PORT

REQUIRED_SETTINGS: dict[str, str] = {
    "listen_addresses": PG_HOST,
    "password_encryption": "scram-sha-256",
    # Error messages quote the offending value, so a failed query on case data
    # would copy it into the server log. "log" drops errors but keeps startup,
    # shutdown, connection and failed-login messages. "terse" drops the detail
    # lines, which can contain a whole row or query.
    "log_min_messages": "log",
    "log_min_error_statement": "panic",
    "log_error_verbosity": "terse",
    # Settings that would log statements or their values during normal work.
    "log_statement": "none",
    "log_min_duration_statement": "-1",
    "log_lock_waits": "off",
    "log_parameter_max_length": "0",
    "log_parameter_max_length_on_error": "0",
}

# PostgreSQL accepts "name = value" and "name value".
_SETTING = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_.]*)(?:\s*=\s*|\s+)('(?:[^']|'')*'|[^\s#']+)")
_HBA_LOOPBACK = frozenset({"127.0.0.1/32", "::1/128"})
_HBA_METHOD = "scram-sha-256"


def _unquote(value: str) -> str:
    if len(value) >= 2 and value.startswith("'") and value.endswith("'"):
        return value[1:-1].replace("''", "'")
    return value


def parse_settings(text: str) -> dict[str, str]:
    """Return the effective settings; the last assignment in the file wins."""
    settings: dict[str, str] = {}
    for raw in text.splitlines():
        match = _SETTING.match(raw)
        if match:
            settings[match.group(1).lower()] = _unquote(match.group(2))
    return settings


def check_postgresql_conf(text: str) -> None:
    """Require loopback listening, the fixed port and SCRAM password storage."""
    settings = parse_settings(text)
    problems: list[str] = []
    if settings.keys() & {"include", "include_if_exists", "include_dir"}:
        problems.append("include directives are not permitted")
    if settings.get("listen_addresses") != PG_HOST:
        problems.append(f"listen_addresses must be '{PG_HOST}'")
    if settings.get("port") != str(PG_PORT):
        problems.append(f"port must be {PG_PORT}")
    if settings.get("password_encryption", _HBA_METHOD) != _HBA_METHOD:
        problems.append(f"password_encryption must be {_HBA_METHOD}")
    if problems:
        raise ConfigError("postgresql.conf: " + "; ".join(problems))


def effective_setting_problems(connection: psycopg.Connection) -> list[str]:
    """Ask the running server for its settings and return every deviation."""
    rows = connection.execute(
        "SELECT name, setting FROM pg_settings WHERE name = ANY(%s)", (list(REQUIRED_SETTINGS),)
    ).fetchall()
    actual = dict(rows)
    return [
        f"server setting {name} is not {expected}"
        for name, expected in REQUIRED_SETTINGS.items()
        if actual.get(name) != expected
    ]


def check_pg_hba(text: str) -> None:
    """Allow only host rules from loopback addresses that use SCRAM.

    Any other rule, including ``trust``, ``password``, a non-loopback address
    or a local-socket rule, makes the configuration invalid. Error messages
    report line numbers only, never the rule text.
    """
    rules = 0
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        fields = line.split()
        if fields[0] != "host":
            raise ConfigError(f"pg_hba.conf line {lineno}: only host rules are permitted")
        if len(fields) < 5:
            raise ConfigError(f"pg_hba.conf line {lineno}: malformed rule")
        address, method = fields[3], fields[4]
        if address not in _HBA_LOOPBACK:
            raise ConfigError(f"pg_hba.conf line {lineno}: address is not loopback")
        if method != _HBA_METHOD:
            raise ConfigError(f"pg_hba.conf line {lineno}: method must be {_HBA_METHOD}")
        rules += 1
    if rules == 0:
        raise ConfigError("pg_hba.conf contains no loopback rules")
