"""Login, idle lock, unlock and password change."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from uuid import UUID

import psycopg
from psycopg_pool import ConnectionPool

from app.auth.errors import (
    InvalidCredentials,
    NotLoggedIn,
    PasswordChangeRequired,
    SessionLocked,
    WeakPassword,
)
from app.auth.passwords import Passwords, check_new_password
from app.auth.sessions import Session, SessionStore
from app.db.session import clear_user, user_transaction
from app.investigation import audit
from app.investigation.models import Role

logger = logging.getLogger("tn.auth")

# After this many wrong passwords in a row, the account waits: 1 minute, then
# twice as long after each further failure, up to 15.
FREE_ATTEMPTS = 5
MAX_WAIT_SECONDS = 15 * 60


@dataclass(frozen=True)
class Principal:
    """The authenticated user behind a request. The only source of a user id."""

    session: Session
    user_id: UUID
    username: str
    display_name: str
    role: Role
    locked: bool
    must_change_password: bool
    idle_lock_minutes: int
    idle_seconds_left: int


def wait_seconds(failed_attempts: int) -> int:
    if failed_attempts < FREE_ATTEMPTS:
        return 0
    return min(60 * 2 ** (failed_attempts - FREE_ATTEMPTS), MAX_WAIT_SECONDS)


class AuthService:
    def __init__(
        self, pool: ConnectionPool, sessions: SessionStore, passwords: Passwords, computer_name: str
    ) -> None:
        self._pool = pool
        self._sessions = sessions
        self._passwords = passwords
        self._computer_name = computer_name

    # ----- logging in and out ---------------------------------------------

    def login(self, username: str, password: str) -> tuple[str, Principal]:
        with user_transaction(self._pool, None) as db:
            row = db.execute(
                "SELECT id, is_active FROM app.users WHERE username = %s",
                (username.strip().lower(),),
            ).fetchone()
        if row is None or not row[1]:
            self._passwords.verify(None, password)
            # The typed name is not recorded: people type passwords there by mistake.
            self._audit(None, "LOGIN", audit.Outcome.FAILED, row[0] if row else None)
            raise InvalidCredentials
        user_id: UUID = row[0]
        if not self._password_is_correct(user_id, password, "LOGIN"):
            raise InvalidCredentials
        token = self._sessions.create(user_id)
        return token, self.resolve(token, allow_locked=True, allow_password_change=True)

    def logout(self, principal: Principal) -> None:
        self._sessions.end(principal.session)
        self._audit(principal.user_id, "LOGOUT")

    # ----- every request --------------------------------------------------

    def resolve(
        self, token: str | None, *, allow_locked: bool = False,
        allow_password_change: bool = False, counts_as_activity: bool = True,
    ) -> Principal:
        """Return the user behind a session token, or refuse.

        The user is read from the database each time, so deactivating an account
        or changing the idle limit takes effect on the next request.
        """
        session = self._sessions.find(token) if token else None
        if session is None:
            raise NotLoggedIn
        with user_transaction(self._pool, session.user_id) as db:
            row = db.execute(
                "SELECT u.username, u.display_name, u.role, u.is_active, c.must_change, "
                "(SELECT value FROM app.settings WHERE key = 'idle_lock_minutes') "
                "FROM app.users u JOIN app.user_credentials c ON c.user_id = u.id WHERE u.id = %s",
                (session.user_id,),
            ).fetchone()
        if row is None or not row[3]:
            self._sessions.end(session)
            raise NotLoggedIn
        username, display_name, role, _active, must_change, minutes = row

        idle = self._sessions.idle_seconds(session)
        locked = session.locked
        if not locked and idle >= minutes * 60:
            self._sessions.set_locked(session, True)
            self._audit(session.user_id, "SESSION_LOCKED")
            locked = True
        if locked and not allow_locked:
            raise SessionLocked
        if must_change and not allow_password_change:
            raise PasswordChangeRequired
        if counts_as_activity and not locked:
            self._sessions.touch(session)
            idle = 0
        return Principal(
            session, session.user_id, username, display_name, Role(role), locked, must_change,
            minutes, 0 if locked else max(0, int(minutes * 60 - idle)),
        )

    # ----- lock and password ----------------------------------------------

    def lock(self, principal: Principal) -> None:
        if not principal.locked:
            self._sessions.set_locked(principal.session, True)
            self._audit(principal.user_id, "SESSION_LOCKED")

    def unlock(self, principal: Principal, password: str) -> None:
        if not self._password_is_correct(principal.user_id, password, "SESSION_UNLOCKED"):
            raise InvalidCredentials
        self._sessions.set_locked(principal.session, False)

    def change_password(self, principal: Principal, current: str, new: str) -> None:
        check_new_password(new, principal.username)
        if current == new:
            raise WeakPassword("the new password must be different")
        if not self._password_is_correct(principal.user_id, current, "PASSWORD_CHANGE_CONFIRMED"):
            raise InvalidCredentials
        new_hash = self._passwords.hash(new)
        with user_transaction(self._pool, principal.user_id) as db:
            db.execute(
                "UPDATE app.user_credentials SET password_hash = %s, must_change = false, "
                "changed_at = now() WHERE user_id = %s",
                (new_hash, principal.user_id),
            )
            self._record(db, "PASSWORD_CHANGED", target=principal.user_id)
        self._sessions.end_all_for(principal.user_id, keep=principal.session)

    # ----- helpers --------------------------------------------------------

    def _password_is_correct(self, user_id: UUID, password: str, action: str) -> bool:
        """Check a password, count failures and audit the result, all together.

        The row lock makes parallel guesses queue up, so they cannot slip past
        the limit. The caller raises afterwards: raising here would roll the
        counter back.
        """
        with user_transaction(self._pool, user_id) as db:
            row = db.execute(
                "SELECT password_hash, failed_attempts, coalesce(locked_until > now(), false) "
                "FROM app.user_credentials WHERE user_id = %s FOR UPDATE",
                (user_id,),
            ).fetchone()
            stored_hash, failures, waiting = row if row is not None else (None, 0, True)
            correct = self._passwords.verify(None if waiting else stored_hash, password)
            if correct:
                if self._passwords.needs_rehash(stored_hash):
                    stored_hash = self._passwords.hash(password)
                db.execute(
                    "UPDATE app.user_credentials SET failed_attempts = 0, locked_until = NULL, "
                    "password_hash = %s WHERE user_id = %s",
                    (stored_hash, user_id),
                )
                self._record(db, action, target=user_id)
                return True
            if not waiting:
                wait = wait_seconds(failures + 1)
                db.execute(
                    "UPDATE app.user_credentials SET failed_attempts = %s, "
                    "locked_until = CASE WHEN %s > 0 THEN now() + make_interval(secs => %s) END "
                    "WHERE user_id = %s",
                    (failures + 1, wait, wait, user_id),
                )
            # Whoever typed this has not proved who they are, so the account is
            # recorded as the target and not as the actor.
            clear_user(db)
            self._record(db, action, audit.Outcome.FAILED, target=user_id)
            return False

    def _audit(
        self, user_id: UUID | None, action: str, outcome: audit.Outcome = audit.Outcome.SUCCESS,
        target: UUID | None = None,
    ) -> None:
        with user_transaction(self._pool, user_id) as db:
            self._record(db, action, outcome, target or user_id)

    def _record(
        self, db: psycopg.Connection, action: str,
        outcome: audit.Outcome = audit.Outcome.SUCCESS, target: UUID | None = None,
    ) -> None:
        audit.record(
            db, computer_name=self._computer_name, action=action, outcome=outcome,
            target_type="user" if target else None, target_id=target,
        )
