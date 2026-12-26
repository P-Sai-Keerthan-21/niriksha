"""Error types for the PostgreSQL lifecycle manager.

Messages must never contain credentials. Command diagnostics are redacted
(see ``app.db.commands.redact``) before they are attached to an error.
"""

from __future__ import annotations


class PostgresSetupError(Exception):
    """Base class for every lifecycle failure."""


class ExecutableMissing(PostgresSetupError):
    """A required PostgreSQL executable is absent from the bundled bin folder."""


class DataDirectoryMissing(PostgresSetupError):
    """The expected cluster data directory is absent or incomplete."""


class ConfigError(PostgresSetupError):
    """The cluster configuration differs from the loopback-only, SCRAM-only baseline."""


class CredentialError(PostgresSetupError):
    """A DPAPI-protected credential is missing, malformed, undecryptable or unsafe to write."""


class InstanceLocked(PostgresSetupError):
    """Another process of this application is already managing the cluster."""


class LifecycleError(PostgresSetupError):
    """The requested operation is not allowed in the current lifecycle state."""


class DatabaseUnavailable(PostgresSetupError):
    """Application database work is refused because PostgreSQL is not running or is shutting down."""


class DatabasePoolError(PostgresSetupError):
    """The connection pool could not log in to PostgreSQL within the bounded wait."""


class MigrationError(PostgresSetupError):
    """A schema migration is invalid, was refused, or failed and was rolled back."""


class SchemaVersionError(PostgresSetupError):
    """The database schema does not match this version of the application."""


class ProvisioningError(PostgresSetupError):
    """An owner-only administration step failed or found an unsafe state."""


class ServerStateAmbiguous(PostgresSetupError):
    """The data directory has a live process that is not accepting connections.

    The manager refuses to start a second instance or to guess at ownership.
    """


class StartupError(PostgresSetupError):
    """PostgreSQL did not become ready. ``diagnostics`` holds redacted log excerpts."""

    def __init__(self, message: str, diagnostics: str = "") -> None:
        super().__init__(message)
        self.diagnostics = diagnostics


class StartupTimeout(StartupError):
    """PostgreSQL did not accept connections within the bounded wait."""


class ProcessExitedDuringStartup(StartupError):
    """The PostgreSQL process exited before it became ready."""
