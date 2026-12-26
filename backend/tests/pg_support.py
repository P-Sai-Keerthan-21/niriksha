"""Throwaway role and database on the real local server, for integration tests."""

from __future__ import annotations

import os
import secrets
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from psycopg import sql

from app.db import admin
from app.db.credentials import SecretValue

ENABLED = os.environ.get("TN_PG_INTEGRATION") == "1"
SKIP_REASON = "set TN_PG_INTEGRATION=1 to test against real PostgreSQL"


@contextmanager
def throwaway_database(owner: SecretValue) -> Iterator[admin.AppAccess]:
    """Provision a random role and database, and drop exactly those afterwards."""
    suffix = secrets.token_hex(4)
    with tempfile.TemporaryDirectory() as folder:
        access = admin.AppAccess(
            Path(folder) / "db-app.secret", role=f"tnpg_test_{suffix}", database=f"tn_test_{suffix}"
        )
        try:
            # Test modules may run side by side. Between creating a database and closing it to
            # other roles, their baseline checks would see an open one, so they take turns.
            with admin.owner_connection(owner, admin.MAINTENANCE_DATABASE) as turn:
                turn.execute("SELECT pg_advisory_lock(815202612)")
                admin.provision(owner, access)
            yield access
        finally:
            with admin.owner_connection(owner, admin.MAINTENANCE_DATABASE) as db:
                name = sql.Identifier(access.database)
                db.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
                db.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(access.role)))
