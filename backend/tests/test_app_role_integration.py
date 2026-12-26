"""Role tests against the real local PostgreSQL server.

Skipped unless TN_PG_INTEGRATION=1, because they start the real cluster. Run
them from a normal terminal so the real data folder is used:

    $env:TN_PG_INTEGRATION = '1'
    .venv\\Scripts\\python.exe -m unittest tests.test_app_role_integration -v

Everything destructive happens in a throwaway role and database with random
names, dropped at the end. The real role and its credential are only read.
"""

from __future__ import annotations

import logging
import os
import secrets
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import psycopg
from psycopg import sql

from app.db import config_check
from app.db import pool as pool_module
from app.db.connection import APP_ROLE, connection_parameters
from app.db.credentials import SecretValue, load_protected_secret, save_protected_secret
from app.db.errors import ConfigError, DatabasePoolError, ProvisioningError
from app.db.lifecycle import PostgresLifecycle
from app.db.paths import default_paths

ENABLED = os.environ.get("TN_PG_INTEGRATION") == "1"

if ENABLED:
    from app.db import admin

PATHS = default_paths() if ENABLED else None
OWNER: SecretValue
ACCESS: admin.AppAccess  # noqa: F821 - annotation only
ISSUED: list[str] = []  # every password the tests caused to exist


@unittest.skipUnless(ENABLED, "set TN_PG_INTEGRATION=1 to test against real PostgreSQL")
class RoleTestCase(unittest.TestCase):
    def owner(self, database: str | None = None):  # type: ignore[no-untyped-def]
        return admin.owner_connection(OWNER, database or ACCESS.database)

    def app(self, database: str | None = None) -> psycopg.Connection:
        password = load_protected_secret(ACCESS.secret_file)
        return psycopg.connect(
            **connection_parameters(ACCESS.role, database or ACCESS.database, password),
            autocommit=True,
        )

    def assert_denied(self, *statements: str) -> None:
        with self.app() as db:
            for statement in statements:
                with self.subTest(statement):
                    with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                        db.execute(statement)  # type: ignore[arg-type]


def setUpModule() -> None:
    global OWNER, ACCESS
    if not ENABLED:
        return
    lifecycle = PostgresLifecycle(PATHS)
    lifecycle.start()
    unittest.addModuleCleanup(lifecycle.shutdown)
    OWNER = load_protected_secret(PATHS.owner_secret_file)
    tmp = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(tmp.cleanup)
    suffix = secrets.token_hex(4)
    ACCESS = admin.AppAccess(
        Path(tmp.name) / "db-app.secret", role=f"tnpg_test_{suffix}", database=f"tn_test_{suffix}"
    )
    unittest.addModuleCleanup(_drop_throwaway)
    admin.provision(OWNER, ACCESS)
    ISSUED.append(load_protected_secret(ACCESS.secret_file).reveal())
    with admin.owner_connection(OWNER, ACCESS.database) as db:
        # Stand-ins for tables a later migration would create.
        db.execute("CREATE TABLE app.log (id bigserial PRIMARY KEY, note text)")
        db.execute("CREATE TABLE app.editable (id int PRIMARY KEY, note text)")
        db.execute(
            sql.SQL("GRANT UPDATE, DELETE ON app.editable TO {}").format(sql.Identifier(ACCESS.role))
        )
        db.execute("CREATE SCHEMA other")
        db.execute("CREATE TABLE other.private (id int)")
        db.execute("CREATE FUNCTION app.owner_only() RETURNS int LANGUAGE sql AS 'SELECT 1'")


def _drop_throwaway() -> None:
    with admin.owner_connection(OWNER, admin.MAINTENANCE_DATABASE) as db:
        db.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(ACCESS.database))
        )
        db.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(ACCESS.role)))


