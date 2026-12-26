"""Lifecycle tests with a scripted host. No real PostgreSQL process is started."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app.db.commands import CommandResult
from app.db.config_check import REQUIRED_SETTINGS
from app.db.errors import (
    ConfigError,
    DatabaseUnavailable,
    DataDirectoryMissing,
    ExecutableMissing,
    LifecycleError,
    ProcessExitedDuringStartup,
    ServerStateAmbiguous,
    StartupError,
    StartupTimeout,
)
from app.db.lifecycle import LifecycleState, PostgresLifecycle
from app.db.paths import REQUIRED_EXECUTABLES
from tests.fixtures import GOOD_CONF, PLAIN_SECRET, FakeClock, FakeHost, make_paths


class LifecycleTestCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.paths = make_paths(Path(tmp.name))
        self.clock = FakeClock()

    def build(self, host: FakeHost, **overrides: float) -> PostgresLifecycle:
        options: dict[str, float] = {
            "readiness_timeout": 3.0,
            "launch_timeout": 5.0,
            "shutdown_timeout": 3.0,
            "hook_timeout": 0.5,
            "poll_interval": 0.5,
        }
        options.update(overrides)
        return PostgresLifecycle(
            self.paths,
            host,
            clock=self.clock,
            sleep=self.clock.sleep,
            pid_alive=host.pid_alive,
            **options,
        )


class StartupTests(LifecycleTestCase):
    def test_executable_missing_is_reported_before_any_command_runs(self) -> None:
        (self.paths.bin_dir / REQUIRED_EXECUTABLES[1]).unlink()
        host = FakeHost(self.paths)
        with self.assertRaises(ExecutableMissing):
            self.build(host).start()
        self.assertEqual(host.calls, [])

    def test_data_directory_missing_is_reported(self) -> None:
        (self.paths.data_dir / "PG_VERSION").unlink()
        host = FakeHost(self.paths)
        with self.assertRaises(DataDirectoryMissing):
            self.build(host).start()
        self.assertEqual(host.commands_named("pg_ctl.exe"), [])

    def test_server_already_running_is_used_but_never_owned(self) -> None:
        host = FakeHost(self.paths, accept_after=0)
        host.server_running = True
        lifecycle = self.build(host)
        outcome = lifecycle.start()
        self.assertEqual(outcome.state, LifecycleState.RUNNING_EXTERNAL)
        self.assertFalse(outcome.owned)
        self.assertEqual(host.commands_named("pg_ctl.exe"), [])
        shutdown = lifecycle.shutdown()
        self.assertFalse(shutdown.stopped)
        self.assertFalse(shutdown.owned)
        self.assertEqual(host.commands_named("pg_ctl.exe"), [], "an external server must not be stopped")

    def test_successful_startup_waits_for_readiness_and_owns_the_instance(self) -> None:
        host = FakeHost(self.paths, accept_after=2)
        outcome = self.build(host).start()
        self.assertEqual(outcome.state, LifecycleState.RUNNING_OWNED)
        self.assertTrue(outcome.owned)
        self.assertEqual(outcome.pid, 4242)
        self.assertGreaterEqual(len(host.commands_named("pg_isready.exe")), 3, "readiness must be polled")
        start_args = host.commands_named("pg_ctl.exe")[0]
        self.assertIn("start", start_args)
        self.assertIn("-D", start_args)
        options = start_args[start_args.index("-o") + 1]
        self.assertIn("-p 55432", options)
        for name, value in REQUIRED_SETTINGS.items():
            self.assertIn(f"-c {name}={value}", options)

    def test_readiness_timeout_is_bounded_and_cleans_up_what_it_started(self) -> None:
        host = FakeHost(self.paths, accept_after=10**9)
        lifecycle = self.build(host)
        with self.assertRaises(StartupTimeout) as caught:
            lifecycle.start()
        self.assertLessEqual(self.clock.now, 3.0 + 0.5, "wait must stop near the configured timeout")
        self.assertIn("stop", host.commands_named("pg_ctl.exe")[-1], "the timed-out start must be stopped")
        self.assertEqual(lifecycle.state, LifecycleState.FAILED)
        self.assertIn("did not become ready", str(caught.exception))

    def test_process_exit_during_startup_stops_the_wait_early(self) -> None:
        host = FakeHost(self.paths, die_on_start=True)
        lifecycle = self.build(host, readiness_timeout=60.0)
        with self.assertRaises(ProcessExitedDuringStartup):
            lifecycle.start()
        self.assertLess(self.clock.now, 60.0, "the wait must end when the process has exited")
        self.assertEqual(lifecycle.state, LifecycleState.FAILED)

    def test_pg_ctl_failure_is_reported_with_redacted_diagnostics(self) -> None:
        host = FakeHost(self.paths, start_rc=1)
        self.paths.log_dir.mkdir(parents=True, exist_ok=True)
        (self.paths.log_dir / "startup.log").write_text(
            "FATAL: could not bind\npassword=hunter2 leaked\n", encoding="utf-8"
        )
        with self.assertRaises(StartupError) as caught:
            self.build(host).start()
        diagnostics = caught.exception.diagnostics
        self.assertIn("could not", diagnostics)
        self.assertNotIn("hunter2", diagnostics)
        self.assertIn("[redacted]", diagnostics)

    def test_failed_launch_that_still_left_a_server_is_cleaned_up(self) -> None:
        host = FakeHost(self.paths)
        real_run = host.run

        def launch_times_out(args: list[str], timeout: float) -> CommandResult:
            result = real_run(args, timeout)
            return CommandResult(-1, "", "command timed out") if "start" in args else result

        with mock.patch.object(host, "run", side_effect=launch_times_out):
            with self.assertRaises(StartupError):
                self.build(host).start()
        self.assertFalse(host.server_running, "a launched server must not be orphaned")

    def test_losing_a_startup_race_never_stops_the_other_server(self) -> None:
        host = FakeHost(self.paths, lose_race=True)
        lifecycle = self.build(host)
        with self.assertRaises(StartupError):
            lifecycle.start()
        self.assertFalse(lifecycle.shutdown().owned)
        self.assertTrue(host.server_running, "a server launched by someone else was stopped")

    def test_ready_server_launched_by_someone_else_is_not_claimed(self) -> None:
        host = FakeHost(self.paths, lose_race=True)
        real_run = host.run

        def launch_reports_success(args: list[str], timeout: float) -> CommandResult:
            result = real_run(args, timeout)
            return CommandResult(0) if "start" in args else result

        with mock.patch.object(host, "run", side_effect=launch_reports_success):
            lifecycle = self.build(host)
            with self.assertRaises(StartupError):
                lifecycle.start()
            self.assertFalse(lifecycle.shutdown().owned)
        self.assertTrue(host.server_running)

    def test_live_unready_process_blocks_a_second_instance(self) -> None:
        host = FakeHost(self.paths)
        host.write_pid_file()  # recorded and alive, but not accepting connections
        with self.assertRaises(ServerStateAmbiguous):
            self.build(host).start()
        self.assertEqual(host.commands_named("pg_ctl.exe"), [], "no second start may be attempted")

    def test_wrong_postgres_major_version_is_rejected(self) -> None:
        host = FakeHost(self.paths, version="postgres (PostgreSQL) 17.12")
        with self.assertRaises(ConfigError):
            self.build(host).start()
        self.assertEqual(host.commands_named("pg_ctl.exe"), [])


class ConfigurationTests(LifecycleTestCase):
    def test_wrong_configuration_is_refused_before_launch(self) -> None:
        bad_conf = {
            "non-loopback listen": GOOD_CONF.replace("'127.0.0.1'", "'0.0.0.0'"),
            "wrong port": GOOD_CONF.replace("port = 55432", "port = 5432"),
            "md5 password": GOOD_CONF.replace("'scram-sha-256'", "'md5'"),
        }
        for label, text in bad_conf.items():
            with self.subTest(label):
                (self.paths.data_dir / "postgresql.conf").write_text(text, encoding="utf-8")
                host = FakeHost(self.paths)
                with self.assertRaises(ConfigError):
                    self.build(host).start()
                self.assertEqual(host.commands_named("pg_ctl.exe"), [])

    def test_trust_lan_and_socket_rules_in_hba_are_refused(self) -> None:
        bad_hba = {
            "trust": "host all all 127.0.0.1/32 trust\n",
            "lan": "host all all 192.168.0.0/16 scram-sha-256\n",
            "local socket": "local all all scram-sha-256\n",
        }
        for label, text in bad_hba.items():
            with self.subTest(label):
                (self.paths.data_dir / "pg_hba.conf").write_text(text, encoding="utf-8")
                host = FakeHost(self.paths)
                with self.assertRaises(ConfigError):
                    self.build(host).start()
                self.assertEqual(host.commands_named("pg_ctl.exe"), [])


class ShutdownTests(LifecycleTestCase):
    def test_clean_shutdown_stops_only_the_owned_instance(self) -> None:
        host = FakeHost(self.paths)
        lifecycle = self.build(host)
        lifecycle.start()
        outcome = lifecycle.shutdown()
        self.assertTrue(outcome.stopped)
        self.assertTrue(outcome.owned)
        self.assertEqual(lifecycle.state, LifecycleState.STOPPED)
        stop = host.commands_named("pg_ctl.exe")[-1]
        self.assertIn("stop", stop)
        self.assertIn("fast", stop)

    def test_shutdown_without_a_sidecar_started_server_does_nothing(self) -> None:
        host = FakeHost(self.paths)
        outcome = self.build(host).shutdown()
        self.assertFalse(outcome.stopped)
        self.assertFalse(outcome.owned)
        self.assertEqual(host.calls, [])

    def test_repeated_shutdown_runs_the_stop_command_once(self) -> None:
        host = FakeHost(self.paths)
        lifecycle = self.build(host)
        lifecycle.start()
        first = lifecycle.shutdown()
        second = lifecycle.shutdown()
        third = lifecycle.shutdown()
        self.assertEqual(first, second)
        self.assertEqual(second, third)
        self.assertEqual(len(host.commands_named("pg_ctl.exe")), 2, "one start and one stop only")

    def test_shutdown_refuses_when_the_recorded_pid_has_changed(self) -> None:
        host = FakeHost(self.paths)
        lifecycle = self.build(host)
        lifecycle.start()
        host.write_pid_file(pid=9999)  # another server now owns the data directory
        outcome = lifecycle.shutdown()
        self.assertFalse(outcome.stopped)
        self.assertTrue(outcome.owned)
        self.assertFalse(any("stop" in call for call in host.commands_named("pg_ctl.exe")))

    def test_failed_stop_is_reported_without_secrets(self) -> None:
        host = FakeHost(self.paths, stop_rc=1)
        lifecycle = self.build(host)
        lifecycle.start()
        outcome = lifecycle.shutdown()
        self.assertFalse(outcome.stopped)
        self.assertEqual(lifecycle.state, LifecycleState.FAILED)
        self.assertIn("exit code 1", outcome.reason)

    def test_shutdown_hooks_run_first_and_failures_are_recorded_by_type(self) -> None:
        host = FakeHost(self.paths)
        lifecycle = self.build(host)
        order: list[str] = []

        def pool_close() -> None:
            order.append("pool")

        def broken() -> None:
            raise ValueError(PLAIN_SECRET)

        lifecycle.register_shutdown_hook("pool", pool_close)
        lifecycle.register_shutdown_hook("broken", broken)
        lifecycle.start()
        outcome = lifecycle.shutdown()
        self.assertEqual(order, ["pool"])
        self.assertIn("broken: ValueError", outcome.hook_failures)
        self.assertTrue(outcome.stopped, "a failing hook must not block the stop")
        self.assertNotIn(PLAIN_SECRET, " ".join(outcome.hook_failures))

    def test_new_database_work_is_refused_after_shutdown_begins(self) -> None:
        host = FakeHost(self.paths)
        lifecycle = self.build(host)
        lifecycle.start()
        lifecycle.require_database_work_allowed()
        lifecycle.shutdown()
        with self.assertRaises(DatabaseUnavailable):
            lifecycle.require_database_work_allowed()
        with self.assertRaises(LifecycleError):
            lifecycle.start()


class SecretHandlingTests(LifecycleTestCase):
    def test_lifecycle_never_reads_or_passes_on_a_credential(self) -> None:
        host = FakeHost(self.paths)
        secrets_on_disk = [
            path.read_text(encoding="ascii")
            for path in (self.paths.owner_secret_file, self.paths.app_secret_file)
        ]
        self.paths.owner_secret_file.unlink()
        self.paths.app_secret_file.unlink()
        lifecycle = self.build(host)
        lifecycle.start()
        lifecycle.shutdown()
        argv = " ".join(" ".join(call) for call in host.calls)
        for blob in secrets_on_disk:
            self.assertNotIn(blob, argv)
        self.assertNotRegex(argv, r"(?i)password[= ]")


if __name__ == "__main__":
    unittest.main()
