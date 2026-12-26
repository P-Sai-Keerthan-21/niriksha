"""Lifecycle manager for the one PostgreSQL instance this sidecar may own.

Ownership rules:
* A server started by this manager is "owned" and is the only server it stops.
* A server that already accepts connections when the manager starts is
  "external". It is used read-only from the lifecycle's point of view and is
  never stopped.
* Each manager labels its launch with a random ``cluster_name``. PostgreSQL
  records it in postmaster.opts, which proves who launched the running server
  even if two launchers start at the same moment.
* Before any stop, including cleanup after a failed start, that label must
  match. A normal shutdown also re-checks the PID and data directory.

Startup never trusts a successful ``pg_ctl`` exit alone. Readiness is proven
by ``pg_isready`` inside a bounded wait, and the wait ends early if the
process recorded in postmaster.pid exits.

This module needs no database credential and never reads one.
"""

from __future__ import annotations

import logging
import re
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from app.db.commands import (
    CommandResult,
    CommandRunner,
    PostmasterInfo,
    SubprocessRunner,
    process_alive,
    read_postmaster_info,
    read_postmaster_options,
    redact,
    same_path,
    tail_text,
)
from app.db.config_check import REQUIRED_SETTINGS, check_pg_hba, check_postgresql_conf
from app.db.errors import (
    ConfigError,
    DatabaseUnavailable,
    LifecycleError,
    PostgresSetupError,
    ProcessExitedDuringStartup,
    ServerStateAmbiguous,
    StartupError,
    StartupTimeout,
)
from app.db.paths import PG_HOST, PG_MAJOR, PG_PORT, PostgresPaths

logger = logging.getLogger("tn.db.lifecycle")

_VERSION = re.compile(r"\(PostgreSQL\)\s+(\d+)")


class LifecycleState(Enum):
    NOT_STARTED = "not_started"
    STARTING = "starting"
    RUNNING_OWNED = "running_owned"
    RUNNING_EXTERNAL = "running_external"
    STOPPING = "stopping"
    STOPPED = "stopped"
    FAILED = "failed"


@dataclass(frozen=True)
class StartOutcome:
    state: LifecycleState
    owned: bool
    pid: int | None


@dataclass(frozen=True)
class ShutdownOutcome:
    stopped: bool
    owned: bool
    reason: str
    hook_failures: tuple[str, ...] = ()


ShutdownHook = Callable[[], None]


