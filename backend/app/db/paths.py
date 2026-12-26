"""Fixed, validated locations and constants for the bundled PostgreSQL runtime.

Paths come only from the project layout and the Windows LOCALAPPDATA variable.
Nothing here accepts a path, host or port from user input or from a request.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from app.db.errors import DataDirectoryMissing, ExecutableMissing, PostgresSetupError

PG_MAJOR = 18
PG_HOST = "127.0.0.1"
PG_PORT = 55432

REQUIRED_EXECUTABLES: tuple[str, ...] = (
    "postgres.exe",
    "pg_ctl.exe",
    "pg_isready.exe",
    "psql.exe",
    "libpq.dll",  # the library that psycopg uses: app/db/driver.py
)

# The first name of the product. The database and the documents lie there: never rename it.
APP_DIR_NAME = "TN Investigation"
OUTPUT = "documents"  # generated documents, one folder per case (FR-12.6)
EXPORTS = "exports"


@dataclass(frozen=True)
class PostgresPaths:
    """Every filesystem location the lifecycle manager touches."""

    bin_dir: Path
    data_dir: Path
    log_dir: Path
    owner_secret_file: Path
    app_secret_file: Path
    lock_file: Path

    @property
    def postgres(self) -> Path:
        return self.bin_dir / "postgres.exe"

    @property
    def pg_ctl(self) -> Path:
        return self.bin_dir / "pg_ctl.exe"

    @property
    def pg_isready(self) -> Path:
        return self.bin_dir / "pg_isready.exe"

    def validate_executables(self) -> None:
        for name in REQUIRED_EXECUTABLES:
            if not (self.bin_dir / name).is_file():
                raise ExecutableMissing(f"required PostgreSQL file is missing: {name}")

    def validate_data_dir(self) -> None:
        for name in ("PG_VERSION", "postgresql.conf", "pg_hba.conf"):
            if not (self.data_dir / name).is_file():
                raise DataDirectoryMissing(
                    f"PostgreSQL data directory is missing or incomplete (no {name})"
                )


def _program_root() -> Path:
    """The folder that holds pgsql/: the source tree, or the installed program."""
    if getattr(sys, "frozen", False):  # <root>/backend/tn-sidecar.exe
        return Path(sys.executable).resolve().parents[1]
    return Path(__file__).resolve().parents[3]


def default_paths(
    project_root: Path | None = None,
    local_app_data: Path | None = None,
) -> PostgresPaths:
    """Return the standard layout described in the T2 installation design."""
    root = project_root if project_root is not None else _program_root()
    if local_app_data is None:
        raw = os.environ.get("LOCALAPPDATA")
        if not raw:
            raise PostgresSetupError("LOCALAPPDATA is not set; cannot locate the data directory")
        local_app_data = Path(raw)
    app_dir = local_app_data / APP_DIR_NAME
    return PostgresPaths(
        bin_dir=root / "pgsql" / "bin",
        data_dir=app_dir / "pgdata",
        log_dir=app_dir / "pg-logs",
        owner_secret_file=app_dir / "config" / "db-owner.secret",
        app_secret_file=app_dir / "config" / "db-app.secret",
        lock_file=app_dir / "instance.lock",
    )


def app_folder() -> Path:
    """Where the program keeps everything of its own. Never an evidence folder."""
    return default_paths().data_dir.parent
