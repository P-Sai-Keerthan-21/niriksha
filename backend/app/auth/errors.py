"""Reasons a request is refused. Messages are safe to show to the user."""

from __future__ import annotations


class AuthError(Exception):
    """Base class. ``code`` lets the UI show its own Tamil or English text."""

    code = "auth_error"


class InvalidCredentials(AuthError):
    """One answer for a wrong password, unknown user, inactive user or lockout."""

    code = "invalid_credentials"

    def __init__(self) -> None:
        super().__init__("wrong username or password, or too many attempts; wait and try again")


class NotLoggedIn(AuthError):
    code = "not_logged_in"

    def __init__(self) -> None:
        super().__init__("log in first")


class SessionLocked(AuthError):
    code = "session_locked"

    def __init__(self) -> None:
        super().__init__("the application is locked; enter your password to continue")


class PasswordChangeRequired(AuthError):
    code = "password_change_required"

    def __init__(self) -> None:
        super().__init__("choose a new password before continuing")


class WeakPassword(AuthError):
    code = "weak_password"