class AppRolePermissionTests(RoleTestCase):
    def test_connects_to_its_own_database_as_itself(self) -> None:
        with self.app() as db:
            row = db.execute("SELECT current_user, current_database(), current_schema()").fetchone()
        self.assertEqual(row, (ACCESS.role, ACCESS.database, "app"))

    def test_new_tables_can_be_read_and_appended_without_a_specific_grant(self) -> None:
        with self.app() as db:
            db.execute("INSERT INTO log (note) VALUES ('தமிழ்')")
            self.assertIn(("தமிழ்",), db.execute("SELECT note FROM log").fetchall())

    def test_new_tables_are_not_editable_by_default(self) -> None:
        self.assert_denied(
            "UPDATE app.log SET note = 'x'", "DELETE FROM app.log", "TRUNCATE app.log"
        )

    def test_an_explicit_grant_allows_update_and_delete_on_that_table(self) -> None:
        with self.app() as db:
            db.execute("INSERT INTO editable VALUES (1, 'a')")
            self.assertEqual(db.execute("UPDATE editable SET note = 'b'").rowcount, 1)
            self.assertEqual(db.execute("DELETE FROM editable").rowcount, 1)

    def test_cannot_administer_roles_or_databases(self) -> None:
        self.assert_denied(
            "CREATE ROLE intruder",
            f"ALTER ROLE {ACCESS.role} SUPERUSER",
            f"ALTER ROLE {ACCESS.role} CREATEROLE",
            f"ALTER ROLE {APP_ROLE} PASSWORD 'x'",
            "ALTER ROLE tnpg_owner PASSWORD 'x'",
            "DROP ROLE tnpg_owner",
            f"GRANT tnpg_owner TO {ACCESS.role}",
            "SET ROLE tnpg_owner",
            "SET SESSION AUTHORIZATION tnpg_owner",
            "CREATE DATABASE intruder",
            "DROP DATABASE postgres",
            "ALTER SYSTEM SET log_statement = 'all'",
        )

    def test_cannot_change_the_schema(self) -> None:
        self.assert_denied(
            "CREATE SCHEMA intruder",
            "CREATE TABLE app.intruder (id int)",
            "CREATE TABLE public.intruder (id int)",
            "CREATE TEMP TABLE intruder (id int)",
            "ALTER TABLE app.log ADD COLUMN x int",
            "ALTER TABLE app.log DISABLE TRIGGER ALL",
            "DROP TABLE app.log",
            "CREATE INDEX ON app.log (note)",
            "DROP SCHEMA app CASCADE",
            "ALTER DEFAULT PRIVILEGES FOR ROLE tnpg_owner GRANT ALL ON TABLES TO PUBLIC",
            "CREATE EXTENSION file_fdw",
        )

    def test_cannot_reach_other_schemas_password_hashes_files_or_programs(self) -> None:
        self.assert_denied(
            "SELECT * FROM other.private",
            "SELECT app.owner_only()",
            "SELECT rolpassword FROM pg_authid",
            "SELECT pg_read_file('pg_hba.conf')",
            "COPY app.log TO PROGRAM 'whoami'",
            "COPY app.log FROM 'C:/Windows/win.ini'",
        )

    def test_cannot_connect_to_any_other_database(self) -> None:
        for name in ("postgres", "template1"):
            with self.subTest(name):
                with self.assertRaises(psycopg.OperationalError) as caught:
                    self.app(name).close()
                self.assertIn("permission denied for database", str(caught.exception))


