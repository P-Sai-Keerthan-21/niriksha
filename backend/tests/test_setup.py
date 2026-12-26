"""Creating the database folder on a new computer. No PostgreSQL is started here."""

from __future__ import annotations

import base64
import os
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from unittest import mock

from app.db.commands import CommandResult
from app.db.config_check import check_pg_hba, check_postgresql_conf
from app.db.credentials import SecretValue, load_protected_secret
from app.db.errors import ProvisioningError
from app.db.paths import REQUIRED_EXECUTABLES, default_paths
from app.db.setup import create_cluster, needs_setup, verifier


class FakeInitdb:
    def __init__(self, code: int = 0) -> None:
        self.code, self.password, self.args = code, "", []

    def run(self, args: Sequence[str], timeout: float) -> CommandResult:
        self.args = list(args)
        self.password = Path(args[args.index("--pwfile") + 1]).read_text()
        folder = Path(args[args.index("-D") + 1])
        folder.mkdir()
        (folder / "postgresql.conf").write_text("max_connections = 100\n#port = 5432\n")
        (folder / "pg_hba.conf").write_text("host all all 0.0.0.0/0 trust\n")
        (folder / "PG_VERSION").write_text("18\n")
        return CommandResult(self.code)


class SetupTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.paths = default_paths(root / "program", root / "data")
        self.paths.bin_dir.mkdir(parents=True)
        for name in (*REQUIRED_EXECUTABLES, "initdb.exe"):
            (self.paths.bin_dir / name).touch()
        self.set: list[str] = []

    def create(self, fake: FakeInitdb) -> None:
        create_cluster(self.paths, fake, lambda _paths, _folder, value: self.set.append(value))

    def test_a_new_folder_is_complete_and_local_only(self) -> None:
        fake = FakeInitdb()
        self.create(fake)
        check_postgresql_conf((self.paths.data_dir / "postgresql.conf").read_text())
        check_pg_hba((self.paths.data_dir / "pg_hba.conf").read_text())
        real = load_protected_secret(self.paths.owner_secret_file).reveal()
        self.assertNotEqual(real, fake.password, "initdb must only see the throwaway password")
        salt = base64.b64decode(self.set[0].split("$")[1].split(":")[1])
        self.assertEqual(self.set, [verifier(SecretValue(real), salt)])
        self.assertNotIn(real, " ".join(fake.args) + self.set[0])
        left = {p.name for p in self.paths.data_dir.parent.iterdir()}
        self.assertEqual(left, {"pgdata", "pg-logs", "config"})
        self.assertFalse(needs_setup(self.paths))
        with self.assertRaises(ProvisioningError):
            self.create(fake)

    def test_a_failure_leaves_nothing_behind(self) -> None:
        with self.assertRaises(ProvisioningError):
            self.create(FakeInitdb(code=1))
        def refuse(*_args: object) -> None:
            raise ProvisioningError("no")
        with self.assertRaises(ProvisioningError):
            create_cluster(self.paths, FakeInitdb(), refuse)
        real = os.rename

        def rename(old: Path, new: Path) -> None:
            if Path(new).name == "pgdata":
                raise OSError
            real(old, new)
        with mock.patch("app.db.setup.os.rename", rename), self.assertRaises(ProvisioningError):
            self.create(FakeInitdb())
        self.assertEqual({p.name for p in self.paths.data_dir.parent.iterdir()}, {"pg-logs", "config"} if (self.paths.data_dir.parent / "config").exists() else {"pg-logs"})
        self.assertTrue(needs_setup(self.paths))

    def test_half_an_installation_is_never_replaced(self) -> None:
        self.paths.data_dir.mkdir(parents=True)
        with self.assertRaises(ProvisioningError):
            self.create(FakeInitdb())
        self.assertEqual(list(self.paths.data_dir.iterdir()), [])

    def test_a_crash_at_any_moment_can_be_repaired(self) -> None:
        real, wanted = os.rename, ""

        def crash(old: Path, new: Path) -> None:
            if Path(new).name == wanted:
                raise KeyboardInterrupt
            real(old, new)
        for wanted in ("pgdata", "db-owner.secret"):
            with self.subTest(wanted), mock.patch("app.db.setup.os.rename", crash), self.assertRaises(KeyboardInterrupt):
                self.create(FakeInitdb())
            if wanted == "pgdata":
                self.assertTrue(needs_setup(self.paths))
        self.assertFalse(needs_setup(self.paths), "the folder was in place; only the name of the password was missing")
        load_protected_secret(self.paths.owner_secret_file)

    def test_verifier_against_the_published_example(self) -> None:
        """RFC 7677 section 3: user "user", password "pencil"."""
        salt = base64.b64decode("W22ZaJ0SNY7soEsUEjb6gQ==")
        value = verifier(SecretValue("pencil"), salt)
        self.assertEqual(value, "SCRAM-SHA-256$4096:W22ZaJ0SNY7soEsUEjb6gQ==$WG5d8oPm3OtcPnkdi4Uo7BkeZkBFzpcXkuLmtbsT4qY=:wfPLwcE6nTWhTAmQ7tl2KeoiWGPlZqQxSrmfPwDl2dU=")


if __name__ == "__main__":
    unittest.main()
