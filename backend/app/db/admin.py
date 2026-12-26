"""Owner-only administration, run as its own process. The API never imports this.

    python -m app.db.admin provision            create or repair the restricted role
    python -m app.db.admin migrate              apply pending schema migrations
    python -m app.db.admin create-admin         add an administrator; asks for a password
    python -m app.db.admin verify               report any deviation, change nothing
    python -m app.db.admin verify-audit         check the audit log's hash chain
    python -m app.db.admin rotate-app-password  replace the restricted role's password
"""

from __future__ import annotations

import argparse
import getpass
import logging
import os
import platform
import secrets
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import psycopg
from psycopg import sql

from app.auth.errors import WeakPassword
from app.auth.passwords import Passwords, check_new_password
from app.auth.users import insert_user
from app.db.config_check import effective_setting_problems
from app.db.connection import APP_DATABASE, APP_ROLE, APP_SCHEMA, connection_parameters
from app.db.credentials import SecretValue, load_protected_secret, save_protected_secret
from app.db.errors import PostgresSetupError, ProvisioningError
from app.db.instance_lock import instance_lock
from app.db.lifecycle import PostgresLifecycle
from app.db.migrate import load_migrations, migrate
from app.db.paths import PostgresPaths, default_paths
from app.db.setup import create_cluster, needs_setup
from app.investigation import audit
from app.investigation.models import Role
from app.investigation.service import Conflict

logger = logging.getLogger("tn.db.admin")

OWNER_ROLE = "tnpg_owner"
MAINTENANCE_DATABASE = "postgres"
# Databases PostgreSQL creates itself and opens to every role by default.
BUILT_IN_DATABASES = ("postgres", "template1")


@dataclass(frozen=True)
class AppAccess:
    """One restricted role, the only database and schema it may use, and its secret file."""

    secret_file: Path
    role: str = APP_ROLE
    database: str = APP_DATABASE
    schema: str = APP_SCHEMA

    @property
    def pending_secret_file(self) -> Path:
        return self.secret_file.with_name(self.secret_file.name + ".new")


@contextmanager
def owner_connection(owner: SecretValue, database: str) -> Iterator[psycopg.Connection]:
    """Autocommit owner session. Errors are reduced to a type and SQLSTATE.

    PostgreSQL error text can quote the failing statement, so it is not passed on.
    """
    try:
        with psycopg.connect(
            **connection_parameters(OWNER_ROLE, database, owner),
            application_name="tn-admin",
            autocommit=True,
        ) as connection:
            yield connection
    except psycopg.Error as exc:
        raise ProvisioningError(
            f"owner operation failed ({type(exc).__name__}, SQLSTATE {exc.sqlstate})"
        ) from None