class ProvisioningTests(RoleTestCase):
    def stored_verifier(self, role: str) -> str:
        with self.owner() as db:
            row = db.execute("SELECT rolpassword FROM pg_authid WHERE rolname = %s", (role,)).fetchone()
        assert row is not None
        return row[0]

    def test_repeating_provisioning_changes_neither_password_nor_file(self) -> None:
        before = (self.stored_verifier(ACCESS.role), ACCESS.secret_file.read_bytes())
        admin.provision(OWNER, ACCESS)
        self.assertEqual((self.stored_verifier(ACCESS.role), ACCESS.secret_file.read_bytes()), before)

    def test_existing_role_without_its_file_is_refused_not_reset(self) -> None:
        before = self.stored_verifier(ACCESS.role)
        aside = ACCESS.secret_file.with_name("aside")
        ACCESS.secret_file.rename(aside)
        try:
            with self.assertRaises(ProvisioningError):
                admin.provision(OWNER, ACCESS)
            self.assertFalse(ACCESS.secret_file.exists())
        finally:
            aside.rename(ACCESS.secret_file)
        self.assertEqual(self.stored_verifier(ACCESS.role), before)

    def test_interrupted_first_run_resumes_with_the_saved_secret(self) -> None:
        role = f"{ACCESS.role}_b"
        saved = admin.AppAccess(
            ACCESS.secret_file.with_name("resume.secret"), role=role, database=f"{ACCESS.database}_b"
        )
        save_protected_secret(saved.secret_file, SecretValue("resume-" + secrets.token_hex(8)))
        before = saved.secret_file.read_bytes()

        def drop() -> None:
            with self.owner(admin.MAINTENANCE_DATABASE) as db:
                name = sql.Identifier(saved.database)
                db.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
                db.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))

        self.addCleanup(drop)
        admin.provision(OWNER, saved)
        self.assertEqual(saved.secret_file.read_bytes(), before)
        self.assertEqual(admin.verify(OWNER, saved), [])

    def test_rotation_replaces_the_password_and_resumes_if_interrupted(self) -> None:
        old = load_protected_secret(ACCESS.secret_file)
        with mock.patch.object(admin.os, "replace", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                admin.rotate_app_password(OWNER, ACCESS)
        pending = load_protected_secret(ACCESS.pending_secret_file).reveal()
        admin.rotate_app_password(OWNER, ACCESS)
        ISSUED.append(pending)
        self.assertEqual(load_protected_secret(ACCESS.secret_file).reveal(), pending)
        self.assertFalse(ACCESS.pending_secret_file.exists())
        self.assertEqual(admin.verify(OWNER, ACCESS), [])
        with self.assertRaises(psycopg.OperationalError):
            psycopg.connect(**connection_parameters(ACCESS.role, ACCESS.database, old)).close()

    def test_verify_reports_drift_and_provision_repairs_it(self) -> None:
        role, database = sql.Identifier(ACCESS.role), sql.Identifier(ACCESS.database)
        with self.owner() as db:
            db.execute(sql.SQL("ALTER ROLE {} CREATEDB").format(role))
            db.execute(sql.SQL("GRANT CREATE ON SCHEMA app TO {}").format(role))
            db.execute(sql.SQL("GRANT TEMP ON DATABASE {} TO PUBLIC").format(database))
            db.execute("GRANT CONNECT ON DATABASE postgres TO PUBLIC")
        self.assertGreaterEqual(len(admin.verify(OWNER, ACCESS)), 4)
        admin.provision(OWNER, ACCESS)
        self.assertEqual(admin.verify(OWNER, ACCESS), [])


class SecretLeakTests(RoleTestCase):
    def test_values_from_failed_queries_do_not_reach_the_server_log(self) -> None:
        marker = "CASE-DATA-" + secrets.token_hex(6)
        with self.owner() as db:
            db.execute("CREATE TABLE app.strict (note text UNIQUE, n int CHECK (n > 0))")
        failures = 0
        with self.app() as db:
            db.execute("INSERT INTO strict VALUES (%s, 1)", (marker,))
            for statement, values in (
                ("SELECT %s::int", (marker,)),  # value in the message
                ("INSERT INTO strict VALUES (%s, 1)", (marker,)),  # value in the detail: key
                ("INSERT INTO strict VALUES (%s, -1)", (marker + "b",)),  # detail: whole row
                (f"SELECT '{marker}'::int", None),  # value in the statement itself
            ):
                with self.assertRaises(psycopg.Error):
                    db.execute(statement, values)  # type: ignore[arg-type]
                failures += 1
        self.assertEqual(failures, 4)
        # A failed login is still logged, which also proves everything before it was flushed.
        probe = f"nobody_{secrets.token_hex(4)}"
        with self.assertRaises(psycopg.OperationalError):
            psycopg.connect(**connection_parameters(probe, ACCESS.database, SecretValue("x")))
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            text = b"".join(path.read_bytes() for path in PATHS.log_dir.glob("*.log"))
            if probe.encode() in text:
                break
            time.sleep(0.2)
        self.assertIn(probe.encode(), text, "failed logins must stay visible")
        self.assertNotIn(marker.encode(), text)

    def test_pool_refuses_a_server_with_unsafe_settings(self) -> None:
        expected = {"log_min_messages": "warning"}
        with (
            mock.patch.dict(config_check.REQUIRED_SETTINGS, expected),
            self.assertRaises(ConfigError),
        ):
            pool_module.open_pool(load_protected_secret(PATHS.app_secret_file))

    def test_pool_sessions_have_time_limits(self) -> None:
        pool = pool_module.open_pool(load_protected_secret(PATHS.app_secret_file))
        try:
            with pool.connection() as db:
                limits = [
                    db.execute(f"SHOW {name}").fetchone()[0]  # type: ignore[arg-type, index]
                    for name in ("statement_timeout", "lock_timeout", "idle_in_transaction_session_timeout")
                ]
        finally:
            pool.close()
        self.assertEqual(limits, ["1min", "10s", "1min"])

    def test_wrong_password_fails_safely_without_revealing_it(self) -> None:
        wrong = SecretValue("WRONG-" + secrets.token_hex(8))
        with (
            mock.patch.object(pool_module, "APP_ROLE", ACCESS.role),
            mock.patch.object(pool_module, "APP_DATABASE", ACCESS.database),
            self.assertLogs(level=logging.DEBUG) as captured,
            self.assertRaises(DatabasePoolError) as caught,
        ):
            pool_module.open_pool(wrong, timeout=2.0)
        everything = str(caught.exception) + "\n".join(captured.output)
        self.assertNotIn(wrong.reveal(), everything)
        self.assertNotIn("tnpg_owner", everything, "the owner must not be tried")

    def test_owner_errors_do_not_quote_the_failing_statement(self) -> None:
        with self.assertRaises(ProvisioningError) as caught:
            with self.owner() as db:
                db.execute("SELECT 'STATEMENT-TEXT' FROM missing_table")
        self.assertNotIn("STATEMENT-TEXT", str(caught.exception))

    def test_no_password_or_verifier_is_in_the_server_logs_or_app_folder(self) -> None:
        known = [*ISSUED, OWNER.reveal(), load_protected_secret(PATHS.app_secret_file).reveal()]
        needles = [value.encode() for value in known]
        app_folder = PATHS.log_dir.parent
        checked = 0
        for path in [*app_folder.rglob("*"), *ACCESS.secret_file.parent.rglob("*")]:
            if not path.is_file():
                continue
            try:
                content = path.read_bytes()
            except PermissionError:
                continue  # postmaster.pid and similar are locked by the running server
            checked += 1
            for needle in needles:
                self.assertNotIn(needle, content, f"plaintext password in {path.name}")
            if path.parent == PATHS.log_dir:
                self.assertNotIn(b"SCRAM-SHA-256$", content, f"password verifier in {path.name}")
        self.assertGreater(checked, 100)


class RealRoleTests(RoleTestCase):
    """The provisioned tnpg_app role. Reads only."""

    def test_real_role_matches_the_baseline(self) -> None:
        self.assertEqual(admin.verify(OWNER, admin.AppAccess(PATHS.app_secret_file)), [])

    def test_running_sidecar_uses_only_the_restricted_role(self) -> None:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        from check_sidecar import Sidecar

        sidecar = Sidecar()
        try:
            self.assertEqual(sidecar.get({"X-Sidecar-Token": sidecar.ready["token"]}), 200)
            self.assertEqual(sidecar.get({}), 401)
            with self.owner() as db:
                sessions = db.execute(
                    "SELECT DISTINCT usename, datname FROM pg_stat_activity "
                    "WHERE backend_type = 'client backend' AND pid <> pg_backend_pid()"
                ).fetchall()
            blocked = subprocess.run(
                [sys.executable, "-m", "app.db.admin", "verify"],
                cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=60,
            )
        finally:
            code = sidecar.close()
        self.assertEqual(sessions, [("tnpg_app", "tn_investigation")])
        self.assertEqual(blocked.returncode, 1)
        self.assertIn("another NIRIKSHA process", blocked.stderr)
        self.assertEqual(code, 0)
        with self.owner() as db:  # the sidecar did not start this server, so it is still up
            self.assertIsNotNone(db.execute("SELECT 1").fetchone())


if __name__ == "__main__":
    unittest.main()
