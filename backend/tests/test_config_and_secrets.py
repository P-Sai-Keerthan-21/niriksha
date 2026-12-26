"""Tests for configuration checks, DPAPI credential loading and command helpers."""

from __future__ import annotations

import base64
import io
import logging
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app.db.commands import SubprocessRunner, read_postmaster_info, redact, same_path
from app.db.config_check import (
    REQUIRED_SETTINGS,
    check_pg_hba,
    check_postgresql_conf,
    effective_setting_problems,
    parse_settings,
)
from app.db.credentials import SecretValue, load_protected_secret, save_protected_secret
from app.db.errors import ConfigError, CredentialError, InstanceLocked
from app.db.instance_lock import instance_lock
from app.log_safety import ExceptionTextFilter
from tests.fixtures import GOOD_CONF, GOOD_HBA, PLAIN_SECRET


class ConfigCheckTests(unittest.TestCase):
    def test_approved_baseline_passes(self) -> None:
        check_postgresql_conf(GOOD_CONF)
        check_pg_hba(GOOD_HBA)

    def test_last_assignment_wins_and_comments_are_ignored(self) -> None:
        text = "port = 5432\n# port = 5432\nport = 55432 # override\n"
        self.assertEqual(parse_settings(text)["port"], "55432")

    def test_overrides_that_postgresql_would_honour_are_not_missed(self) -> None:
        for line in ("listen_addresses '*'", "LISTEN_ADDRESSES = '*'", "port 5432",
                     "include 'x.conf'", "include_dir = 'conf.d'", "include_if_exists 'x.conf'"):
            with self.subTest(line), self.assertRaises(ConfigError):
                check_postgresql_conf(f"{GOOD_CONF}\n{line}\n")

    def test_effective_settings_are_compared_with_the_running_server(self) -> None:
        connection = mock.Mock()
        fetch = connection.execute.return_value.fetchall
        fetch.return_value = list(REQUIRED_SETTINGS.items())
        self.assertEqual(effective_setting_problems(connection), [])
        fetch.return_value = [*REQUIRED_SETTINGS.items(), ("listen_addresses", "*")]
        self.assertEqual(len(effective_setting_problems(connection)), 1)
        fetch.return_value = []
        self.assertEqual(len(effective_setting_problems(connection)), len(REQUIRED_SETTINGS))

    def test_loopback_listen_is_required(self) -> None:
        with self.assertRaises(ConfigError):
            check_postgresql_conf("listen_addresses = '*'\nport = 55432\n")

    def test_hba_requires_at_least_one_loopback_rule(self) -> None:
        with self.assertRaises(ConfigError):
            check_pg_hba("# only comments\n")

    def test_hba_error_messages_do_not_echo_rule_text(self) -> None:
        with self.assertRaises(ConfigError) as caught:
            check_pg_hba("host all all 127.0.0.1/32 trust  # SECRET-COMMENT\n")
        self.assertNotIn("SECRET", str(caught.exception))
        self.assertIn("line 1", str(caught.exception))


class CredentialTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.secret_file = Path(tmp.name) / "db-owner.secret"

    def test_missing_file_is_a_credential_error(self) -> None:
        with self.assertRaises(CredentialError):
            load_protected_secret(self.secret_file, unprotect=lambda b: b)

    def test_malformed_base64_is_rejected_without_echoing_content(self) -> None:
        self.secret_file.write_text("not base64 !!", encoding="ascii")
        with self.assertRaises(CredentialError) as caught:
            load_protected_secret(self.secret_file, unprotect=lambda b: b)
        self.assertNotIn("not base64", str(caught.exception))

    def test_decryption_failure_does_not_leak_the_blob(self) -> None:
        self.secret_file.write_text(base64.b64encode(b"BLOB-BYTES").decode("ascii"), encoding="ascii")

        def refuse(_blob: bytes) -> bytes:
            raise OSError("CryptUnprotectData failed")

        with self.assertRaises(CredentialError) as caught:
            load_protected_secret(self.secret_file, unprotect=refuse)
        self.assertNotIn("BLOB", str(caught.exception))

    def test_successful_decryption_returns_a_redacted_secret(self) -> None:
        self.secret_file.write_text(base64.b64encode(b"blob").decode("ascii"), encoding="ascii")
        secret = load_protected_secret(self.secret_file, unprotect=lambda _b: PLAIN_SECRET.encode())
        self.assertEqual(secret.reveal(), PLAIN_SECRET)
        self.assertNotIn(PLAIN_SECRET, repr(secret))
        self.assertNotIn(PLAIN_SECRET, str(secret))
        with self.assertRaises(TypeError):
            import pickle

            pickle.dumps(secret)

    @unittest.skipUnless(os.name == "nt", "DPAPI is Windows only")
    def test_saved_secret_round_trips_through_real_dpapi_without_plaintext(self) -> None:
        save_protected_secret(self.secret_file, SecretValue(PLAIN_SECRET))
        self.assertEqual(load_protected_secret(self.secret_file).reveal(), PLAIN_SECRET)
        self.assertEqual([p.name for p in self.secret_file.parent.iterdir()], ["db-owner.secret"])
        stored = self.secret_file.read_bytes()
        self.assertNotIn(PLAIN_SECRET.encode(), stored + base64.b64decode(stored))

    @unittest.skipUnless(os.name == "nt", "Windows access control")
    def test_saved_secret_is_readable_only_by_this_user_and_system(self) -> None:
        save_protected_secret(self.secret_file, SecretValue(PLAIN_SECRET))
        listing = SubprocessRunner().run(["icacls", str(self.secret_file)], timeout=10).stdout
        entries = [line for line in listing.splitlines() if ":(" in line]
        self.assertEqual(len(entries), 2, listing)
        self.assertNotIn("(I)", listing, "inherited access must be removed")

    def test_saving_never_overwrites_an_existing_credential(self) -> None:
        self.secret_file.write_text("original", encoding="ascii")
        with self.assertRaises(CredentialError):
            save_protected_secret(self.secret_file, SecretValue(PLAIN_SECRET), protect=lambda b: b)
        self.assertEqual(self.secret_file.read_text(encoding="ascii"), "original")
        self.assertEqual(len(list(self.secret_file.parent.iterdir())), 1, "no partial file left")

    def test_empty_secret_is_refused(self) -> None:
        with self.assertRaises(CredentialError):
            SecretValue("")


class InstanceLockTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.lock_file = Path(tmp.name) / "instance.lock"

    def test_second_holder_is_refused_until_the_first_finishes(self) -> None:
        with instance_lock(self.lock_file):
            with self.assertRaises(InstanceLocked), instance_lock(self.lock_file):
                self.fail("lock was granted twice")
        with instance_lock(self.lock_file):
            pass

    def test_killed_process_does_not_leave_the_lock_held(self) -> None:
        code = (
            "import sys, time; from pathlib import Path; "
            "from app.db.instance_lock import instance_lock\n"
            "with instance_lock(Path(sys.argv[1])): print('held', flush=True); time.sleep(60)"
        )
        # The base interpreter, because killing a venv launcher is not the same thing.
        with subprocess.Popen(
            [sys._base_executable, "-c", code, str(self.lock_file)],  # type: ignore[attr-defined]
            stdout=subprocess.PIPE, text=True, env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
        ) as process:
            assert process.stdout is not None
            self.assertEqual(process.stdout.readline().strip(), "held")
            with self.assertRaises(InstanceLocked), instance_lock(self.lock_file):
                pass
            process.kill()
        with instance_lock(self.lock_file):
            pass


class LogSafetyTests(unittest.TestCase):
    def test_logged_exception_keeps_type_and_place_but_not_text(self) -> None:
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        handler.addFilter(ExceptionTextFilter())
        log = logging.Logger("test")
        log.addHandler(handler)
        try:
            raise ValueError(PLAIN_SECRET)
        except ValueError:
            log.exception("request failed")
        self.assertNotIn(PLAIN_SECRET, stream.getvalue())
        self.assertRegex(stream.getvalue(), r"request failed \[ValueError at .*\.py:\d+\]")


class CommandHelperTests(unittest.TestCase):
    def test_redact_removes_password_values(self) -> None:
        self.assertEqual(redact("password=abc123 ok"), "password=[redacted] ok")
        self.assertEqual(redact("PWD: xyz"), "PWD: [redacted]")
        self.assertEqual(redact("password authentication failed"), "password authentication failed")

    def test_same_path_ignores_separator_and_case(self) -> None:
        self.assertTrue(same_path("C:/Users/K/pgdata", Path("C:/Users/K/pgdata")))
        self.assertFalse(same_path("C:/Users/K/other", Path("C:/Users/K/pgdata")))
        if os.name == "nt":
            self.assertTrue(same_path("c:\\users\\k\\PGDATA", Path("C:/Users/K/pgdata")))

    def test_postmaster_info_is_parsed_and_missing_file_is_none(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            self.assertIsNone(read_postmaster_info(data))
            (data / "postmaster.pid").write_text("4242\nC:/x\n1700000000\n55432\n", encoding="utf-8")
            info = read_postmaster_info(data)
            assert info is not None
            self.assertEqual((info.pid, info.port), (4242, 55432))

    def test_subprocess_environment_drops_postgres_variables(self) -> None:
        captured: dict[str, object] = {}

        def fake_run(args: list[str], **kwargs: object) -> object:
            captured.update(kwargs)
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch.dict(os.environ, {"PGPASSWORD": PLAIN_SECRET, "PGHOST": "remote"}):
            with mock.patch("app.db.commands.subprocess.run", side_effect=fake_run):
                SubprocessRunner().run(["x.exe"], timeout=1)
        env = captured["env"]
        assert isinstance(env, dict)
        self.assertNotIn("PGPASSWORD", env)
        self.assertNotIn("PGHOST", env)
        self.assertFalse(captured["shell"])


if __name__ == "__main__":
    unittest.main()
