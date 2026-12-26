"""Turns recognised texts with positions into the lines that every parser reads."""

from __future__ import annotations

import math
import re
import statistics
from collections.abc import Iterable, Iterator, Sequence
from typing import Any, NamedTuple

from pydantic import Field

from app.investigation.query_models import _Model
from app.parsers.source_file import MAX_LINE_CHARACTERS
from app.parsers.table_source import SourceLine

ENGINE = "RAPIDOCR_1_4_4_PPOCR_V4"
PAGE_WIDTH = 595.0  # points, as on A4: the parsers expect the measures of a PDF page


class Found(NamedTuple):
    """One text as the engine reports it: four corners in pixels, text, confidence 0 to 1."""

    corners: Sequence[Sequence[float]]
    text: str
    confidence: float


class Piece(_Model):
    line: int = Field(ge=1)
    left: float
    right: float
    text: str
    confidence: float = Field(ge=0, le=100)
    corrected: bool = False
    read_as: str | None = None  # what the machine read, if an officer corrected it


class _Placed(NamedTuple):
    left: float
    right: float
    middle: float
    height: float
    text: str
    confidence: float


def arrange(found: Iterable[Found], page_width: float) -> list[Piece]:
    """Put texts into lines from top to bottom. A page that lies askew is straightened.

    A place with text that could not be read stays, empty: the officer has to see it.
    """
    found = list(found)
    if not found:
        return []
    turn = -statistics.median(
        math.atan2(c[1][1] - c[0][1], c[1][0] - c[0][0]) for c, _, _ in found)
    scale = PAGE_WIDTH / page_width
    placed = sorted((_place(one, turn, scale) for one in found), key=lambda one: one.middle)
    lines: list[list[_Placed]] = []
    for one in placed:
        if lines and abs(one.middle - statistics.mean(p.middle for p in lines[-1])) < (
                0.5 * min(one.height, lines[-1][0].height)):
            lines[-1].append(one)
        else:
            lines.append([one])
    pieces, number, before = [], 0, None
    for line in lines:
        # Empty space is counted as lines, as in a PDF: a gap separates two rows.
        gap = (line[0].middle - before.middle) / (line[0].height or 1) if before else 1
        number += min(max(round(gap / 1.5), 1), 10)
        before = line[0]
        pieces += [
            Piece(line=number, left=round(p.left, 1), right=round(p.right, 1),
                  text=_tidy(p.text),
                  confidence=p.confidence) for p in _joined(line)]
    return pieces


def _place(one: Found, turn: float, scale: float) -> _Placed:
    cos, sin = math.cos(turn), math.sin(turn)
    x = [px * cos - py * sin for px, py in one.corners]
    y = [px * sin + py * cos for px, py in one.corners]
    # Rounded down, so a doubtful text never looks as if it were above the limit.
    percent = math.floor(max(0.0, min(1.0, one.confidence)) * 1000) / 10
    return _Placed(min(x) * scale, max(x) * scale, (min(y) + max(y)) / 2 * scale,
                   (max(y) - min(y)) * scale, " ".join(one.text.split()), percent)


def _tidy(text: str) -> str:
    """\"12/03 /2026\" is one date: spaces beside a stroke between digits come from the engine."""
    return re.sub(r"(?<=\d) ?/ ?(?=\d)", "/", text)


def _joined(line: list[_Placed]) -> Iterator[_Placed]:
    """The engine may cut one text into words. Close neighbours belong together."""
    last: _Placed | None = None
    for one in sorted(line, key=lambda p: p.left):
        if last is not None and one.left - last.right < 0.5 * one.height:
            last = last._replace(right=max(last.right, one.right), text=f"{last.text} {one.text}".strip(),
                                 confidence=min(last.confidence, one.confidence))
            continue
        if last is not None:
            yield last
        last = one
    if last is not None:
        yield last


def page_confidence(pieces: Sequence[Piece]) -> float:
    """The mean over all characters, so that a long line counts more than a stray mark."""
    length = sum(max(len(p.text), 1) for p in pieces)
    return round(sum(p.confidence * max(len(p.text), 1) for p in pieces) / length, 1) if length else 0.0


def doubtful(piece: Piece, threshold: int) -> bool:
    return not piece.corrected and (piece.confidence < threshold or not piece.text)


def with_corrections(
    stored: list[dict[str, Any]], corrections: dict[str, str]
) -> list[dict[str, Any]]:
    """What the officer wrote takes the place of what was read, which stays in ``read_as``."""
    return [piece if (text := corrections.get(str(n))) is None
            else {**piece, "text": text, "corrected": True, "read_as": piece["text"]}
            for n, piece in enumerate(stored)]


def as_lines(pages: Iterable[tuple[int, list[dict[str, Any]]]]) -> Iterator[SourceLine]:
    """Line numbers run through the whole file, like those of a PDF with text."""
    start = 0
    for page, stored in pages:
        pieces = [Piece(**one) for one in stored]
        for number in sorted({p.line for p in pieces}):
            here = [p for p in pieces if p.line == number and p.text]
            if not here:
                continue
            text = "  ".join(p.text for p in here)
            fits = len(text) <= MAX_LINE_CHARACTERS
            yield SourceLine(start + number, f"p. {page}", None, text if fits else None, (),
                             tuple((p.left, p.right) for p in here))
        start += max((p.line for p in pieces), default=0) + 1
