"""One source of lines for every parser: delimited text, Excel or a text-layer PDF.

Text is read here. Excel and PDF files are read by ``table_child`` in a separate
process, because they are untrusted input for large libraries.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from collections import Counter
from collections.abc import Generator, Iterator
from pathlib import Path
from typing import NamedTuple

from app.child_process import child_command
from app.investigation.models import FileType
from app.parsers.source_file import MAX_LINE_CHARACTERS, ImportFileError, read_lines

# The child has a limit on processor time as well. This one ends a child that waits.
SILENT_SECONDS = 180.0
_BACKEND = Path(__file__).resolve().parents[2]


class SourceLine(NamedTuple):
    """A line of text, or a row of cells. A line over the limits has neither.

    ``number`` is the line in a text file, the row in a sheet, or the running line
    in a PDF, where empty lines count too. ``doubtful`` holds the positions of cells
    whose last digits Excel may have lost. ``spans`` holds the left and right edge of
    each text on a PDF line; two spaces separate those texts in ``text``.
    """

    number: int
    place: str | None  # sheet name, or "p. 3"
    cells: list[str] | None
    text: str | None
    doubtful: tuple[int, ...] = ()
    spans: tuple[tuple[float, float], ...] = ()


class TableLines(Iterator[SourceLine]):
    """The lines, and ``warnings`` about parts that could not be read (known at the end)."""

    def __init__(self, lines: Generator[SourceLine], warnings: Counter[str]) -> None:
        self._lines, self.warnings = lines, warnings

    def __next__(self) -> SourceLine:
        return next(self._lines)

    def close(self) -> None:
        self._lines.close()


def open_table(path: Path, file_type: FileType, encoding: str, expected_sha256: str) -> TableLines:
    """Start reading. ``encoding`` is used for text only.

    Raises ImportFileError at any point up to the end, EVIDENCE_CHANGED among others,
    so nothing may be kept before the lines have ended.
    """
    warnings: Counter[str] = Counter()
    if file_type in (FileType.CSV, FileType.TEXT):
        return TableLines(_text_lines(path, encoding, expected_sha256), warnings)
    if file_type in (FileType.EXCEL, FileType.PDF_TEXT):
        return TableLines(_child_lines(path, expected_sha256, warnings), warnings)
    raise ImportFileError("FILE_TYPE_NOT_SUPPORTED")


def _text_lines(path: Path, encoding: str, expected_sha256: str) -> Generator[SourceLine]:
    for number, text in read_lines(path, encoding, expected_sha256):
        yield SourceLine(number, None, None, text)


class _Watch:
    """Kills the child when we have waited too long for its next line."""

    def __init__(self, child: subprocess.Popen[bytes]) -> None:
        self._child = child
        self.waiting_since: float | None = None
        self.expired = False
        self._stop = threading.Event()
        threading.Thread(target=self._run, name="table-watch", daemon=True).start()

    def _run(self) -> None:
        while not self._stop.wait(0.25):
            since = self.waiting_since
            if since is not None and time.monotonic() - since > SILENT_SECONDS:
                self.expired = True
                self._child.kill()
                return

    def stop(self) -> None:
        self._stop.set()


def _child_lines(
    path: Path, expected_sha256: str, warnings: Counter[str]
) -> Generator[SourceLine]:
    child = subprocess.Popen(
        [*child_command("app.parsers.table_child"), os.path.abspath(path)],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        cwd=_BACKEND if _BACKEND.is_dir() else None, bufsize=1024 * 1024,
        env={k: v for k, v in os.environ.items() if not k.upper().startswith("PG")},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    assert child.stdout is not None
    watch = _Watch(child)
    place: str | None = None
    proven = ended = False
    try:
        while True:
            watch.waiting_since = time.monotonic()
            data = child.stdout.readline()
            watch.waiting_since = None
            if not data.endswith(b"\n"):  # the child was ended in the middle
                break
            try:
                message = json.loads(data)
            except ValueError:
                break
            if isinstance(message, list):
                if not proven:
                    break
                number, content, positions = message
                if isinstance(content, list):
                    yield SourceLine(number, place, content, None, tuple(positions))
                else:
                    text = content if len(content) <= MAX_LINE_CHARACTERS else None
                    yield SourceLine(number, place, None, text, (),
                                     tuple((left, right) for left, right in positions))
            elif "place" in message:
                place = message["place"]
            elif "sha256" in message:
                if message["sha256"] != expected_sha256:
                    raise ImportFileError("EVIDENCE_CHANGED")
                proven = True
            elif "warning" in message:
                warnings[message["warning"]] += 1
            elif "error" in message:
                raise ImportFileError(message["error"])
            else:
                ended = True
                break
        if not ended:
            raise ImportFileError("TOO_SLOW" if watch.expired else "FILE_TOO_COMPLEX")
    finally:
        watch.stop()
        child.kill()
        child.stdout.close()
        child.wait()