class PostgresLifecycle:
    """Starts, watches and stops the PostgreSQL instance owned by this sidecar."""

    def __init__(
        self,
        paths: PostgresPaths,
        runner: CommandRunner | None = None,
        *,
        readiness_timeout: float = 30.0,
        launch_timeout: float = 20.0,
        shutdown_timeout: float = 30.0,
        hook_timeout: float = 10.0,
        poll_interval: float = 0.5,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        pid_alive: Callable[[int], bool] = process_alive,
    ) -> None:
        self._paths = paths
        self._runner: CommandRunner = runner if runner is not None else SubprocessRunner()
        self._readiness_timeout = readiness_timeout
        self._launch_timeout = launch_timeout
        self._shutdown_timeout = shutdown_timeout
        self._hook_timeout = hook_timeout
        self._poll_interval = poll_interval
        self._clock = clock
        self._sleep = sleep
        self._pid_alive = pid_alive
        self._launch_label = f"tn-sidecar-{secrets.token_hex(8)}"  # an identifier, not a secret
        self._lock = threading.RLock()
        self._state = LifecycleState.NOT_STARTED
        self._owned: PostmasterInfo | None = None
        self._accepting_work = True
        self._hooks: list[tuple[str, ShutdownHook]] = []
        self._shutdown_result: ShutdownOutcome | None = None
        self._last_error: str | None = None

    # ----- public state -------------------------------------------------

    @property
    def state(self) -> LifecycleState:
        return self._state

    @property
    def last_error(self) -> str | None:
        """The most recent failure message. It never contains credentials."""
        return self._last_error

    def register_shutdown_hook(self, name: str, hook: ShutdownHook) -> None:
        """Register work to finish before PostgreSQL stops, such as closing a pool.

        Hooks run in reverse registration order. A hook that raises or hangs is
        recorded by name and exception type only, and shutdown continues.
        """
        with self._lock:
            self._hooks.append((name, hook))

    def require_database_work_allowed(self) -> None:
        """Raise unless the application may start new database work."""
        if not self._accepting_work:
            raise DatabaseUnavailable("sidecar is shutting down; new database work is refused")
        if self._state not in (LifecycleState.RUNNING_OWNED, LifecycleState.RUNNING_EXTERNAL):
            raise DatabaseUnavailable(f"PostgreSQL is not available (state: {self._state.value})")

    # ----- startup ------------------------------------------------------

    def start(self) -> StartOutcome:
        with self._lock:
            if self._state in (LifecycleState.RUNNING_OWNED, LifecycleState.RUNNING_EXTERNAL):
                return StartOutcome(self._state, self._owned is not None, self._owned_pid())
            if self._state in (LifecycleState.STARTING, LifecycleState.STOPPING):
                raise LifecycleError("a PostgreSQL lifecycle transition is already in progress")
            if self._shutdown_result is not None:
                raise LifecycleError("sidecar has shut down; PostgreSQL will not be started again")
            self._state = LifecycleState.STARTING
            try:
                return self._start_locked()
            except PostgresSetupError as exc:
                self._state = LifecycleState.FAILED
                self._last_error = str(exc)
                logger.error("PostgreSQL start failed: %s", exc)
                raise

    def _start_locked(self) -> StartOutcome:
        p = self._paths
        p.validate_executables()
        p.validate_data_dir()
        self._check_version()
        check_postgresql_conf((p.data_dir / "postgresql.conf").read_text(encoding="utf-8"))
        check_pg_hba((p.data_dir / "pg_hba.conf").read_text(encoding="utf-8"))
        p.log_dir.mkdir(parents=True, exist_ok=True)

        if self._is_ready():
            self._state = LifecycleState.RUNNING_EXTERNAL
            self._owned = None
            logger.info(
                "PostgreSQL already accepts connections on %s:%d; not owned by this sidecar",
                PG_HOST,
                PG_PORT,
            )
            return StartOutcome(LifecycleState.RUNNING_EXTERNAL, False, None)

        stale = read_postmaster_info(p.data_dir)
        if stale is not None and self._pid_alive(stale.pid):
            raise ServerStateAmbiguous(
                "a PostgreSQL process is recorded for this data directory but does not accept "
                "connections; refusing to start a second instance"
            )
        stale_pid = stale.pid if stale is not None else None

        launch = self._run(self._start_args(), self._launch_timeout)
        if launch.returncode != 0:
            # pg_ctl can time out or fail after the server process has started.
            self._cleanup_failed_start()
            raise StartupError(
                f"pg_ctl start failed (exit code {launch.returncode})",
                diagnostics=self._diagnostics(launch),
            )

        deadline = self._clock() + self._readiness_timeout
        while True:
            if self._is_ready():
                info = read_postmaster_info(p.data_dir)
                if (
                    info is None
                    or info.pid == stale_pid
                    or info.port != PG_PORT
                    or not self._launched_by_us()
                ):
                    raise StartupError(
                        "PostgreSQL is running but was not launched by this sidecar",
                        diagnostics=self._diagnostics(None),
                    )
                self._owned = info
                self._state = LifecycleState.RUNNING_OWNED
                self._last_error = None
                logger.info("PostgreSQL ready on %s:%d (owned, pid %d)", PG_HOST, PG_PORT, info.pid)
                return StartOutcome(LifecycleState.RUNNING_OWNED, True, info.pid)

            info = read_postmaster_info(p.data_dir)
            if info is not None and info.pid != stale_pid and not self._pid_alive(info.pid):
                raise ProcessExitedDuringStartup(
                    "PostgreSQL process exited before it became ready",
                    diagnostics=self._diagnostics(launch),
                )
            if self._clock() >= deadline:
                self._cleanup_failed_start()
                raise StartupTimeout(
                    f"PostgreSQL did not become ready within {self._readiness_timeout:g} seconds",
                    diagnostics=self._diagnostics(launch),
                )
            self._sleep(self._poll_interval)

    def _cleanup_failed_start(self) -> None:
        """Stop the instance this manager launched, so a failed start leaves nothing behind."""
        if read_postmaster_info(self._paths.data_dir) is None:
            return
        if not self._launched_by_us():
            logger.warning("another launcher started PostgreSQL first; leaving it running")
            return
        result = self._run(self._stop_args(), self._shutdown_timeout + 10)
        if result.returncode != 0:
            logger.error(
                "cleanup after failed start did not complete (exit code %d); manual check needed",
                result.returncode,
            )

    # ----- shutdown -----------------------------------------------------

    def shutdown(self) -> ShutdownOutcome:
        """Stop the server only if this sidecar started it. Safe to call repeatedly."""
        with self._lock:
            if self._shutdown_result is not None:
                return self._shutdown_result
            self._accepting_work = False

            if self._state is not LifecycleState.RUNNING_OWNED or self._owned is None:
                outcome = ShutdownOutcome(
                    stopped=False,
                    owned=False,
                    reason="no PostgreSQL instance was started by this sidecar; nothing stopped",
                )
                self._shutdown_result = outcome
                logger.info("shutdown: %s", outcome.reason)
                return outcome

            self._state = LifecycleState.STOPPING
            hook_failures = tuple(self._run_hooks())

            if not self._ownership_still_valid():
                self._state = LifecycleState.FAILED
                outcome = ShutdownOutcome(
                    stopped=False,
                    owned=True,
                    reason=(
                        "postmaster.pid no longer matches the instance this sidecar started; "
                        "refusing to stop it"
                    ),
                    hook_failures=hook_failures,
                )
                self._shutdown_result = outcome
                logger.error("shutdown refused: %s", outcome.reason)
                return outcome

            result = self._run(self._stop_args(), self._shutdown_timeout + 10)
            stopped = result.returncode == 0 and self._wait_until_stopped()
            if stopped:
                self._state = LifecycleState.STOPPED
                outcome = ShutdownOutcome(
                    stopped=True, owned=True, reason="stopped cleanly", hook_failures=hook_failures
                )
                self._owned = None
                logger.info("PostgreSQL stopped cleanly")
            else:
                self._state = LifecycleState.FAILED
                detail = self._diagnostics(result)
                outcome = ShutdownOutcome(
                    stopped=False,
                    owned=True,
                    reason=f"pg_ctl stop did not complete (exit code {result.returncode}): {detail}",
                    hook_failures=hook_failures,
                )
                logger.error("shutdown failed: exit code %d", result.returncode)
            self._shutdown_result = outcome
            return outcome

    def _run_hooks(self) -> list[str]:
        failures: list[str] = []
        for name, hook in reversed(self._hooks):
            done = threading.Event()
            errors: list[BaseException] = []

            def target(fn: ShutdownHook = hook) -> None:
                try:
                    fn()
                except BaseException as exc:  # noqa: BLE001 - recorded by type only
                    errors.append(exc)
                finally:
                    done.set()

            worker = threading.Thread(target=target, name=f"shutdown-hook-{name}", daemon=True)
            worker.start()
            if not done.wait(self._hook_timeout):
                failures.append(f"{name}: timed out")
            elif errors:
                failures.append(f"{name}: {type(errors[0]).__name__}")
        return failures

    def _ownership_still_valid(self) -> bool:
        if self._owned is None:
            return False
        info = read_postmaster_info(self._paths.data_dir)
        return (
            info is not None
            and info.pid == self._owned.pid
            and same_path(info.data_dir, self._paths.data_dir)
            and self._launched_by_us()
        )

    def _launched_by_us(self) -> bool:
        return self._launch_label in read_postmaster_options(self._paths.data_dir)

    def _wait_until_stopped(self) -> bool:
        deadline = self._clock() + self._shutdown_timeout
        while True:
            owned_pid = self._owned.pid if self._owned is not None else None
            process_gone = owned_pid is None or not self._pid_alive(owned_pid)
            if process_gone and not self._is_ready():
                return True
            if self._clock() >= deadline:
                return False
            self._sleep(self._poll_interval)

    # ----- helpers ------------------------------------------------------

    def _owned_pid(self) -> int | None:
        return self._owned.pid if self._owned is not None else None

    def _run(self, args: list[str], timeout: float) -> CommandResult:
        return self._runner.run(args, timeout)

    def _is_ready(self) -> bool:
        result = self._run(
            [str(self._paths.pg_isready), "-h", PG_HOST, "-p", str(PG_PORT), "-t", "2"],
            timeout=5,
        )
        return result.returncode == 0

    def _check_version(self) -> None:
        result = self._run([str(self._paths.postgres), "--version"], timeout=10)
        match = _VERSION.search(result.stdout) if result.returncode == 0 else None
        if match is None or int(match.group(1)) != PG_MAJOR:
            raise ConfigError(f"bundled PostgreSQL is not major version {PG_MAJOR}")

    def _start_args(self) -> list[str]:
        settings = {**REQUIRED_SETTINGS, "cluster_name": self._launch_label}
        options = " ".join(f"-c {name}={value}" for name, value in settings.items())
        return [
            str(self._paths.pg_ctl),
            "-D",
            str(self._paths.data_dir),
            "-l",
            str(self._paths.log_dir / "startup.log"),
            "-o",
            f"-p {PG_PORT} {options}",
            "start",
        ]

    def _stop_args(self) -> list[str]:
        return [
            str(self._paths.pg_ctl),
            "-D",
            str(self._paths.data_dir),
            "-m",
            "fast",
            "-t",
            str(int(self._shutdown_timeout)),
            "stop",
        ]

    def _diagnostics(self, result: CommandResult | None) -> str:
        """Redacted excerpts for the operator: command stderr plus the newest server log tail."""
        parts: list[str] = []
        if result is not None and result.stderr.strip():
            parts.append(result.stderr.strip()[-500:])
        logs = sorted(
            self._paths.log_dir.glob("*.log"),
            key=lambda path: path.stat().st_mtime if path.exists() else 0,
        )
        if logs:
            parts.append(f"[{logs[-1].name}]\n" + tail_text(logs[-1], lines=20))
        return redact("\n".join(parts))
