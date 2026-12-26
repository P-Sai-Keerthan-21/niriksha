"""Password hashing with Argon2id, and the rules for a new password."""

from __future__ import annotations

import threading
import unicodedata

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.auth.errors import WeakPassword

MIN_LENGTH = 12
MAX_LENGTH = 128

# The app is offline, so it cannot check breach lists. These are the obvious long ones.
_COMMON = ("password", "123456", "qwerty", "letmein", "welcome", "admin", "police", "tamilnadu")


def _normalized(password: str) -> str:
    """The same password typed with another keyboard or input method must match."""
    return unicodedata.normalize("NFKC", password)


def check_new_password(password: str, username: str) -> None:
    text = _normalized(password)
    if not MIN_LENGTH <= len(text) <= MAX_LENGTH:
        raise WeakPassword(f"use {MIN_LENGTH} to {MAX_LENGTH} characters; a few words work well")
    folded = text.casefold()
    if username.casefold() in folded:
        raise WeakPassword("do not include your username")
    remainder = folded
    for word in _COMMON:
        remainder = remainder.replace(word, "")
    if len(set(folded)) < 5 or len(remainder) < 6:
        raise WeakPassword("this password is too easy to guess")


class Passwords:
    """Argon2id with the library's recommended cost (64 MiB per hash)."""

    def __init__(self) -> None:
        self._hasher = PasswordHasher()
        # One at a time, so a burst of attempts cannot exhaust the PC's memory.
        self._gate = threading.Lock()
        self._decoy = self._hasher.hash("decoy")

    def hash(self, password: str) -> str:
        with self._gate:
            return self._hasher.hash(_normalized(password))

    def verify(self, stored_hash: str | None, password: str) -> bool:
        """With no stored hash, do the same work and fail, so timing reveals nothing."""
        with self._gate:
            try:
                self._hasher.verify(stored_hash or self._decoy, _normalized(password))
            except (VerificationError, InvalidHashError):
                return False
        return stored_hash is not None

    def needs_rehash(self, stored_hash: str) -> bool:
        return self._hasher.check_needs_rehash(stored_hash)