def provision(owner: SecretValue, access: AppAccess) -> None:
    """Create the role, database and grants, or bring existing ones back to baseline.

    Safe to repeat. An existing password is never replaced. The secret is saved
    before the role is created, so an interrupted run resumes with the same one.
    """
    role, database, schema = map(sql.Identifier, (access.role, access.database, access.schema))
    owner_id = sql.Identifier(OWNER_ROLE)

    with owner_connection(owner, MAINTENANCE_DATABASE) as db:
        role_exists = _exists(db, "SELECT 1 FROM pg_roles WHERE rolname = %s", access.role)
        if role_exists and not access.secret_file.is_file():
            raise ProvisioningError(
                f"role {access.role} exists but its credential file is missing; its password "
                "was not changed. Run 'python -m app.db.admin rotate-app-password' to replace it"
            )
        if not role_exists:
            if not access.secret_file.is_file():
                save_protected_secret(access.secret_file, _new_password())
            _set_password(db, "CREATE ROLE {} LOGIN PASSWORD {}", access, access.secret_file)
            logger.info("created role %s", access.role)

        db.execute(
            sql.SQL(
                "ALTER ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS"
            ).format(role)
        )
        if not _exists(db, "SELECT 1 FROM pg_database WHERE datname = %s", access.database):
            # C.UTF-8 is built into PostgreSQL, so sorting does not depend on the
            # Windows version, and unlike plain C it classifies Tamil letters.
            db.execute(
                sql.SQL(
                    "CREATE DATABASE {} OWNER {} TEMPLATE template0 ENCODING 'UTF8' "
                    "LOCALE_PROVIDER builtin BUILTIN_LOCALE 'C.UTF-8' LOCALE 'C'"
                ).format(database, owner_id)
            )
            logger.info("created database %s", access.database)
        for name in BUILT_IN_DATABASES:
            db.execute(
                sql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC").format(sql.Identifier(name))
            )
        for statement in (
            "REVOKE ALL ON DATABASE {database} FROM PUBLIC",
            "REVOKE ALL ON DATABASE {database} FROM {role}",
            "GRANT CONNECT ON DATABASE {database} TO {role}",
            "ALTER ROLE {role} IN DATABASE {database} SET search_path = {schema}",
        ):
            db.execute(sql.SQL(statement).format(database=database, role=role, schema=schema))

    with owner_connection(owner, access.database) as db, db.transaction():
        for statement in (
            "CREATE SCHEMA IF NOT EXISTS {schema} AUTHORIZATION {owner}",
            "REVOKE ALL ON SCHEMA public FROM PUBLIC",
            "REVOKE ALL ON SCHEMA {schema} FROM PUBLIC, {role}",
            "GRANT USAGE ON SCHEMA {schema} TO {role}",
            # Add-only by default, because the audit log must never be editable.
            # A migration grants UPDATE or DELETE on the specific tables that need it.
            "ALTER DEFAULT PRIVILEGES FOR ROLE {owner} IN SCHEMA {schema} "
            "GRANT SELECT, INSERT ON TABLES TO {role}",
            "ALTER DEFAULT PRIVILEGES FOR ROLE {owner} IN SCHEMA {schema} "
            "GRANT USAGE ON SEQUENCES TO {role}",
            "ALTER DEFAULT PRIVILEGES FOR ROLE {owner} REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC",
        ):
            db.execute(sql.SQL(statement).format(schema=schema, role=role, owner=owner_id))

    problems = verify(owner, access)
    if problems:
        raise ProvisioningError("role is not at the approved baseline: " + "; ".join(problems))


