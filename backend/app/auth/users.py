"""User and setting administration. Every operation requires an administrator."""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import psycopg
from psycopg.rows import class_row
from psycopg_pool import ConnectionPool

from app.auth.passwords import Passwords, check_new_password
from app.auth.sessions import SessionStore
from app.db.session import user_transaction
from app.investigation import audit
from app.investigation.access import AccessDenied, require_role
from app.investigation.models import Role
from app.investigation.service import Conflict

IDLE_LOCK_RANGE = range(1, 481)
_USERNAME = re.compile(r"[a-z0-9][a-z0-9._-]{2,63}")


@dataclass(frozen=True)
class User:
    id: UUID
    username: str
    display_name: str
    role: str
    is_active: bool
    created_at: datetime


def insert_user(
    db: psycopg.Connection, username: str, display_name: str, role: Role, password_hash: str,
    *, must_change: bool,
) -> UUID:
    """Add a user with a credential. Also used by the owner's create-admin command."""
    username = username.strip().lower()
    if not _USERNAME.fullmatch(username):
        raise Conflict("use 3 to 64 letters a-z, digits, dots, dashes or underscores")
    if not 1 <= len(display_name.strip()) <= 200:
        raise Conflict("enter the user's name")
    try:
        with db.transaction():
            row = db.execute(
                "INSERT INTO app.users (username, display_name, role) VALUES (%s, %s, %s) "
                "RETURNING id",
                (username, display_name.strip(), role),
            ).fetchone()
    except psycopg.errors.UniqueViolation:
        raise Conflict("this username is already in use") from None
    assert row is not None
    db.execute(
        "INSERT INTO app.user_credentials (user_id, password_hash, must_change) "
        "VALUES (%s, %s, %s)",
        (row[0], password_hash, must_change),
    )
    return row[0]


class UserService:
    def __init__(
        self, pool: ConnectionPool, sessions: SessionStore, passwords: Passwords, computer_name: str
    ) -> None:
        self._pool = pool
        self._sessions = sessions
        self._passwords = passwords
        self._computer_name = computer_name

    def list_users(self, admin_id: UUID) -> list[User]:
        with self._as_admin(admin_id, "USERS_LISTED") as db:
            with db.cursor(row_factory=class_row(User)) as cursor:
                return cursor.execute(
                    "SELECT id, username, display_name, role, is_active, created_at "
                    "FROM app.users ORDER BY username"
                ).fetchall()

    def create_user(
        self, admin_id: UUID, username: str, display_name: str, role: Role, temporary_password: str
    ) -> UUID:
        """The new user must replace the temporary password at first login."""
        check_new_password(temporary_password, username.strip())
        password_hash = self._passwords.hash(temporary_password)
        with self._as_admin(admin_id, "USER_CREATED") as db:
            user_id = insert_user(
                db, username, display_name, role, password_hash, must_change=True
            )
            self._record(db, "USER_CREATED", user_id, role=role)
            return user_id

    def set_active(self, admin_id: UUID, user_id: UUID, active: bool) -> None:
        if admin_id == user_id:
            raise Conflict("you cannot deactivate your own account")
        action = "USER_ACTIVATED" if active else "USER_DEACTIVATED"
        with self._as_admin(admin_id, action, lock_admins=True) as db:
            changed = db.execute(
                "UPDATE app.users SET is_active = %s WHERE id = %s AND is_active <> %s",
                (active, user_id, active),
            ).rowcount
            if not changed:
                raise Conflict("no such user, or nothing to change")
            self._record(db, action, user_id)
        if not active:
            self._sessions.end_all_for(user_id)

    def reset_password(self, admin_id: UUID, user_id: UUID, temporary_password: str) -> None:
        """Set a temporary password, clear any wait and end the user's sessions."""
        if admin_id == user_id:
            raise Conflict("change your own password instead")
        with self._as_admin(admin_id, "PASSWORD_RESET") as db:
            row = db.execute("SELECT username FROM app.users WHERE id = %s", (user_id,)).fetchone()
        if row is None:
            raise Conflict("no such user")
        check_new_password(temporary_password, row[0])
        password_hash = self._passwords.hash(temporary_password)
        with self._as_admin(admin_id, "PASSWORD_RESET") as db:
            db.execute(
                "UPDATE app.user_credentials SET password_hash = %s, must_change = true, "
                "failed_attempts = 0, locked_until = NULL, changed_at = now() WHERE user_id = %s",
                (password_hash, user_id),
            )
            self._record(db, "PASSWORD_RESET", user_id)
        self._sessions.end_all_for(user_id)

    def set_idle_lock_minutes(self, admin_id: UUID, minutes: int) -> None:
        if minutes not in IDLE_LOCK_RANGE:
            raise Conflict("choose between 1 and 480 minutes")
        with self._as_admin(admin_id, "IDLE_LOCK_CHANGED") as db:
            db.execute(
                "UPDATE app.settings SET value = %s, updated_by = %s, updated_at = now() "
                "WHERE key = 'idle_lock_minutes'",
                (minutes, admin_id),
            )
            self._record(db, "IDLE_LOCK_CHANGED", None, minutes=minutes)

    def set_ocr_confidence(self, admin_id: UUID, percent: int) -> None:
        """Below this, the officer has to look at recognised text (FR-6.4)."""
        if not 50 <= percent <= 100:
            raise Conflict("choose between 50 and 100 percent")
        with self._as_admin(admin_id, "OCR_CONFIDENCE_CHANGED") as db:
            db.execute(
                "UPDATE app.settings SET value = %s, updated_by = %s, updated_at = now() "
                "WHERE key = 'ocr_min_confidence'", (percent, admin_id))
            self._record(db, "OCR_CONFIDENCE_CHANGED", None, min_confidence=percent)

    def set_assistant_model(self, admin_id: UUID, model_id: str) -> None:
        """The caller has checked the name against the list of models."""
        with self._as_admin(admin_id, "ASSISTANT_MODEL_CHANGED") as db:
            db.execute(
                "UPDATE app.settings SET text_value = %s, updated_by = %s, updated_at = now() "
                "WHERE key = 'assistant_model'", (model_id, admin_id))
            self._record(db, "ASSISTANT_MODEL_CHANGED", None)

    @contextmanager
    def _as_admin(
        self, admin_id: UUID, action: str, *, lock_admins: bool = False
    ) -> Iterator[psycopg.Connection]:
        try:
            with user_transaction(self._pool, admin_id) as db:
                if lock_admins:
                    # Two administrators deactivating each other take turns, and the
                    # second then fails the check below, so one always remains.
                    db.execute(
                        "SELECT id FROM app.users WHERE role = 'ADMIN' ORDER BY id FOR UPDATE"
                    )
                require_role(db, admin_id, Role.ADMINISTRATOR)
                yield db
        except AccessDenied:
            with user_transaction(self._pool, admin_id) as db:
                audit.record(
                    db, computer_name=self._computer_name, action=action,
                    outcome=audit.Outcome.DENIED,
                )
            raise

    def _record(
        self, db: psycopg.Connection, action: str, target: UUID | None, **metadata: str | int
    ) -> None:
        audit.record(
            db, computer_name=self._computer_name, action=action,
            target_type="user" if target else None, target_id=target, metadata=dict(metadata),
        )
