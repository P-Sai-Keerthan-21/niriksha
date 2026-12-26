"""Owns the services behind the API: PostgreSQL first, then the connection pool."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from pathlib import Path

from psycopg_pool import ConnectionPool

from app.db.credentials import SecretValue, load_protected_secret
from app.db.errors import (
    DatabaseUnavailable,
    DataDirectoryMissing,
    SchemaVersionError,
    StartupError,
)
from app.db.lifecycle import PostgresLifecycle
from app.db.pool import open_pool

logger = logging.getLogger("tn.runtime")

POOL_CLOSE_TIMEOUT = 5.0


class SidecarRuntime:
    """Starts services in order and stops them in reverse, exactly once."""

    def __init__(
        self,
        lifecycle: PostgresLifecycle,
        app_secret_file: Path,
        pool_factory: Callable[[SecretValue], ConnectionPool] = open_pool,
    ) -> None:
        self._lifecycle = lifecycle
        self._app_secret_file = app_secret_file
        self._pool_factory = pool_factory
        self._pool: ConnectionPool | None = None
        self._lock = threading.Lock()
        self._clean: bool | None = None
        self.needs_setup = False  # 'first-run' would help: no database, or an older one

    def start(self) -> None:
        """Start PostgreSQL and the pool. On any failure, undo what was started."""
        try:
            # Read first: without the restricted credential there is no point in
            # starting PostgreSQL. The owner credential is never used here.
            app_password = load_protected_secret(self._app_secret_file)
            self._lifecycle.start()
            self._pool = self._pool_factory(app_password)
        except BaseException as exc:
            self.needs_setup = (isinstance(exc, SchemaVersionError | DataDirectoryMissing)
                                or not self._app_secret_file.exists())
            if isinstance(exc, StartupError) and exc.diagnostics:
                logger.error("PostgreSQL diagnostics (redacted):\n%s", exc.diagnostics)
            self.stop()
            raise

    def stop(self) -> bool:
        """Close the pool, then stop PostgreSQL if this sidecar owns it.

        Safe to call repeatedly. Returns False if an owned server did not stop.
        The pool is closed here rather than through a lifecycle shutdown hook,
        because those hooks do not run when the server is external.
        """
        with self._lock:
            if self._clean is None:
                if self._pool is not None:
                    try:
                        self._pool.close(timeout=POOL_CLOSE_TIMEOUT)
                    except Exception as exc:
                        logger.error("connection pool close failed: %s", type(exc).__name__)
                outcome = self._lifecycle.shutdown()
                self._clean = outcome.stopped or not outcome.owned
            return self._clean

    @property
    def pool(self) -> ConnectionPool:
        if self._pool is None:
            raise DatabaseUnavailable("the connection pool is not open")
        return self._pool

    def database_ready(self) -> bool:
        """Return True if a query succeeds now."""
        if self._pool is None:
            return False
        try:
            self._lifecycle.require_database_work_allowed()
            with self._pool.connection(timeout=2.0) as connection:
                connection.execute("SELECT 1")
            return True
        except Exception as exc:
            logger.error("database health check failed: %s", type(exc).__name__)
            return False
