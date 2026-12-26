"""Applies the numbered SQL files in ``backend/migrations`` as the owner.

Used only by ``app.db.admin``. Rules:
* files are numbered 0001, 0002, ... without gaps and never edited once applied;
* each file runs in one transaction together with its history row, so a failure
  leaves the schema exactly as it was;
* statements that destroy data need an explicit flag.
"""

from __future__ import annotations

import hashlib
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import psycopg
from psycopg import sql

from app.db.errors import MigrationError

logger = logging.getLogger("tn.db.migrate")

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"

_FILE_NAME = re.compile(r"^(\d{4})_([a-z0-9_]+)\.sql$")
_COMMENT = re.compile(r"--[^\n]*")
_TRANSACTION = re.compile(r"(?im)^\s*(BEGIN|COMMIT|ROLLBACK|START\s+TRANSACTION)\s*;")
_DESTRUCTIVE = re.compile(
    r"(?i)\b(DROP\s+(TABLE|SCHEMA|COLUMN|DATABASE|OWNED)|DELETE\s+FROM|TRUNCATE\s+(?!ON\b))"
)


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    text: str

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()

    @property
    def is_destructive(self) -> bool:
        return _DESTRUCTIVE.search(_COMMENT.sub("", self.text)) is not None


def load_migrations(directory: Path = MIGRATIONS_DIR) -> list[Migration]:
    migrations: list[Migration] = []
    for path in sorted(directory.glob("*.sql")):
        match = _FILE_NAME.match(path.name)
        if match is None:
            raise MigrationError(f"unexpected migration file name: {path.name}")
        # read_text turns CRLF into LF, so Git line endings do not change the hash.
        text = path.read_text(encoding="utf-8")
        if _TRANSACTION.search(_COMMENT.sub("", text)):
            raise MigrationError(f"{path.name} must not control transactions itself")
        migrations.append(Migration(int(match.group(1)), match.group(2), text))
    if [m.version for m in migrations] != list(range(1, len(migrations) + 1)):
        raise MigrationError("migrations must be numbered 0001, 0002, ... without gaps")
    return migrations


def migrate(
    owner: psycopg.Connection,
    migrations: Sequence[Migration],
    app_role: str,
    *,
    allow_destructive: bool = False,
) -> list[int]:
    """Apply pending migrations in order and return their versions."""
    with owner.transaction():
        # Held to the end of this block only; the instance lock covers the rest.
        owner.execute("SELECT pg_advisory_xact_lock(hashtextextended('migration.history', 0))")
        owner.execute("CREATE SCHEMA IF NOT EXISTS migration")
        owner.execute(
            "CREATE TABLE IF NOT EXISTS migration.history ("
            "version integer PRIMARY KEY, name text NOT NULL, sha256 text NOT NULL, "
            "applied_at timestamptz NOT NULL DEFAULT now())"
        )
    applied = dict(owner.execute("SELECT version, sha256 FROM migration.history").fetchall())
    known = {m.version: m for m in migrations}
    for version, digest in applied.items():
        if version not in known:
            raise MigrationError(
                f"the database has migration {version:04d}, which this version of the app lacks"
            )
        if known[version].sha256 != digest:
            raise MigrationError(
                f"migration {version:04d} was edited after it was applied; add a new one instead"
            )
    pending = [m for m in migrations if m.version not in applied]
    blocked = [f"{m.version:04d}" for m in pending if m.is_destructive]
    if blocked and not allow_destructive:
        raise MigrationError(
            f"migration {', '.join(blocked)} can destroy data; back up the database, then "
            "repeat with --allow-destructive"
        )
    for migration in pending:
        _apply(owner, migration, app_role)
    return [m.version for m in pending]


def _apply(owner: psycopg.Connection, migration: Migration, app_role: str) -> None:
    text = migration.text.replace("@APP_ROLE@", sql.Identifier(app_role).as_string(owner))
    try:
        with owner.transaction():
            owner.execute(text.encode("utf-8"))
            owner.execute(
                "INSERT INTO migration.history (version, name, sha256) VALUES (%s, %s, %s)",
                (migration.version, migration.name, migration.sha256),
            )
    except psycopg.Error as exc:
        # Position and code only: error text can quote data being migrated.
        position = exc.diag.statement_position
        where = f", line {text[: int(position)].count(chr(10)) + 1}" if position else ""
        raise MigrationError(
            f"migration {migration.version:04d}_{migration.name} failed and was rolled back "
            f"({type(exc).__name__}, SQLSTATE {exc.sqlstate}{where})"
        ) from None
    logger.info("applied migration %04d_%s", migration.version, migration.name)
