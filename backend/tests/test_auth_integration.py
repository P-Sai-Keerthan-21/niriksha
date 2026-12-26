"""Login, lock and user management over HTTP, on a throwaway PostgreSQL database."""

from __future__ import annotations

import contextlib
import secrets
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock
from uuid import UUID

from fastapi.testclient import TestClient
from psycopg import errors
from psycopg_pool import ConnectionPool

from app import api
from app.auth import users
from app.auth.sessions import SessionStore
from app.db import admin
from app.db.credentials import SecretValue, load_protected_secret
from app.db.errors import ProvisioningError
from app.db.lifecycle import PostgresLifecycle
from app.db.migrate import load_migrations, migrate
from app.db.paths import default_paths
from app.db.session import user_transaction
from app.investigation.access import require_role
from app.security import TOKEN_HEADER, new_launch_token
from tests.fixtures import FakeClock
from tests.pg_support import ENABLED, SKIP_REASON, throwaway_database
from tests.test_investigation_integration import open_app_pool

OWNER: SecretValue
ACCESS: admin.AppAccess
POOL: ConnectionPool
FIRST = "synthetic lamp river 42"
SECOND = "different kettle orbit 77"
ADMIN_PASSWORD = "admin's garden bicycle 19"


def setUpModule() -> None:
    global OWNER, ACCESS, POOL
    if not ENABLED:
        return
    paths = default_paths()
    lifecycle = PostgresLifecycle(paths)
    lifecycle.start()
    unittest.addModuleCleanup(lifecycle.shutdown)
    OWNER = load_protected_secret(paths.owner_secret_file)
    ACCESS = unittest.enterModuleContext(throwaway_database(OWNER))
    with admin.owner_connection(OWNER, ACCESS.database) as db:
        migrate(db, load_migrations(), ACCESS.role)
    POOL = open_app_pool(ACCESS)
    unittest.addModuleCleanup(POOL.close)


@unittest.skipUnless(ENABLED, SKIP_REASON)
class AuthTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FakeClock()
        self.launch()
        self.admin_name = f"admin-{secrets.token_hex(5)}"
        admin.create_admin(OWNER, ACCESS, self.admin_name, "Synthetic Admin", ADMIN_PASSWORD)
        self.admin = self.login(self.admin_name, ADMIN_PASSWORD)

    def launch(self) -> None:
        """A fresh sidecar: new launch token, no sessions, same database."""
        runtime = mock.Mock(pool=POOL)
        token = new_launch_token()
        store = SessionStore(self.clock)
        real = api.build_services
        # Documents and exports must not land in the real program folder.
        own = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(own.cleanup)
        self.own_folder = Path(own.name)
        with (mock.patch.object(api, "build_services", lambda pool: real(pool, store)),
              mock.patch.object(api, "app_folder", lambda: self.own_folder)):
            http = TestClient(api.create_app(runtime, token), base_url="http://127.0.0.1",
                              headers={TOKEN_HEADER: token.reveal()})
            http.__enter__()
        self.addCleanup(http.__exit__, None, None, None)
        self.http = http

    def try_login(self, username: str, password: str):  # type: ignore[no-untyped-def]
        return self.http.post("/auth/login", json={"username": username, "password": password})

    def login(self, username: str, password: str) -> dict[str, str]:
        response = self.try_login(username, password)
        self.assertEqual(response.status_code, 200, response.text)
        return {"Authorization": f"Bearer {response.json()['session_token']}"}

    def call(self, session: dict[str, str], method: str, path: str, /, **body: object):  # type: ignore[no-untyped-def]
        return self.http.request(method, path, headers=session, json=body or None)

    def expect(self, code: int, session: dict[str, str], method: str, path: str, /, **body: object):  # type: ignore[no-untyped-def]
        response = self.call(session, method, path, **body)
        self.assertEqual(response.status_code, code, response.text)
        return response.json() if response.content else None

    def new_user(self, role: str = "IO", *, ready: bool = True) -> tuple[str, str]:
        name = f"user-{secrets.token_hex(5)}"
        user_id = self.expect(201, self.admin, "POST", "/admin/users", username=name,
                              display_name="Synthetic Officer", role=role, temporary_password=FIRST)["id"]
        if ready:
            session = self.login(name, FIRST)
            self.expect(204, session, "POST", "/auth/password", current_password=FIRST, new_password=SECOND)
        return name, user_id

    def events(self, action: str) -> list[tuple]:  # type: ignore[type-arg]
        with admin.owner_connection(OWNER, ACCESS.database) as db:
            return db.execute("SELECT outcome, actor_id::text, target_id::text FROM app.audit_events "
                              "WHERE action = %s ORDER BY seq", (action,)).fetchall()

    def owner_sql(self, statement: str, *values: object) -> None:
        with admin.owner_connection(OWNER, ACCESS.database) as db:
            db.execute(statement, values)  # type: ignore[arg-type]


