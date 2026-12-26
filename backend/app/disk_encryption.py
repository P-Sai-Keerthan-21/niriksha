"""Whether Windows encrypts the drive that holds the program's data (NFR Security).

Windows shows this to every user through the properties of the drive. The program cannot
switch it on; it can only say so.
"""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum
from pathlib import Path

from app.db.commands import SubprocessRunner


class Encryption(StrEnum):
    ON = "ON"
    OFF = "OFF"
    UNKNOWN = "UNKNOWN"


_SCRIPT = ("(New-Object -ComObject Shell.Application).NameSpace('{drive}').Self."
           "ExtendedProperty('System.Volume.BitLockerProtection')")
# 1 on, 3 being switched on, 5 paused; 2 off, 4 being switched off, 6 on but locked.
_MEANING = {"1": Encryption.ON, "6": Encryption.ON, "2": Encryption.OFF, "3": Encryption.OFF,
            "4": Encryption.OFF, "5": Encryption.OFF}


def _ask_windows(drive: str) -> str:
    result = SubprocessRunner().run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
         _SCRIPT.format(drive=drive)], 20.0)
    return result.stdout if result.returncode == 0 else ""


def of_drive(folder: Path, ask: Callable[[str], str] = _ask_windows) -> Encryption:
    drive = folder.resolve().drive
    if len(drive) != 2 or not drive[0].isalpha() or drive[1] != ":":
        return Encryption.UNKNOWN
    try:
        return _MEANING.get(ask(drive).strip(), Encryption.UNKNOWN)
    except OSError:
        return Encryption.UNKNOWN
