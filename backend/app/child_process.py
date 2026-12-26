"""How this program starts a copy of itself to open an untrusted file.

Packaged with PyInstaller there is no ``python -m``: the program is its own
interpreter, and its entry point must handle ``--child <module> ...``.
"""

from __future__ import annotations

import ctypes
import sys

from app import network_guard


def child_command(module: str) -> list[str]:
    """The start of a command line that runs ``module`` as a program."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--child", module]
    return [sys.executable, "-m", module]


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", ctypes.c_uint32),
        ("min_working_set", ctypes.c_size_t), ("max_working_set", ctypes.c_size_t),
        ("active_processes", ctypes.c_uint32), ("affinity", ctypes.c_size_t),
        ("priority", ctypes.c_uint32), ("scheduling", ctypes.c_uint32),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("basic", _BasicLimits), ("io_counters", ctypes.c_uint64 * 6),
        ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t),
        ("peak_process_memory", ctypes.c_size_t), ("peak_job_memory", ctypes.c_size_t),
    ]


_EXTENDED_LIMITS = 9
_PROCESS_TIME, _ACTIVE_PROCESSES, _PROCESS_MEMORY, _DIE_ON_CRASH = 0x2, 0x8, 0x100, 0x400


def limit_this_process(memory_bytes: int, cpu_seconds: int) -> None:
    """Put this process in a Windows job that it cannot leave, before it opens a file.

    Too much memory is a MemoryError here, too much processor time ends the process,
    and it cannot start another one. The process limits itself, so there is no moment
    in which it runs without limits, and Python's own launcher is not in the way.
    """
    network_guard.install()  # for Python code; it does not hold back a hijacked C library
    if sys.platform != "win32":
        raise OSError("limits are only implemented for Windows")
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    kernel32.SetInformationJobObject.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    kernel32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]

    limits = _ExtendedLimits()
    limits.basic.flags = _PROCESS_TIME | _ACTIVE_PROCESSES | _PROCESS_MEMORY | _DIE_ON_CRASH
    limits.basic.process_time = cpu_seconds * 10_000_000  # in units of 100 ns
    limits.basic.active_processes = 1
    limits.process_memory = memory_bytes
    job = kernel32.CreateJobObjectW(None, None)  # stays open until this process ends
    if not (
        job
        and kernel32.SetInformationJobObject(
            job, _EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits))
        and kernel32.AssignProcessToJobObject(job, kernel32.GetCurrentProcess())
    ):
        raise ctypes.WinError(ctypes.get_last_error())
