"""Runs one unit of work as one application user.

The user is set for the current transaction only. PostgreSQL clears it at commit
or rollback, so the next request that borrows the same pooled connection starts
with no user, and row-level security then shows it nothing.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

import psycopg
from psycopg_pool import ConnectionPool


@contextmanager
def user_transaction(
    pool: ConnectionPool, user_id: UUID | None
) -> Iterator[psycopg.Connection]:
    """``None`` means nobody is logged in, which row-level security also enforces."""
    with pool.connection() as connection, connection.transaction():
        connection.execute("SELECT set_config('app.user_id', %s, true)", (str(user_id or ""),))
        yield connection


def clear_user(connection: psycopg.Connection) -> None:
    """Continue the current transaction as nobody."""
    connection.execute("SELECT set_config('app.user_id', '', true)")
