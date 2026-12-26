"""Scripted stand-ins for pg_ctl, pg_isready and postgres, plus a fake clock.

Every file the fake host writes lives in a temporary directory. The real
cluster at %LOCALAPPDATA%\\TN Investigation is never referenced.
"""

from __future__ import annotations

import base64
from pathlib import Path

from app.db.commands import TIMED_OUT, CommandResult
from app.db.paths import REQUIRED_EXECUTABLES, PostgresPaths

GOOD_CONF = """\
# test fixture, mirrors the approved T2 baseline
listen_addresses = '127.0.0.1'
port = 55432
unix_socket_directories = ''
password_encryption = 'scram-sha-256'
logging_collector = on
log_statement = 'none'
"""

GOOD_HBA = """\
# TYPE  DATABASE  USER  ADDRESS        METHOD
host    all       all   127.0.0.1/32   scram-sha-256
host    all       all   ::1/128        scram-sha-256
"""

FAKE_PID = 4242
PLAIN_SECRET = "PLAINTEXT-SECRET-XYZ"


def make_paths(root: Path) -> PostgresPaths:
    """Build a complete fake installation under ``root``."""
    bin_dir = root / "pgsql" / "bin"
    bin_dir.mkdir(parents=True)
    for name in REQUIRED_EXECUTABLES:
        (bin_dir / name).write_bytes(b"")
    app_dir = root / "app"
    data_dir = app_dir / "pgdata"
    data_dir.mkdir(parents=True)
    (data_dir / "PG_VERSION").write_text("18\n", encoding="ascii")
    (data_dir / "postgresql.conf").write_text(GOOD_CONF, encoding="utf-8")
    (data_dir / "pg_hba.conf").write_text(GOOD_HBA, encoding="utf-8")
    config_dir = app_dir / "config"
    config_dir.mkdir(parents=True)
    for name in ("db-owner.secret", "db-app.secret"):
        (config_dir / name).write_text(
            base64.b64encode(f"opaque blob for {name}".encode()).decode("ascii"), encoding="ascii"
        )
    return PostgresPaths(
        bin_dir=bin_dir,
        data_dir=data_dir,
        log_dir=app_dir / "pg-logs",
        owner_secret_file=config_dir / "db-owner.secret",
        app_secret_file=config_dir / "db-app.secret",
        lock_file=app_dir / "instance.lock",
    )


class FakeClock:
    """Time that only moves when the code under test sleeps."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


class FakeHost:
    """Records every command and simulates server state without starting anything."""

    def __init__(
        self,
        paths: PostgresPaths,
        *,
        version: str = "postgres (PostgreSQL) 18.7",
        accept_after: int = 1,
        start_rc: int = 0,
        stop_rc: int = 0,
        die_on_start: bool = False,
        lose_race: bool = False,
    ) -> None:
        self.paths = paths
        self.version = version
        self.accept_after = accept_after
        self.start_rc = start_rc
        self.stop_rc = stop_rc
        self.die_on_start = die_on_start
        self.lose_race = lose_race
        self.calls: list[tuple[str, ...]] = []
        self.server_running = False
        self.polls = 0
        self.alive: set[int] = set()

    # CommandRunner protocol
    def run(self, args: object, timeout: float) -> CommandResult:
        argv = tuple(str(a) for a in args)  # type: ignore[attr-defined]
        self.calls.append(argv)
        exe = Path(argv[0]).name
        if exe == "postgres.exe":
            return CommandResult(0, self.version + "\n", "")
        if exe == "pg_isready.exe":
            if not self.server_running:
                return CommandResult(2)
            self.polls += 1
            return CommandResult(0 if self.polls > self.accept_after else 2)
        if exe == "pg_ctl.exe" and "start" in argv:
            if self.start_rc != 0:
                return CommandResult(self.start_rc, "", "pg_ctl: could not start server")
            self._write_pid_file()
            self.polls = 0
            if self.lose_race:
                # Another launcher won between our check and our start. The real
                # pg_ctl was seen to hang here until the runner's timeout.
                self._write_opts("-c cluster_name=someone-else")
                self.server_running = True
                self.alive.add(FAKE_PID)
                return CommandResult(self.start_rc or TIMED_OUT, "", "command timed out")
            self._write_opts(argv[argv.index("-o") + 1])
            if self.die_on_start:
                self.server_running = False
                self.alive.discard(FAKE_PID)
            else:
                self.server_running = True
                self.alive.add(FAKE_PID)
            return CommandResult(0)
        if exe == "pg_ctl.exe" and "stop" in argv:
            if self.stop_rc != 0:
                return CommandResult(self.stop_rc, "", "pg_ctl: stop failed")
            self.server_running = False
            self.alive.discard(FAKE_PID)
            (self.paths.data_dir / "postmaster.pid").unlink(missing_ok=True)
            return CommandResult(0)
        return CommandResult(127, "", "unknown command")

    def pid_alive(self, pid: int) -> bool:
        return pid in self.alive

    def write_pid_file(self, pid: int = FAKE_PID) -> None:
        self.alive.add(pid)
        self._write_pid_file(pid)

    def _write_pid_file(self, pid: int = FAKE_PID) -> None:
        data = self.paths.data_dir.as_posix()
        (self.paths.data_dir / "postmaster.pid").write_text(
            f"{pid}\n{data}\n1700000000\n55432\n\n127.0.0.1\n1\n", encoding="utf-8"
        )

    def _write_opts(self, options: str) -> None:
        """PostgreSQL records its command line here once it holds the data directory."""
        (self.paths.data_dir / "postmaster.opts").write_text(f"postgres.exe {options}\n", encoding="utf-8")

    def commands_named(self, exe: str) -> list[tuple[str, ...]]:
        return [c for c in self.calls if Path(c[0]).name == exe]
