"""What every case service needs: authorise in a transaction, and audit the result."""

from __future__ import annotations

import platform
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

import psycopg
from psycopg_pool import ConnectionPool

from app.db.session import user_transaction
from app.investigation import audit
from app.investigation.access import AccessDenied, CaseContext, authorise_case


class CaseOperations:
    def __init__(self, pool: ConnectionPool, computer_name: str | None = None) -> None:
        self._pool = pool
        self._computer_name = (computer_name or platform.node() or "unknown")[:255]

    @contextmanager
    def _case(
        self, user_id: UUID, case_id: UUID, action: str, *, owner_only: bool = False
    ) -> Iterator[tuple[psycopg.Connection, CaseContext]]:
        with self._denials_audited(user_id, action, case_id):
            with user_transaction(self._pool, user_id) as db:
                yield db, authorise_case(db, user_id, case_id, owner_only=owner_only)

    @contextmanager
    def _denials_audited(
        self, user_id: UUID, action: str, requested_case: UUID | None = None
    ) -> Iterator[None]:
        try:
            yield
        except AccessDenied:
            # The refused transaction rolled back, so this needs its own. The case
            # is only a target: the user has no access to file events under it.
            with user_transaction(self._pool, user_id) as db:
                audit.record(
                    db, computer_name=self._computer_name, action=action,
                    outcome=audit.Outcome.DENIED,
                    target_type="case" if requested_case else None, target_id=requested_case,
                )
            raise

    def _audit(
        self, db: psycopg.Connection, action: str, case_id: UUID | None = None,
        target_type: str | None = None, target_id: UUID | None = None,
        outcome: audit.Outcome = audit.Outcome.SUCCESS, **metadata: audit.Value,
    ) -> None:
        audit.record(
            db, computer_name=self._computer_name, action=action, outcome=outcome, case_id=case_id,
            target_type=target_type, target_id=target_id, metadata=metadata,
        )


def found[T](record: T | None) -> T:
    """A record missing from this case is reported exactly like a forbidden one."""
    if record is None:
        raise AccessDenied
    return record
