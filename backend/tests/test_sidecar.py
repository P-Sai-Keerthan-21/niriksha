"""Sidecar tests: lifespan, launch token, network rules and process entry point.

The real lifecycle manager runs against the scripted FakeHost and the pool is a
stand-in, so no PostgreSQL process is started or contacted.
"""

from __future__ import annotations

import io
import json
import os
import logging
import re
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import server as server_module
from app.api import create_app
from app.db import connection as connection_module
from app.db import pool as pool_module
from app.db.credentials import SecretValue
from app.db.errors import CredentialError, DatabasePoolError, ProcessExitedDuringStartup, SchemaVersionError
from app.db.lifecycle import PostgresLifecycle
from app.runtime import SidecarRuntime
from app.security import APP_ORIGIN, TOKEN_HEADER, new_launch_token
from tests.fixtures import PLAIN_SECRET, FakeClock, FakeHost, make_paths


class FakePool:
    def __init__(self, *, healthy: bool = True, close_error: Exception | None = None) -> None:
        self.healthy = healthy
        self.close_error = close_error
        self.closed = 0

    def close(self, timeout: float = 5.0) -> None:
        self.closed += 1
        if self.close_error is not None:
            raise self.close_error

    def connection(self, timeout: float | None = None) -> mock.MagicMock:
        if not self.healthy:
            raise RuntimeError("no connection")
        return mock.MagicMock()


class SidecarTestCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.paths = make_paths(Path(tmp.name))
        self.token = new_launch_token()
        self.pool = FakePool()
        self.loaded: list[str] = []
        patcher = mock.patch(
            "app.runtime.load_protected_secret", side_effect=self.load_secret
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def load_secret(self, secret_file: Path) -> SecretValue:
        self.loaded.append(secret_file.name)
        if not secret_file.is_file():
            raise CredentialError("missing")
        return SecretValue(PLAIN_SECRET)

    def runtime(self, host: FakeHost, open_pool: object = None) -> SidecarRuntime:
        clock = FakeClock()
        lifecycle = PostgresLifecycle(
            self.paths, host, clock=clock, sleep=clock.sleep, pid_alive=host.pid_alive
        )
        return SidecarRuntime(lifecycle, self.paths.app_secret_file, open_pool or (lambda _secret: self.pool))  # type: ignore[arg-type]

    def client(self, app: FastAPI) -> TestClient:
        return TestClient(app, base_url="http://127.0.0.1")

    def auth(self) -> dict[str, str]:
        return {TOKEN_HEADER: self.token.reveal()}

    @staticmethod
    def stops(host: FakeHost) -> int:
        return sum("stop" in call for call in host.commands_named("pg_ctl.exe"))


class LifespanTests(SidecarTestCase):
    def test_successful_startup_serves_health_and_clean_shutdown_stops_owned_server(self) -> None:
        host = FakeHost(self.paths)
        runtime = self.runtime(host)
        with self.client(create_app(runtime, self.token)) as client:
            response = client.get("/health", headers=self.auth())
            self.assertEqual((response.status_code, response.json()), (200, {"status": "ready"}))
        self.assertEqual(self.pool.closed, 1)
        self.assertEqual(self.stops(host), 1)
        self.assertFalse(host.server_running)
        self.assertTrue(runtime.stop(), "clean stop must be reported")

    def test_a_missing_or_older_database_has_its_own_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as empty:  # a computer without a database
            done = subprocess.run([sys.executable, "-m", "app.server"], stdin=subprocess.PIPE, capture_output=True,
                                  timeout=60, env=os.environ | {"LOCALAPPDATA": empty})
        self.assertEqual((done.returncode, done.stdout), (5, b""), done.stderr.decode())

        def older(_secret: SecretValue) -> FakePool:
            raise SchemaVersionError("version 4")

        def broken(_secret: SecretValue) -> FakePool:
            raise DatabasePoolError("pool did not open")
        for opener, expected in ((older, True), (broken, False)):
            runtime = self.runtime(FakeHost(self.paths), opener)
            with self.assertRaises((SchemaVersionError, DatabasePoolError)):
                runtime.start()
            self.assertEqual(runtime.needs_setup, expected)

    def test_pool_is_closed_before_postgres_is_stopped(self) -> None:
        host = FakeHost(self.paths)
        running_at_close: list[bool] = []
        self.pool.close = lambda timeout=5.0: running_at_close.append(host.server_running)  # type: ignore[method-assign]
        with self.client(create_app(self.runtime(host), self.token)):
            pass
        self.assertEqual(running_at_close, [True])

    def test_postgres_startup_failure_aborts_startup_without_opening_a_pool(self) -> None:
        opened: list[object] = []
        host = FakeHost(self.paths, die_on_start=True)
        app = create_app(self.runtime(host, opened.append), self.token)
        with self.assertRaises(ProcessExitedDuringStartup):
            with self.client(app):
                self.fail("application must not start")
        self.assertEqual(opened, [])

    def test_pool_failure_aborts_startup_and_stops_the_owned_server(self) -> None:
        def broken(_secret: SecretValue) -> FakePool:
            raise DatabasePoolError("pool did not open")

        host = FakeHost(self.paths)
        with self.assertRaises(DatabasePoolError):
            with self.client(create_app(self.runtime(host, broken), self.token)):
                self.fail("application must not start")
        self.assertEqual(self.stops(host), 1)
        self.assertFalse(host.server_running, "partial startup must not orphan PostgreSQL")

    def test_pool_failure_leaves_an_external_server_running(self) -> None:
        def broken(_secret: SecretValue) -> FakePool:
            raise DatabasePoolError("pool did not open")

        host = FakeHost(self.paths, accept_after=0)
        host.server_running = True
        with self.assertRaises(DatabasePoolError):
            with self.client(create_app(self.runtime(host, broken), self.token)):
                self.fail("application must not start")
        self.assertEqual(self.stops(host), 0)

    def test_external_server_is_used_but_not_stopped(self) -> None:
        host = FakeHost(self.paths, accept_after=0)
        host.server_running = True
        with self.client(create_app(self.runtime(host), self.token)) as client:
            self.assertEqual(client.get("/health", headers=self.auth()).status_code, 200)
        self.assertEqual(self.pool.closed, 1, "our pool closes even when the server is external")
        self.assertEqual(host.commands_named("pg_ctl.exe"), [])
        self.assertTrue(host.server_running)

    def test_missing_app_credential_fails_before_postgres_and_never_falls_back(self) -> None:
        self.paths.app_secret_file.unlink()
        host = FakeHost(self.paths)
        with self.assertRaises(CredentialError):
            self.runtime(host).start()
        self.assertEqual(self.loaded, ["db-app.secret"], "the owner credential must not be tried")
        self.assertEqual(host.calls, [])

    def test_repeated_stop_closes_and_stops_once(self) -> None:
        host = FakeHost(self.paths)
        runtime = self.runtime(host)
        runtime.start()
        self.assertEqual([runtime.stop(), runtime.stop(), runtime.stop()], [True, True, True])
        self.assertEqual((self.pool.closed, self.stops(host)), (1, 1))

    def test_pool_close_error_does_not_prevent_postgres_stop(self) -> None:
        self.pool.close_error = RuntimeError(PLAIN_SECRET)
        host = FakeHost(self.paths)
        runtime = self.runtime(host)
        runtime.start()
        with self.assertLogs("tn", level="DEBUG") as captured:
            runtime.stop()
        self.assertEqual(self.stops(host), 1)
        self.assertNotIn(PLAIN_SECRET, "\n".join(captured.output))

    def test_failed_postgres_stop_is_reported(self) -> None:
        runtime = self.runtime(FakeHost(self.paths, stop_rc=1))
        runtime.start()
        self.assertFalse(runtime.stop())

    def test_health_is_503_without_a_database_connection(self) -> None:
        self.pool.healthy = False
        with self.client(create_app(self.runtime(FakeHost(self.paths)), self.token)) as client:
            self.assertEqual(client.get("/health", headers=self.auth()).status_code, 503)


class AuthenticationTests(SidecarTestCase):
    def setUp(self) -> None:
        super().setUp()
        app = create_app(self.runtime(FakeHost(self.paths)), self.token)
        self.http = self.client(app)
        self.http.__enter__()
        self.addCleanup(self.http.__exit__, None, None, None)

    def test_missing_and_invalid_tokens_are_rejected(self) -> None:
        good = self.token.reveal()
        cases: dict[str, object] = {
            "missing": {},
            "empty": {TOKEN_HEADER: ""},
            "wrong": {TOKEN_HEADER: new_launch_token().reveal()},
            "prefix": {TOKEN_HEADER: good[:-1]},
            "non-ascii": {TOKEN_HEADER.encode(): b"\xff\xfe"},
            "duplicate": [(TOKEN_HEADER, good), (TOKEN_HEADER, good)],
        }
        for label, headers in cases.items():
            with self.subTest(label):
                response = self.http.get("/health", headers=headers)  # type: ignore[arg-type]
                self.assertEqual(response.status_code, 401)
                self.assertNotIn(good, response.text)

    def test_token_in_the_url_is_not_accepted(self) -> None:
        response = self.http.get("/health", params={TOKEN_HEADER: self.token.reveal()})
        self.assertEqual(response.status_code, 401)

    def test_unknown_paths_and_api_docs_are_not_public(self) -> None:
        for path in ("/", "/docs", "/redoc", "/openapi.json", "/nope"):
            with self.subTest(path):
                self.assertEqual(self.http.get(path).status_code, 401)
                self.assertEqual(self.http.get(path, headers=self.auth()).status_code, 404)

    def test_websocket_without_token_is_refused(self) -> None:
        with self.assertRaises(Exception):
            with self.http.websocket_connect("/health"):
                self.fail("websocket must not be accepted")

    def test_token_differs_between_launches_and_is_long(self) -> None:
        tokens = {new_launch_token().reveal() for _ in range(50)}
        self.assertEqual(len(tokens), 50)
        self.assertTrue(all(len(t) >= 43 for t in tokens), "at least 256 bits")

    def test_token_is_never_logged(self) -> None:
        with self.assertLogs(level="DEBUG") as captured:
            logging.getLogger("tn").debug("marker")
            self.http.get("/health", headers=self.auth())
            self.http.get("/health", headers={TOKEN_HEADER: "guess-" + self.token.reveal()})
        self.assertNotIn(self.token.reveal(), "\n".join(captured.output))
        self.assertNotIn(PLAIN_SECRET, "\n".join(captured.output))

    def test_only_the_application_origin_passes_cors(self) -> None:
        preflight = {
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": TOKEN_HEADER,
        }
        allowed = self.http.options("/health", headers={"Origin": APP_ORIGIN, **preflight})
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed.headers["access-control-allow-origin"], APP_ORIGIN)
        for origin in ("null", "http://evil.example", "http://127.0.0.1", "file://"):
            with self.subTest(origin):
                refused = self.http.options("/health", headers={"Origin": origin, **preflight})
                self.assertEqual(refused.status_code, 400)
                self.assertNotIn("access-control-allow-origin", refused.headers)

    def test_foreign_host_header_is_refused_even_with_a_valid_token(self) -> None:
        response = self.http.get("/health", headers={**self.auth(), "Host": "evil.example"})
        self.assertEqual(response.status_code, 400)