class LoginTests(AuthTestCase):
    def test_login_returns_the_user_and_logout_ends_the_session(self) -> None:
        name, user_id = self.new_user()
        response = self.try_login(name.upper(), SECOND)  # usernames ignore case
        state = response.json()["session"]
        self.assertEqual((state["user_id"], state["username"], state["role"], state["locked"],
                          state["must_change_password"], state["idle_lock_minutes"]),
                         (user_id, name, "IO", False, False, 30))
        session = {"Authorization": f"Bearer {response.json()['session_token']}"}
        self.expect(200, session, "GET", "/auth/session")
        self.expect(204, session, "POST", "/auth/logout")
        self.expect(401, session, "GET", "/auth/session")
        self.assertEqual(self.events("LOGIN")[-1], ("SUCCESS", user_id, user_id))
        self.assertEqual(self.events("LOGOUT")[-1], ("SUCCESS", user_id, user_id))

    def test_all_refusals_look_the_same_and_failures_are_audited(self) -> None:
        name, user_id = self.new_user()
        inactive, inactive_id = self.new_user()
        self.expect(204, self.admin, "POST", f"/admin/users/{inactive_id}/active", active=False)
        answers = {self.try_login(*pair).text for pair in (
            (name, "wrong password here"), ("nobody-at-all", SECOND), (inactive, SECOND))}
        self.assertEqual(len(answers), 1)
        # Not proven to be the user, so the account is the target and there is no actor.
        self.assertEqual(self.events("LOGIN")[-3:], [
            ("FAILED", None, user_id), ("FAILED", None, None), ("FAILED", None, inactive_id)])

    def test_repeated_failures_impose_a_wait_that_survives_a_restart(self) -> None:
        name, user_id = self.new_user()
        for _ in range(5):
            self.assertEqual(self.try_login(name, "wrong password here").status_code, 401)
        self.assertEqual(self.try_login(name, SECOND).status_code, 401, "correct, but must wait")
        self.launch()
        self.assertEqual(self.try_login(name, SECOND).status_code, 401)
        self.owner_sql("UPDATE app.user_credentials SET locked_until = now() WHERE user_id = %s", user_id)
        self.login(name, SECOND)
        self.assertEqual(self.try_login(name, "wrong password here").status_code, 401)
        self.login(name, SECOND)  # the count restarted after the success

    def test_parallel_guesses_cannot_pass_the_limit(self) -> None:
        name, user_id = self.new_user()
        threads = [threading.Thread(target=self.try_login, args=(name, f"wrong guess {n}")) for n in range(12)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
        with admin.owner_connection(OWNER, ACCESS.database) as db:
            count = db.execute("SELECT failed_attempts FROM app.user_credentials WHERE user_id = %s", (user_id,)).fetchone()
        self.assertEqual(count, (5,), "every guess after the fifth must be turned away unchecked")

    def test_restart_ends_every_session(self) -> None:
        session = self.login(self.admin_name, ADMIN_PASSWORD)
        self.launch()
        self.expect(401, session, "GET", "/auth/session")


class LockTests(AuthTestCase):
    def test_idle_session_locks_the_backend_until_the_password_is_given(self) -> None:
        self.clock.now += 29 * 60
        self.expect(200, self.admin, "GET", "/admin/users")  # activity restarts the period
        self.clock.now += 29 * 60
        self.expect(200, self.admin, "GET", "/admin/users")
        self.clock.now += 30 * 60
        self.assertEqual(self.expect(423, self.admin, "GET", "/admin/users")["code"], "session_locked")
        self.assertTrue(self.expect(200, self.admin, "GET", "/auth/session")["locked"])
        self.expect(401, self.admin, "POST", "/auth/unlock", password="wrong password here")
        self.expect(423, self.admin, "GET", "/admin/users")
        self.expect(204, self.admin, "POST", "/auth/unlock", password=ADMIN_PASSWORD)
        self.expect(200, self.admin, "GET", "/admin/users")
        self.assertEqual([e[0] for e in self.events("SESSION_UNLOCKED")[-2:]], ["FAILED", "SUCCESS"])

    def test_polling_the_session_does_not_keep_it_open(self) -> None:
        for _ in range(30):
            self.clock.now += 60
            state = self.expect(200, self.admin, "GET", "/auth/session")
        self.assertTrue(state["locked"])

    def test_screens_that_refresh_themselves_do_not_keep_it_open(self) -> None:
        name, _ = self.new_user()
        officer = self.login(name, SECOND)
        for _ in range(29):
            self.clock.now += 60
            self.expect(200, officer, "GET", "/assistant/status")
        self.clock.now += 60
        self.expect(423, officer, "GET", "/assistant/status")
        self.expect(423, officer, "GET", "/cases")

    def test_manual_lock_and_configurable_period(self) -> None:
        self.expect(204, self.admin, "POST", "/auth/lock")
        self.expect(423, self.admin, "POST", "/auth/password", current_password=ADMIN_PASSWORD, new_password=SECOND)
        self.expect(204, self.admin, "POST", "/auth/unlock", password=ADMIN_PASSWORD)
        self.addCleanup(self.owner_sql, "UPDATE app.settings SET value = 30 WHERE key = 'idle_lock_minutes'")
        for bad in (0, 481, -5):
            self.expect(409, self.admin, "POST", "/admin/settings/idle-lock", minutes=bad)
        self.expect(204, self.admin, "POST", "/admin/settings/idle-lock", minutes=2)
        self.clock.now += 119
        self.expect(200, self.admin, "GET", "/admin/users")
        self.clock.now += 120
        self.expect(423, self.admin, "GET", "/admin/users")

    def test_unlock_attempts_are_limited_too(self) -> None:
        self.expect(204, self.admin, "POST", "/auth/lock")
        for _ in range(5):
            self.expect(401, self.admin, "POST", "/auth/unlock", password="wrong password here")
        self.expect(401, self.admin, "POST", "/auth/unlock", password=ADMIN_PASSWORD)


class UserManagementTests(AuthTestCase):
    def test_temporary_password_must_be_replaced_first(self) -> None:
        name, _ = self.new_user("ADMIN", ready=False)
        session = self.login(name, FIRST)
        self.assertEqual(self.expect(403, session, "GET", "/admin/users")["code"], "password_change_required")
        for new, status in ((FIRST, 422), ("short", 422)):
            self.expect(status, session, "POST", "/auth/password", current_password=FIRST, new_password=new)
        self.expect(401, session, "POST", "/auth/password", current_password="not the one", new_password=SECOND)
        other = self.login(name, FIRST)
        self.expect(204, session, "POST", "/auth/password", current_password=FIRST, new_password=SECOND)
        self.expect(200, session, "GET", "/admin/users")
        self.expect(401, other, "GET", "/auth/session")
        self.assertEqual(self.try_login(name, FIRST).status_code, 401)

    def test_officers_are_refused_every_admin_operation(self) -> None:
        name, user_id = self.new_user()
        officer = self.login(name, SECOND)
        for method, path, body in (
            ("GET", "/admin/users", {}),
            ("POST", "/admin/users", {"username": "x-y-z", "display_name": "X", "role": "ADMIN", "temporary_password": FIRST}),
            ("POST", f"/admin/users/{user_id}/active", {"active": True}),
            ("POST", f"/admin/users/{user_id}/password", {"temporary_password": FIRST}),
            ("POST", "/admin/settings/idle-lock", {"minutes": 400}),
        ):
            with self.subTest(path):
                self.assertEqual(self.expect(403, officer, method, path, **body)["code"], "not_permitted")
        # The database refuses as well, without the backend's checks.
        for statement in (
            "INSERT INTO app.users (username, display_name, role) VALUES ('intruder', 'x', 'ADMIN')",
            f"INSERT INTO app.user_credentials (user_id, password_hash, must_change) VALUES ('{user_id}', '$argon2id$x', false)",
        ):
            with self.subTest(statement[:40]), self.assertRaises(errors.InsufficientPrivilege):
                with user_transaction(POOL, UUID(user_id)) as db:
                    db.execute(statement)
        with user_transaction(POOL, UUID(user_id)) as db:
            self.assertEqual(db.execute("UPDATE app.settings SET value = 400").rowcount, 0)
            self.assertEqual(db.execute("UPDATE app.users SET is_active = false").rowcount, 0)
            self.assertEqual(db.execute("SELECT count(*) FROM app.user_credentials").fetchone(), (1,))
        with user_transaction(POOL, None) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM app.user_credentials").fetchone(), (0,))

    def test_deactivation_and_reset_end_sessions_at_once(self) -> None:
        name, user_id = self.new_user()
        session = self.login(name, SECOND)
        self.expect(204, self.admin, "POST", f"/admin/users/{user_id}/active", active=False)
        self.expect(401, session, "GET", "/auth/session")
        self.expect(204, self.admin, "POST", f"/admin/users/{user_id}/active", active=True)
        session = self.login(name, SECOND)
        for _ in range(5):
            self.try_login(name, "wrong password here")
        self.expect(204, self.admin, "POST", f"/admin/users/{user_id}/password", temporary_password=FIRST)
        self.expect(401, session, "GET", "/auth/session")
        self.assertEqual(self.try_login(name, SECOND).status_code, 401)
        state = self.try_login(name, FIRST).json()["session"]  # the wait was cleared too
        self.assertTrue(state["must_change_password"])

    def test_invalid_or_duplicate_users_are_refused(self) -> None:
        name, _ = self.new_user()
        base = {"username": "new-name", "display_name": "X", "role": "IO", "temporary_password": FIRST}
        for change, status in (({"username": name}, 409), ({"username": "a b"}, 409), ({"role": "ROOT"}, 422),
                               ({"display_name": "  "}, 409), ({"temporary_password": "short"}, 422)):
            with self.subTest(change):
                self.expect(status, self.admin, "POST", "/admin/users", **{**base, **change})

    def test_create_admin_command_asks_for_the_password_and_checks_it(self) -> None:
        name = f"admin-{secrets.token_hex(5)}"

        def run(first: str, second: str) -> None:
            with (
                mock.patch("builtins.input", side_effect=[name, "Synthetic Admin"]),
                mock.patch.object(admin.getpass, "getpass", side_effect=[first, second]),
            ):
                code = admin._run("create-admin", default_paths(), ACCESS, False)
            self.assertEqual(code, 0)

        for first, second in ((ADMIN_PASSWORD, SECOND), ("short", "short")):
            with self.assertRaises(ProvisioningError):
                run(first, second)
        self.assertEqual(self.try_login(name, ADMIN_PASSWORD).status_code, 401)
        run(ADMIN_PASSWORD, ADMIN_PASSWORD)
        state = self.try_login(name, ADMIN_PASSWORD).json()["session"]
        self.assertEqual((state["role"], state["must_change_password"]), ("ADMIN", False))

    def test_an_administrator_always_remains(self) -> None:
        own_id = self.expect(200, self.admin, "GET", "/auth/session")["user_id"]
        self.expect(409, self.admin, "POST", f"/admin/users/{own_id}/active", active=False)
        name, other_id = self.new_user("ADMIN")
        other = self.login(name, SECOND)
        results: list[int] = []
        # Hold each request right after its permission check until the other gets
        # there too. If they properly take turns, the second cannot, and the
        # first carries on after the timeout.
        both_checked = threading.Barrier(2)

        def check_then_wait(*args: object) -> None:
            require_role(*args)  # type: ignore[arg-type]
            with contextlib.suppress(threading.BrokenBarrierError):
                both_checked.wait(timeout=2)

        def deactivate(session: dict[str, str], target: str) -> None:
            results.append(self.call(session, "POST", f"/admin/users/{target}/active", active=False).status_code)

        threads = [threading.Thread(target=deactivate, args=a) for a in ((self.admin, other_id), (other, own_id))]
        with mock.patch.object(users, "require_role", check_then_wait):
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(30)
        self.assertEqual(sorted(results), [204, 403])

    def test_no_password_hash_or_token_is_exposed_or_audited(self) -> None:
        name, _ = self.new_user()
        session = self.login(name, SECOND)
        listing = self.call(self.admin, "GET", "/admin/users").text
        self.assertNotIn("argon2", listing)
        with admin.owner_connection(OWNER, ACCESS.database) as db:
            log = repr(db.execute("SELECT * FROM app.audit_events").fetchall())
            stored = repr(db.execute("SELECT * FROM app.user_credentials").fetchall())
        server_log = b"".join(p.read_bytes() for p in default_paths().log_dir.glob("*.log")).decode(errors="replace")
        for secret in (FIRST, SECOND, ADMIN_PASSWORD, session["Authorization"].split()[1]):
            for place, text in (("audit", log), ("credentials", stored), ("server log", server_log)):
                self.assertNotIn(secret, text, place)
        self.assertNotIn("argon2", log)
        self.assertIsNone(admin.first_broken_audit_event(OWNER, ACCESS))


if __name__ == "__main__":
    unittest.main()
