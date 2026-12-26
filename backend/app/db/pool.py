"""Connection pool for the API. It logs in as the restricted role, and only that role.

There is no fallback: if ``tnpg_app`` cannot log in, startup fails. Work that
needs the owner belongs in ``app.db.admin``, which the API never imports.
"""

from __future__ import annotations

import psycopg
from psycopg_pool import ConnectionPool

from app.db.config_check import effective_setting_problems
from app.db.connection import APP_DATABASE, APP_ROLE, SCHEMA_VERSION, connection_parameters
from app.db.credentials import SecretValue
from app.db.errors import ConfigError, DatabasePoolError, SchemaVersionError

# Limits so that a stuck query or forgotten transaction cannot hold one of the
# few connections forever. Bulk imports may raise them with SET LOCAL.
SESSION_LIMITS = (
    "-c statement_timeout=60s -c lock_timeout=10s -c idle_in_transaction_session_timeout=60s"
)


def open_pool(password: SecretValue, *, timeout: float = 15.0) -> ConnectionPool:
    """Open the pool, or raise and leave nothing open.

    Proves that one login works, that the server runs with the approved settings,
    which matters most when this sidecar did not start it, and that the schema is
    the one this code was written for.
    """
    pool = ConnectionPool(
        kwargs={
            **connection_parameters(APP_ROLE, APP_DATABASE, password),
            "application_name": "tn-sidecar",
            "options": SESSION_LIMITS,
        },
        min_size=1,
        max_size=5,
        timeout=10.0,
        name="tn-sidecar",
        open=False,
    )
    try:
        pool.open(wait=True, timeout=timeout)
        with pool.connection() as connection:
            problems = effective_setting_problems(connection)
            version = _schema_version(connection)
    except Exception as exc:
        pool.close(timeout=5.0)
        raise DatabasePoolError(
            f"role {APP_ROLE} could not connect to database {APP_DATABASE} "
            f"({type(exc).__name__}); run 'python -m app.db.admin verify'"
        ) from None
    if problems:
        pool.close(timeout=5.0)
        raise ConfigError("PostgreSQL is running with unsafe settings: " + "; ".join(problems))
    if version != SCHEMA_VERSION:
        pool.close(timeout=5.0)
        raise SchemaVersionError(
            f"database schema is version {version}, but this application needs "
            f"{SCHEMA_VERSION}; run 'python -m app.db.admin migrate'"
        )
    return pool


def _schema_version(connection: psycopg.Connection) -> int:
    try:
        with connection.transaction():
            row = connection.execute("SELECT app.schema_version()").fetchone()
    except psycopg.errors.UndefinedFunction:
        return 0  # never migrated
    return row[0] if row is not None else 0
