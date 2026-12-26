"""Reads a text evidence file line by line, and proves which bytes were read.

The file is read twice: once to check its hash and find the encoding, once to
parse it. The second read is hashed as well, so records can only be kept if they
came from exactly the bytes that were registered as evidence.
"""

from __future__ import annotations

import codecs
import hashlib
import io
import os
from collections.abc import Iterator
from pathlib import Path

MAX_FILE_BYTES = 1024 * 1024 * 1024
MAX_LINE_CHARACTERS = 20_000
_CHUNK = 1024 * 1024


class ImportFileError(Exception):
    """The whole file cannot be imported. Holds a code and field names, never content."""

    def __init__(self, code: str, fields: tuple[str, ...] = ()) -> None:
        super().__init__(code)
        self.code = code
        self.fields = fields


def check_file(path: Path, expected_sha256: str) -> str:
    """Verify the hash and return the encoding: utf-8-sig, utf-16 or cp1252."""
    digest = hashlib.sha256()
    utf8 = codecs.getincrementaldecoder("utf-8")()
    is_utf8 = True
    with path.open("rb") as handle:
        if os.fstat(handle.fileno()).st_size > MAX_FILE_BYTES:
            raise ImportFileError("FILE_TOO_LARGE")
        head = handle.read(2)
        handle.seek(0)
        while chunk := handle.read(_CHUNK):
            digest.update(chunk)
            if is_utf8:
                is_utf8 = _decodes(utf8, chunk)
    if digest.hexdigest() != expected_sha256:
        raise ImportFileError("EVIDENCE_CHANGED")
    if head in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE):
        return "utf-16"
    return "utf-8-sig" if is_utf8 and _decodes(utf8, b"", final=True) else "cp1252"


def _decodes(decoder: codecs.IncrementalDecoder, data: bytes, final: bool = False) -> bool:
    try:
        decoder.decode(data, final)
    except UnicodeDecodeError:
        return False
    return True


class _HashingReader(io.RawIOBase):
    def __init__(self, source: io.RawIOBase) -> None:
        self._source = source
        self.digest = hashlib.sha256()

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: memoryview) -> int:  # type: ignore[override]
        count = self._source.readinto(buffer) or 0  # type: ignore[attr-defined]
        self.digest.update(buffer[:count])
        return count


def read_lines(path: Path, encoding: str, expected_sha256: str) -> Iterator[tuple[int, str | None]]:
    """Yield (line number, text); the text is None for a line that is too long.

    Raises EVIDENCE_CHANGED after the last line if the bytes were not the expected
    ones, so the caller must not keep anything before the iterator has ended.
    """
    with path.open("rb", buffering=0) as raw:
        hashing = _HashingReader(raw)
        text = io.TextIOWrapper(io.BufferedReader(hashing, _CHUNK), encoding=encoding)
        number = 0
        try:
            while line := text.readline(MAX_LINE_CHARACTERS):
                number += 1
                too_long = False
                while not line.endswith("\n") and (rest := text.readline(MAX_LINE_CHARACTERS)):
                    too_long, line = True, rest  # drop it piece by piece, in constant memory
                yield number, None if too_long else line.rstrip("\n")
        except UnicodeError:
            raise ImportFileError("ENCODING_NOT_SUPPORTED") from None
        if hashing.digest.hexdigest() != expected_sha256:
            raise ImportFileError("EVIDENCE_CHANGED")
