"""Subprocess execution and process inspection for the lifecycle manager.

Commands run with a fixed argument list and no shell. PostgreSQL environment
variables such as PGPASSWORD are removed from the child environment, so a
credential can never leak through the environment of a PostgreSQL tool.
"""

from __future__ import annotations

import ctypes
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Protocol

TIMED_OUT = -1
_PASSWORD_FIELD = re.compile(r"(?i)\b(password|passwd|pwd)(\s*[=:]\s*)\S+")


@dataclass(frozen=True)
class CommandResult:
    returncode: int
    stdout: str = ""
    stderr: str = ""


class CommandRunner(Protocol):
    def run(self, args: Sequence[str], timeout: float) -> CommandResult: ...


class SubprocessRunner:
    """Runs a PostgreSQL tool with a bounded timeout and a scrubbed environment.

    Output goes to temporary files, not pipes. ``pg_ctl start`` leaves behind a
    server that inherits its output handles, and reading a pipe would block
    until that server exits, even after the timeout has expired.
    """

    def run(self, args: Sequence[str], timeout: float) -> CommandResult:
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PG")}
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            try:
                completed = subprocess.run(
                    list(args),
                    stdout=out,
                    stderr=err,
                    timeout=timeout,
                    stdin=subprocess.DEVNULL,
                    env=env,
                    shell=False,
                    check=False,
                    creationflags=creationflags,
                )
            except subprocess.TimeoutExpired:
                return CommandResult(returncode=TIMED_OUT, stderr="command timed out")
            except OSError as exc:
                return CommandResult(
                    returncode=-2, stderr=f"command could not start (errno {exc.errno})"
                )
            return CommandResult(completed.returncode, _read_back(out), _read_back(err))


def _read_back(stream: IO[bytes]) -> str:
    stream.seek(0)
    return stream.read().decode("utf-8", errors="replace")


@dataclass(frozen=True)
class PostmasterInfo:
    """The first lines of postmaster.pid: PID, data directory and port."""

    pid: int
    data_dir: str
    port: int


def read_postmaster_info(data_dir: Path) -> PostmasterInfo | None:
    try:
        lines = (data_dir / "postmaster.pid").read_text(encoding="utf-8", errors="replace").splitlines()
        return PostmasterInfo(pid=int(lines[0]), data_dir=lines[1], port=int(lines[3]))
    except (OSError, ValueError, IndexError):
        return None


def read_postmaster_options(data_dir: Path) -> str:
    """Command line of the server that last held the data directory, or "".

    PostgreSQL writes this file only after it has locked the data directory, so
    a server that loses a startup race never overwrites the winner's record.
    """
    return tail_text(data_dir / "postmaster.opts", lines=1)


def same_path(recorded: str, expected: Path) -> bool:
    """Compare a path written by PostgreSQL with ours, ignoring separator and case."""

    def norm(value: str) -> str:
        return os.path.normcase(os.path.normpath(value.replace("/", os.sep)))

    return norm(recorded) == norm(str(expected))


def process_alive(pid: int) -> bool:
    """Return True if a process with this PID exists and has not exited (Windows)."""
    if sys.platform != "win32":
        raise OSError("process_alive is only implemented for Windows")
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    query_limited_information = 0x1000
    still_active = 259
    handle = kernel32.OpenProcess(query_limited_information, 0, pid)
    if not handle:
        return False
    try:
        code = ctypes.c_uint32()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        return code.value == still_active
    finally:
        kernel32.CloseHandle(handle)


def tail_text(path: Path, lines: int = 20) -> str:
    try:
        content = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(content[-lines:])


def redact(text: str) -> str:
    """Remove password-looking values from any diagnostic text before it is shown."""
    return _PASSWORD_FIELD.sub(lambda m: f"{m.group(1)}{m.group(2)}[redacted]", text)
