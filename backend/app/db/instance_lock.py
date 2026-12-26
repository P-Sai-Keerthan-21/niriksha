"""One process at a time may manage the cluster: the sidecar or an admin command.

Without this, an admin command that started PostgreSQL would stop it on exit
while a sidecar launched in the meantime was still using it.
"""

from __future__ import annotations

import msvcrt
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.db.errors import InstanceLocked


@contextmanager
def instance_lock(lock_file: Path) -> Iterator[None]:
    """Hold the lock for the block, or raise at once if another process has it.

    Windows releases it when the process ends, even if it is killed, so a
    leftover lock file never blocks the next start.
    """
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    with lock_file.open("a+b") as handle:
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise InstanceLocked(
                "another NIRIKSHA process is using the database; close it first"
            ) from None
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
