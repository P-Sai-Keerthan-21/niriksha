"""Runs ``page_child`` and passes on what it recognises, one page at a time."""

from __future__ import annotations

import json
import os
import subprocess
import threading
from collections.abc import Generator
from contextlib import closing
from pathlib import Path
from typing import Any, NamedTuple

from app.child_process import child_command
from app.ocr.pages import Piece
from app.parsers.source_file import ImportFileError

SILENT_SECONDS = {"read": 180.0, "picture": 60.0}  # for one page, or for loading the engine
MAX_KILLED = 3  # pages in a row that end the child: then the file is given up
_BACKEND = Path(__file__).resolve().parents[2]


class ReadPage(NamedTuple):
    page: int
    page_count: int
    pieces: list[Piece] | None  # None: this page could not be read


def _messages(mode: str, page: int, path: Path, sha256: str) -> Generator[dict[str, Any]]:
    """Everything after the hash, which has to be that of the registered file."""
    child = subprocess.Popen(
        [*child_command("app.ocr.page_child"), mode, str(page), os.path.abspath(path)],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        cwd=_BACKEND if _BACKEND.is_dir() else None,
        env={k: v for k, v in os.environ.items() if not k.upper().startswith("PG")},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))  # the window stays usable
    assert child.stdout is not None
    try:
        proven = False
        while True:
            silent = threading.Timer(SILENT_SECONDS[mode], child.kill)
            silent.daemon = True
            silent.start()
            data = child.stdout.readline()
            silent.cancel()
            if not data.endswith(b"\n"):
                raise ImportFileError("FILE_TOO_COMPLEX")
            message = json.loads(data)
            if "error" in message:
                raise ImportFileError(message["error"])
            if not proven:
                if message.get("sha256") != sha256:
                    raise ImportFileError("EVIDENCE_CHANGED")
                proven = True
            if "end" in message:
                return
            yield message
    finally:
        child.kill()
        child.stdout.close()
        child.wait()


def read_pages(path: Path, sha256: str, first: int = 1) -> Generator[ReadPage]:
    """Pages from ``first`` on. A page that ends the child counts as failed, not the file."""
    count, expected, killed = 0, first, 0
    while True:
        try:
            with closing(_messages("read", expected, path, sha256)) as messages:
                for message in messages:
                    count = message.get("pages", count)
                    if "page" not in message:
                        if expected > count:
                            return
                        continue
                    failed = message.get("failed", False)
                    expected, killed = message["page"] + 1, 0
                    yield ReadPage(message["page"], count, None if failed else [
                        Piece(**one) for one in message["pieces"]])
            return
        except ImportFileError as problem:
            if problem.code != "FILE_TOO_COMPLEX" or not 1 <= expected <= count:
                raise
            killed += 1
            if killed == MAX_KILLED:
                raise
            yield ReadPage(expected, count, None)
            expected += 1


def page_picture(path: Path, sha256: str, page: int) -> str:
    """One page as a PNG in base64, drawn again by the child."""
    with closing(_messages("picture", page, path, sha256)) as messages:
        for message in messages:
            if "png" in message:
                return message["png"]
    raise ImportFileError("NO_SUCH_PAGE")
