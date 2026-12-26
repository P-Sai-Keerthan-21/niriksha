"""Backend authorisation. Independent of row-level security, which repeats it.

Repository functions take a ``CaseContext``, not a case id, and only
``authorise_case`` creates one. A query for an unchecked case therefore has to be
written on purpose.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

import psycopg

from app.investigation.models import Role


class AccessDenied(Exception):
    """Same message whether the case is missing or forbidden, so neither is disclosed."""

    def __init__(self) -> None:
        super().__init__("not found, or not permitted for this user")


@dataclass(frozen=True)
class CaseContext:
    case_id: UUID
    user_id: UUID
    is_owner: bool


# An officer's cases: the ones they own, plus active assignments.
_ACCESSIBLE = """
    SELECT c.id, c.owner_id = u.id AS is_owner
    FROM app.users u
    JOIN app.cases c ON c.owner_id = u.id OR EXISTS (
        SELECT FROM app.case_assignments a
        WHERE a.case_id = c.id AND a.user_id = u.id AND a.revoked_at IS NULL)
    WHERE u.id = %(user_id)s AND u.role = 'IO' AND u.is_active
"""


def authorise_case(
    connection: psycopg.Connection, user_id: UUID, case_id: UUID, *, owner_only: bool = False
) -> CaseContext:
    row = connection.execute(
        f"SELECT is_owner FROM ({_ACCESSIBLE}) mine WHERE id = %(case_id)s",
        {"user_id": user_id, "case_id": case_id},
    ).fetchone()
    if row is None or (owner_only and not row[0]):
        raise AccessDenied
    return CaseContext(case_id, user_id, is_owner=row[0])


def accessible_case_ids(connection: psycopg.Connection, user_id: UUID) -> list[UUID]:
    rows = connection.execute(f"SELECT id FROM ({_ACCESSIBLE}) mine", {"user_id": user_id})
    return [row[0] for row in rows]


def require_role(connection: psycopg.Connection, user_id: UUID, role: Role) -> None:
    row = connection.execute(
        "SELECT 1 FROM app.users WHERE id = %s AND role = %s AND is_active", (user_id, role)
    ).fetchone()
    if row is None:
        raise AccessDenied
