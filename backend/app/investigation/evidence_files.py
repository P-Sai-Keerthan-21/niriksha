"""Finds and hashes evidence files. Files are only ever opened for reading (FR-4.2)."""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path


class EvidenceFileError(Exception):
    """The file is outside the case folder, missing or unreadable. Names no path."""


@dataclass(frozen=True)
class FileIdentity:
    filename: str
    relative_path: str
    file_format: str
    size_bytes: int
    sha256: str
    modified_at: datetime


MAX_FILES = 10_000
_UNREADABLE = "evidence file is missing or cannot be read"
_SYSTEM_FILES = frozenset({"desktop.ini", "thumbs.db"})


def list_files(folder: Path) -> list[str]:
    """Relative paths of every file under ``folder``, without following links.

    A link could lead out of the case folder, or in a circle.
    """
    found: list[str] = []
    try:
        for path in _walk(folder):
            found.append(path.relative_to(folder).as_posix())
            if len(found) > MAX_FILES:
                raise EvidenceFileError(f"the folder holds more than {MAX_FILES} files")
    except OSError:
        raise EvidenceFileError("the case folder is not available") from None
    return sorted(found)


def _walk(folder: Path) -> Iterator[Path]:
    with os.scandir(folder) as entries:
        for entry in entries:
            if entry.is_symlink() or entry.is_junction():
                continue
            if entry.is_dir(follow_symlinks=False):
                yield from _walk(Path(entry.path))
            elif entry.name.lower() not in _SYSTEM_FILES and not entry.name.startswith("~$"):
                yield Path(entry.path)


def locate_file(folder: Path, relative_path: str) -> Path:
    """The real path of a file that must lie inside ``folder``."""
    try:
        root = folder.resolve(strict=True)
        path = (root / relative_path).resolve(strict=True)
        if path.is_relative_to(root) and path.is_file():
            return path
    except (OSError, ValueError):
        raise EvidenceFileError(_UNREADABLE) from None
    raise EvidenceFileError("evidence file is not inside the case folder")


def identify_file(folder: Path, relative_path: str) -> FileIdentity:
    """Hash a file that must lie inside ``folder``, after following any links."""
    path = locate_file(folder, relative_path)
    try:
        root = folder.resolve(strict=True)
        digest = hashlib.sha256()
        size = 0
        with path.open("rb") as handle:
            while chunk := handle.read(1024 * 1024):
                digest.update(chunk)
                size += len(chunk)
        modified = datetime.fromtimestamp(path.stat().st_mtime, UTC)
    except (OSError, ValueError):
        raise EvidenceFileError(_UNREADABLE) from None
    extension = path.suffix[1:].upper()
    return FileIdentity(
        filename=path.name,
        relative_path=path.relative_to(root).as_posix(),
        file_format=extension if re.fullmatch(r"[A-Z0-9]{1,10}", extension) else "UNKNOWN",
        size_bytes=size,
        sha256=digest.hexdigest(),
        modified_at=modified,
    )
