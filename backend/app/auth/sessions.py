"""Logged-in sessions, in memory only.

Closing the application ends every session, and no session token is ever written
to disk or to the database. Even in memory only a hash of the token is kept.
"""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from uuid import UUID


@dataclass(frozen=True)
class Session:
    key: bytes
    user_id: UUID
    last_activity: float
    locked: bool = False


class SessionStore:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._sessions: dict[bytes, Session] = {}
        self._lock = threading.Lock()

    def create(self, user_id: UUID) -> str:
        """Start a session and return its token. The token is not kept."""
        token = secrets.token_urlsafe(32)
        key = _key(token)
        with self._lock:
            self._sessions[key] = Session(key, user_id, self._clock())
        return token

    def find(self, token: str) -> Session | None:
        with self._lock:
            return self._sessions.get(_key(token))

    def idle_seconds(self, session: Session) -> float:
        return self._clock() - session.last_activity

    def touch(self, session: Session) -> None:
        self._update(session, last_activity=self._clock())

    def set_locked(self, session: Session, locked: bool) -> None:
        self._update(session, locked=locked, last_activity=self._clock())

    def end(self, session: Session) -> None:
        with self._lock:
            self._sessions.pop(session.key, None)

    def end_all_for(self, user_id: UUID, *, keep: Session | None = None) -> None:
        with self._lock:
            for key, session in list(self._sessions.items()):
                if session.user_id == user_id and (keep is None or key != keep.key):
                    del self._sessions[key]

    def _update(self, session: Session, **changes: object) -> None:
        with self._lock:
            current = self._sessions.get(session.key)
            if current is not None:  # it may have ended meanwhile; never bring it back
                self._sessions[session.key] = replace(current, **changes)  # type: ignore[arg-type]


def _key(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8", "surrogatepass")).digest()
