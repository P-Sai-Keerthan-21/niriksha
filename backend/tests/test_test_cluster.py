"""Database tests can only reach a server of their own. Nothing here starts one."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import test_cluster

from app.db.lifecycle import LifecycleState, StartOutcome

BACKEND = Path(__file__).resolve().parents[1]


class GuardTests(unittest.TestCase):
    def run_flagged(self, *command: str, folder: str) -> subprocess.CompletedProcess[str]:
        env = os.environ | {"TN_PG_INTEGRATION": "1", "LOCALAPPDATA": folder}
        return subprocess.run([sys.executable, *command], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=60)

    def test_no_test_module_loads_with_a_data_folder_that_is_not_for_tests(self) -> None:
        with tempfile.TemporaryDirectory() as folder:  # never the real one, not even here
            for command in (("-m", "unittest", "tests.test_auth_integration"), ("-m", "tests.perf_measure", "x.json")):
                with self.subTest(command):
                    done = self.run_flagged(*command, folder=folder)
                    self.assertNotEqual(done.returncode, 0)
                    self.assertIn("scripts.test_cluster", done.stderr)
                    self.assertEqual(os.listdir(folder), [])

    def test_the_measurement_does_not_switch_the_database_on_by_itself(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            env = {k: v for k, v in os.environ.items() if k != "TN_PG_INTEGRATION"} | {"LOCALAPPDATA": folder}
            done = subprocess.run([sys.executable, "-m", "tests.perf_measure", str(Path(folder) / "x.json")], cwd=BACKEND,
                                  env=env, capture_output=True, text=True, timeout=60)
            self.assertIn("skipped=", done.stderr)
            self.assertEqual(os.listdir(folder), [])


class ClusterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.calls: list[tuple[list[str], dict[str, str]]] = []
        self.outcome = StartOutcome(LifecycleState.RUNNING_OWNED, True, 4242)
        self.lifecycle = mock.Mock()
        self.lifecycle.start.side_effect = lambda: self.outcome
        self.made: list[Path] = []

        def lifecycle(paths: object) -> mock.Mock:
            self.made.append(paths.data_dir)  # type: ignore[attr-defined]
            return self.lifecycle

        def run(command: list[str], **options: object) -> subprocess.CompletedProcess[str]:
            self.calls.append((command, options["env"]))  # type: ignore[arg-type]
            return subprocess.CompletedProcess(command, 0)
        for name, value in (("PostgresLifecycle", lifecycle), ("port_in_use", lambda: False)):
            self.enterContext(mock.patch.object(test_cluster, name, value))
        self.enterContext(mock.patch.object(test_cluster.subprocess, "run", run))

    def test_everything_happens_in_a_new_folder_that_is_removed(self) -> None:
        real = os.environ["LOCALAPPDATA"]
        with test_cluster.cluster() as env:
            folder = Path(env["LOCALAPPDATA"])
            self.assertNotEqual(folder, Path(real))
            self.assertTrue((folder / test_cluster.MARKER).is_file())
            self.assertEqual((env["TN_PROGRAMS"], env["TN_PG_INTEGRATION"]), (real, "1"))
            [(command, used)] = self.calls
            self.assertEqual((command[1:], used["LOCALAPPDATA"]), (["-m", "app.db.admin", "first-run"], str(folder)))
            self.assertEqual(self.made, [folder / "TN Investigation" / "pgdata"])
            self.lifecycle.shutdown.assert_not_called()
        self.lifecycle.shutdown.assert_called_once()
        self.assertFalse(folder.exists())
        self.assertEqual(os.environ["LOCALAPPDATA"], real, "this process is unchanged")

    def test_a_port_in_use_stops_it_before_anything_is_made(self) -> None:
        with mock.patch.object(test_cluster, "port_in_use", lambda: True), self.assertRaisesRegex(SystemExit, "55432"):
            with test_cluster.cluster():
                self.fail("must not get here")
        self.assertEqual((self.calls, self.made), ([], []))

    def test_a_server_of_someone_else_is_never_used(self) -> None:
        self.outcome = StartOutcome(LifecycleState.RUNNING_EXTERNAL, False, None)
        with self.assertRaisesRegex(SystemExit, "another"):
            with test_cluster.cluster():
                self.fail("must not get here")


if __name__ == "__main__":
    unittest.main()