def verify(owner: SecretValue, access: AppAccess) -> list[str]:
    """Return every deviation from the approved baseline. Changes nothing."""
    with owner_connection(owner, MAINTENANCE_DATABASE) as db:
        attributes = db.execute(
            "SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, rolreplication, "
            "rolbypassrls FROM pg_roles WHERE rolname = %s",
            (access.role,),
        ).fetchone()
        if attributes is None:
            return [f"role {access.role} does not exist"]
        if not _exists(db, "SELECT 1 FROM pg_database WHERE datname = %s", access.database):
            return [f"database {access.database} does not exist"]

    problems: list[str] = []
    if attributes != (True, False, False, False, False, False):
        problems.append("role has administrative attributes or cannot log in")

    with owner_connection(owner, access.database) as db:
        problems.extend(effective_setting_problems(db))

        def names(query: str, **values: str) -> list[str]:
            rows = db.execute(query, {"role": access.role, **values}).fetchall()  # type: ignore[arg-type]
            return sorted(str(row[0]) for row in rows)

        if names(
            "SELECT m.roleid::regrole FROM pg_auth_members m "
            "WHERE m.member = %(role)s::regrole"
        ):
            problems.append("role is a member of another role")
        if names(
            "SELECT DISTINCT classid::regclass FROM pg_shdepend "
            "WHERE refobjid = %(role)s::regrole AND deptype = 'o'"
        ):
            problems.append("role owns database objects")
        if names(
            "SELECT datname FROM pg_database WHERE datallowconn "
            "AND has_database_privilege(%(role)s, oid, 'CONNECT')"
        ) != [access.database]:
            problems.append("role can connect to other databases, or not to its own")
        if names(
            "SELECT datname FROM pg_database "
            "WHERE has_database_privilege(%(role)s, oid, 'CREATE') "
            "OR (datname = %(database)s AND has_database_privilege(%(role)s, oid, 'TEMP'))",
            database=access.database,
        ):
            problems.append("role can create schemas or temporary tables")
        user_schemas = "nspname !~ '^pg_' AND nspname <> 'information_schema'"
        if names(
            f"SELECT nspname FROM pg_namespace WHERE {user_schemas} "
            "AND has_schema_privilege(%(role)s, oid, 'USAGE')"
        ) != [access.schema]:
            problems.append(f"role can use schemas other than {access.schema}, or not that one")
        if names(
            f"SELECT nspname FROM pg_namespace WHERE {user_schemas} "
            "AND has_schema_privilege(%(role)s, oid, 'CREATE')"
        ):
            problems.append("role can create objects in a schema")
        if names(
            "SELECT c.oid::regclass FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            f"WHERE {user_schemas} AND c.relkind IN ('r', 'p', 'v', 'm', 'f') "
            "AND has_table_privilege(%(role)s, c.oid, 'TRUNCATE, REFERENCES, TRIGGER, MAINTAIN')"
        ):
            problems.append("role has table privileges beyond reading and writing rows")

        if names(
            "SELECT c.oid::regclass FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = 'case_id' "
            f"WHERE {user_schemas} AND c.relkind IN ('r', 'p') AND NOT c.relrowsecurity"
        ):
            problems.append("a table with case data has no row-level security")
        if names(
            "SELECT c.oid::regclass FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            f"WHERE {user_schemas} AND c.relname = 'audit_events' AND ("
            "has_any_column_privilege(%(role)s, c.oid, 'UPDATE') "
            "OR has_table_privilege(%(role)s, c.oid, 'DELETE'))"
        ):
            problems.append("role can change audit events")

    try:
        check_login(access)
    except PostgresSetupError as exc:
        problems.append(str(exc))
    return problems


def rotate_app_password(owner: SecretValue, access: AppAccess) -> None:
    """Give the role a new password and swap the credential file once it works.

    The new secret is saved beside the old one first. If the run is interrupted
    at any point, running it again finishes with that same pending secret.
    """
    if not access.pending_secret_file.is_file():
        save_protected_secret(access.pending_secret_file, _new_password())
    with owner_connection(owner, MAINTENANCE_DATABASE) as db:
        _set_password(db, "ALTER ROLE {} PASSWORD {}", access, access.pending_secret_file)
    check_login(access, access.pending_secret_file)
    os.replace(access.pending_secret_file, access.secret_file)
    logger.info("rotated the password of role %s", access.role)


def create_admin(
    owner: SecretValue, access: AppAccess, username: str, display_name: str, password: str
) -> None:
    """Add an administrator without needing one: the first, or if all are locked out."""
    check_new_password(password, username.strip())
    password_hash = Passwords().hash(password)
    with owner_connection(owner, access.database) as db, db.transaction():
        user_id = insert_user(
            db, username, display_name, Role.ADMINISTRATOR, password_hash, must_change=False
        )
        # No application user did this, so the event has no actor.
        audit.record(
            db, computer_name=platform.node() or "unknown", action="ADMIN_CREATED_BY_OWNER",
            target_type="user", target_id=user_id,
        )


def _ask_for_admin() -> tuple[str, str, str]:
    """The password is typed twice, is not shown, and is never an argument."""
    username = input("Username: ")
    display_name = input("Full name: ")
    password = getpass.getpass("Password: ")
    if getpass.getpass("Repeat password: ") != password:
        raise ProvisioningError("the passwords do not match")
    return username, display_name, password


def first_broken_audit_event(owner: SecretValue, access: AppAccess) -> int | None:
    """Return the sequence number where the audit hash chain first fails, if any.

    Detects edited, removed or inserted entries. It cannot detect that the newest
    entries were cut off, or a chain fully rebuilt by someone with owner access.
    """
    with owner_connection(owner, access.database) as db:
        row = db.execute(
            "SELECT position FROM (SELECT e.seq, row_number() OVER w AS position, e.entry_hash, "
            "app.audit_entry_hash(e) AS expected_hash, e.prev_hash, "
            "lag(e.entry_hash, 1, repeat('0', 64)) OVER w AS expected_prev "
            "FROM app.audit_events e WINDOW w AS (ORDER BY e.seq)) chain "
            "WHERE seq <> position OR entry_hash <> expected_hash OR prev_hash <> expected_prev "
            "ORDER BY position LIMIT 1"
        ).fetchone()
    return row[0] if row is not None else None


def check_login(access: AppAccess, secret_file: Path | None = None) -> None:
    """Prove the stored credential logs in to the application database."""
    password = load_protected_secret(secret_file or access.secret_file)
    try:
        psycopg.connect(**connection_parameters(access.role, access.database, password)).close()
    except psycopg.Error as exc:
        raise ProvisioningError(
            f"role {access.role} cannot log in with its stored credential ({type(exc).__name__})"
        ) from None


def _new_password() -> SecretValue:
    return SecretValue(secrets.token_urlsafe(32))


def _exists(db: psycopg.Connection, query: str, value: str) -> bool:
    return db.execute(query, (value,)).fetchone() is not None  # type: ignore[arg-type]


def _set_password(
    db: psycopg.Connection, statement: str, access: AppAccess, secret_file: Path
) -> None:
    """Send only the SCRAM verifier, so the server never sees the password."""
    password = load_protected_secret(secret_file)
    verifier = db.pgconn.encrypt_password(
        password.reveal().encode(), access.role.encode(), b"scram-sha-256"
    ).decode()
    with db.transaction():
        # Keep the verifier out of the server log even if the statement fails.
        db.execute("SET LOCAL log_statement = 'none'")
        db.execute("SET LOCAL log_min_error_statement = 'panic'")
        db.execute(
            sql.SQL(statement).format(sql.Identifier(access.role), sql.Literal(verifier))  # type: ignore[arg-type]
        )


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.db.admin")
    parser.add_argument("command", choices=(
        "first-run", "provision", "migrate", "create-admin", "verify", "verify-audit", "rotate-app-password"
    ))
    parser.add_argument(
        "--allow-destructive", action="store_true",
        help="with migrate: permit statements that delete data; back up first",
    )
    arguments = parser.parse_args()
    command = arguments.command
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    paths = default_paths()
    access = AppAccess(paths.app_secret_file)
    try:
        with instance_lock(paths.lock_file):
            return _run(command, paths, access, arguments.allow_destructive)
    except PostgresSetupError as exc:
        logger.error("%s failed: %s", command, exc)
        return 1


def _run(
    command: str, paths: PostgresPaths, access: AppAccess, allow_destructive: bool
) -> int:
    if command == "first-run" and needs_setup(paths):
        create_cluster(paths)
    lifecycle = PostgresLifecycle(paths)
    try:
        lifecycle.start()
        owner = load_protected_secret(paths.owner_secret_file)
        if command in ("first-run", "provision"):
            provision(owner, access)
        elif command == "rotate-app-password":
            rotate_app_password(owner, access)
        if command in ("first-run", "migrate"):
            with owner_connection(owner, access.database) as db:
                applied = migrate(
                    db, load_migrations(), access.role,
                    allow_destructive=allow_destructive and command == "migrate",
                )
            logger.info("%d migration(s) applied", len(applied))
        elif command == "create-admin":
            try:
                create_admin(owner, access, *_ask_for_admin())
            except (Conflict, WeakPassword) as exc:
                raise ProvisioningError(str(exc)) from None
            logger.info("administrator created")
        elif command == "verify-audit":
            broken = first_broken_audit_event(owner, access)
            if broken is not None:
                logger.error("audit log hash chain is broken at entry %d", broken)
                return 1
            logger.info("audit log hash chain is intact")
        problems = verify(owner, access)
        for problem in problems:
            logger.error("%s", problem)
        if not problems:
            logger.info("role %s matches the approved baseline", access.role)
        return 1 if problems else 0
    finally:
        lifecycle.shutdown()


if __name__ == "__main__":
    sys.exit(main())