class EntryPointTests(unittest.TestCase):
    def test_listener_is_loopback_only(self) -> None:
        with server_module.open_listener() as listener:
            host, port = listener.getsockname()
            self.assertEqual(host, "127.0.0.1")
            self.assertGreater(port, 0)
            self.assertFalse(listener.get_inheritable(), "child processes must not hold the port")

    def test_handshake_is_one_json_line(self) -> None:
        stream = io.StringIO()
        token = new_launch_token()
        server_module.announce(stream, 50123, token)
        self.assertEqual(stream.getvalue().count("\n"), 1)
        self.assertEqual(
            json.loads(stream.getvalue()),
            {"event": "ready", "host": "127.0.0.1", "port": 50123, "token": token.reveal()},
        )

    def test_refuses_to_print_the_token_to_a_terminal(self) -> None:
        terminal = mock.Mock()
        terminal.isatty.return_value = True
        with mock.patch.object(server_module, "PostgresLifecycle") as lifecycle:
            self.assertEqual(server_module.main(stdout=terminal), 2)
        lifecycle.assert_not_called()
        terminal.write.assert_not_called()


class OwnerIsolationTests(unittest.TestCase):
    def test_server_process_does_not_load_the_admin_module(self) -> None:
        code = "import sys, app.server; print('app.db.admin' in sys.modules)"
        result = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, timeout=60, check=True
        )
        self.assertEqual(result.stdout.strip(), "False")

    def test_only_the_admin_module_refers_to_the_owner(self) -> None:
        app_dir = Path(server_module.__file__).parent
        users = {
            path.name
            for path in app_dir.rglob("*.py")
            if re.search(r"tnpg_owner|OWNER_ROLE|\.owner_secret_file", path.read_text("utf-8"))
        }
        # setup.py creates the owner on a new computer, and only admin.py may use it.
        self.assertEqual(users, {"admin.py", "setup.py"})
        importers = {path.name for path in app_dir.rglob("*.py")
                     if re.search(r"app\.db\.setup|app\.db import .*setup", path.read_text("utf-8"))}
        self.assertEqual(importers, {"admin.py"})


class PoolSecurityTests(unittest.TestCase):
    def test_password_is_not_sent_to_a_server_that_asks_for_it_in_clear_text(self) -> None:
        received = bytearray()
        with socket.create_server(("127.0.0.1", 0)) as listener:
            listener.settimeout(10)

            def impostor() -> None:
                while True:
                    try:
                        conn, _ = listener.accept()
                    except OSError:
                        return
                    with conn:
                        conn.settimeout(3)
                        try:
                            received.extend(conn.recv(4096))
                            conn.sendall(b"R" + struct.pack("!ii", 8, 3))  # cleartext password
                            received.extend(conn.recv(4096))
                        except OSError:
                            pass

            thread = threading.Thread(target=impostor, daemon=True)
            thread.start()
            with mock.patch.object(connection_module, "PG_PORT", listener.getsockname()[1]):
                with self.assertLogs("psycopg.pool", level="WARNING") as captured:
                    with self.assertRaises(DatabasePoolError):
                        pool_module.open_pool(SecretValue(PLAIN_SECRET), timeout=2.0)
        self.assertIn(b"tnpg_app", received, "the client must have reached the impostor")
        self.assertNotIn(PLAIN_SECRET.encode(), received)
        self.assertNotIn(PLAIN_SECRET, "\n".join(captured.output))


if __name__ == "__main__":
    unittest.main()
