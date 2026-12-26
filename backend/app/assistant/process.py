"""Starts our own Ollama, separate from any that the user runs.

It listens on a free port of this computer, has its cloud features off, and belongs to
a Windows job object: when the sidecar ends in any way, even by a crash, Windows ends
Ollama and the model process that Ollama starts.
"""

from __future__ import annotations

import ctypes
import os
import socket
import subprocess
from collections.abc import Sequence
from ctypes import wintypes
from pathlib import Path
from typing import IO

HOST = "127.0.0.1"
PROGRAMS_VARIABLE = "LOCALAPPDATA"  # Ollama is installed for one user
# Nothing listens here. Ollama sends requests to other computers through this
# "proxy", so they fail; requests to this computer do not use it.
NOWHERE = "http://127.0.0.1:9"

_KILL_ON_CLOSE = 0x2000
_EXTENDED_LIMITS = 9


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("Basic", _BasicLimits), ("IoInfo", ctypes.c_uint64 * 6), ("Memory", ctypes.c_size_t * 4),
    ]


def _kernel32() -> ctypes.WinDLL:
    library = ctypes.WinDLL("kernel32", use_last_error=True)
    library.CreateJobObjectW.restype = wintypes.HANDLE
    library.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    library.SetInformationJobObject.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    library.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    library.CloseHandle.argtypes = [wintypes.HANDLE]
    return library


class _MemoryStatus(ctypes.Structure):
    _fields_ = [("Length", wintypes.DWORD), ("Load", wintypes.DWORD), *(
        (name, ctypes.c_uint64) for name in (
            "TotalPhys", "AvailPhys", "TotalPageFile", "AvailPageFile", "TotalVirtual",
            "AvailVirtual", "AvailExtendedVirtual"))]


def free_memory() -> int:
    """What Windows can still promise to programs now, RAM and page file together, in bytes."""
    status = _MemoryStatus(Length=ctypes.sizeof(_MemoryStatus))
    ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(status))
    return status.AvailPageFile


class ModelProcess:
    def __init__(self, popen: subprocess.Popen[bytes], job: int, port: int) -> None:
        self.popen = popen
        self.port = port
        self._job: int | None = job

    def alive(self) -> bool:
        return self.popen.poll() is None

    def stop(self) -> None:
        """Closing the only handle of the job ends every process in it."""
        if self._job is not None:
            _kernel32().CloseHandle(self._job)
            self._job = None
            self.popen.wait(timeout=10)


def start(
    command: Sequence[str], env: dict[str, str], port: int,
    stdout: int | IO[bytes] = subprocess.DEVNULL,
) -> ModelProcess:
    kernel32 = _kernel32()
    job = kernel32.CreateJobObjectW(None, None)
    limits = _ExtendedLimits()
    limits.Basic.LimitFlags = _KILL_ON_CLOSE
    if not job or not kernel32.SetInformationJobObject(
        job, _EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits)
    ):
        raise OSError("the job object could not be created")
    try:
        popen = subprocess.Popen(
            list(command), env=env, stdin=subprocess.DEVNULL, stdout=stdout,
            stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        # Its first own process starts much later than this call.
        if not kernel32.AssignProcessToJobObject(job, int(popen._handle)):  # type: ignore[attr-defined]
            popen.kill()
            popen.wait()
            raise OSError("the process could not be placed in the job object")
    except BaseException:
        kernel32.CloseHandle(job)
        raise
    return ModelProcess(popen, job, port)


def environment(port: int) -> dict[str, str]:
    """The user's own Ollama settings do not apply, except where the models are stored."""
    env = {
        name: value for name, value in os.environ.items()
        if name.upper() == "OLLAMA_MODELS"
        or not (name.upper().startswith("OLLAMA") or name.upper().endswith("_PROXY"))
    }
    return env | {
        "OLLAMA_HOST": f"{HOST}:{port}", "OLLAMA_NO_CLOUD": "1", "OLLAMA_NUM_PARALLEL": "1",
        "OLLAMA_MAX_LOADED_MODELS": "1", "OLLAMA_NOPRUNE": "1",
        "HTTP_PROXY": NOWHERE, "HTTPS_PROXY": NOWHERE, "NO_PROXY": "127.0.0.1,localhost",
    }


def launch() -> ModelProcess:
    """Start the installed Ollama. Its output is discarded, so it cannot store questions."""
    program = Path(os.environ.get(PROGRAMS_VARIABLE, "")) / "Programs" / "Ollama" / "ollama.exe"
    if not program.is_file():
        raise FileNotFoundError("Ollama is not installed")
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        port = probe.getsockname()[1]
    return start([str(program), "serve"], environment(port), port)
