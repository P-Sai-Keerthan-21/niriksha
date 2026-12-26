"""psycopg must use the signed libpq.dll in pgsql/bin, whatever the computer offers."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from app.db.errors import ExecutableMissing
from app.db.paths import default_paths
from tests.fixtures import make_paths

BACKEND = Path(__file__).resolve().parents[1]
LIBPQ = default_paths(local_app_data=Path("unused")).bin_dir / "libpq.dll"
SHOW = ("import app, sys; assert 'psycopg' not in sys.modules; import psycopg;"
        "from psycopg.pq import misc; print(psycopg.pq.__impl__, misc.find_libpq_full_path())")


@unittest.skipUnless(LIBPQ.is_file(), "PostgreSQL is not in pgsql/bin")
class DriverTests(unittest.TestCase):
    def loaded(self, code: str = SHOW, **env: str) -> str:
        done = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=os.environ | env,
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def test_the_library_of_the_project_is_used(self) -> None:
        self.assertEqual(self.loaded(), f"python {LIBPQ}")

    def test_another_library_on_the_path_or_another_setting_does_not_win(self) -> None:
        with tempfile.TemporaryDirectory() as other:
            shutil.copy(sys.executable, Path(other) / "libpq.dll")  # not a libpq: loading it would fail
            found = self.loaded(PATH=other + os.pathsep + os.environ["PATH"], PSYCOPG_IMPL="binary")
        self.assertEqual(found, f"python {LIBPQ}")

    def test_the_unsigned_package_is_not_needed(self) -> None:
        self.assertEqual(self.loaded("import sys; sys.modules['psycopg_binary'] = None;" + SHOW), f"python {LIBPQ}")

    def test_a_child_program_does_not_add_the_folder_again(self) -> None:
        code = "import app, os, subprocess, sys; print(subprocess.run([sys.executable, '-c', 'import app, os; print(os.environ[\"PATH\"])'], capture_output=True, text=True).stdout)"
        self.assertEqual(self.loaded(code).split(os.pathsep).count(str(LIBPQ.parent)), 1)

    def test_these_tests_use_it_too(self) -> None:
        import psycopg
        self.assertEqual(psycopg.pq.__impl__, "python")
        self.assertEqual(psycopg.pq.version() // 10_000, 18)


class MissingLibraryTests(unittest.TestCase):
    def test_a_missing_library_is_named_before_the_server_starts(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            paths = make_paths(Path(raw))
            (paths.bin_dir / "libpq.dll").unlink(missing_ok=True)
            with self.assertRaisesRegex(ExecutableMissing, "libpq.dll"):
                paths.validate_executables()


if __name__ == "__main__":
    unittest.main()
