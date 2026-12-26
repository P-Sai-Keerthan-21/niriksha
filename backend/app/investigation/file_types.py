"""Works out what an evidence file is from its content (FR-3.1, FR-3.4, FR-3.5).

The extension is only a hint. Simple formats are recognised here from their first
bytes. PDF and Office files need a real parser, and evidence is untrusted, so
those are opened by ``file_probe`` in a separate process with a time limit.
"""

from __future__ import annotations

import codecs
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from app.child_process import child_command
from app.db.commands import TIMED_OUT, CommandRunner, SubprocessRunner
from app.investigation.models import EvidenceCategory, FileType, ProcessingStatus
from app.parsers.registry import PARSERS
from app.parsers.table_file import readings, simplify
from app.parsers.table_source import SourceLine

HEAD_BYTES = 64 * 1024
PROBE_SECONDS = 30.0

_IMAGES = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"II*\x00", b"MM\x00*", b"GIF87a", b"GIF89a", b"BM")
_ZIP, _OLE = b"PK\x03\x04", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

# For text without a table that a parser would accept, such as a form.
# Each line is one column in its usual spellings. Several must be present before
# a record type is claimed; the investigator can correct the result.
_COLUMNS: dict[EvidenceCategory, tuple[str, ...]] = {
    EvidenceCategory.CDR: (
        r"calling|caller|a party|a number", r"called|b party|b number", r"duration|dur s",
        r"call type|service type|call direction", r"cell id|first cgi|cgi|tower", r"imei", r"imsi",
    ),
    EvidenceCategory.IPDR: (
        r"source ip|src ip|private ip|user ip", r"destination ip|dest ip|dst ip",
        r"source port|src port", r"destination port|dest port|dst port",
        r"public ip|translated ip|nat", r"session start|start time", r"bytes|volume|uplink|downlink",
    ),
    EvidenceCategory.CAF: (
        r"customer application|caf", r"subscriber name|customer name|name of subscriber|applicant name", r"father|spouse|husband",
        r"date of birth|dob", r"activation date|date of activation", r"id proof|poi|id type|identity",
        r"address", r"iccid|sim no|sim number", r"mobile number|mobile no|msisdn|phone number|phone no",
    ),
    EvidenceCategory.BANK_STATEMENT: (
        r"narration|particulars|transaction remarks|description", r"debit|withdrawal",
        r"credit|deposit", r"balance", r"ifsc|branch", r"account no|account number|statement of account",
        r"value date|txn date|transaction date", r"cheque|chq|utr|upi",
    ),
}
_MIN_COLUMNS = 3
_HEADER_LINES = 300


@dataclass(frozen=True)
class FileTypeResult:
    file_type: FileType
    status: ProcessingStatus
    category: EvidenceCategory | None = None
    reason: str | None = None


def unsupported(reason: str) -> FileTypeResult:
    return FileTypeResult(FileType.UNSUPPORTED, ProcessingStatus.UNSUPPORTED, reason=reason)


def needs_ocr(file_type: FileType) -> FileTypeResult:
    return FileTypeResult(file_type, ProcessingStatus.NEEDS_OCR, reason="NO_TEXT_LAYER")


def ready(file_type: FileType, text: str) -> FileTypeResult:
    return FileTypeResult(file_type, ProcessingStatus.REGISTERED, classify(text))


def classify(text: str) -> EvidenceCategory:
    """The record type whose column names are found; OTHER unless one clearly leads."""
    lines = text.splitlines()[:_HEADER_LINES]
    return max((_header_of(line) for line in lines), default=(0, None),
               key=lambda found: found[0])[1] or _classify_words(text)


def _header_of(line: str) -> tuple[int, EvidenceCategory | None]:
    """How many fields a line names if it is the header of a table, and of which type."""
    best: tuple[int, EvidenceCategory | None] = (0, None)
    for _, cells in readings(SourceLine(0, None, None, line)):
        names = {simplify(cell) for cell in cells}
        scores = Counter({
            category: len({parser.field_of[name] for name in names & parser.field_of.keys()})
            for category, parser in PARSERS.items()
        })
        (category, score), (_, second) = scores.most_common(2)
        if score >= _MIN_COLUMNS and score > second and score > best[0]:
            best = (score, category)
    return best


def _classify_words(text: str) -> EvidenceCategory:
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)  # CallingNumber -> Calling Number
    words = " " + " ".join(re.findall(r"[a-z0-9]+", text.lower())) + " "
    scores = {
        category: sum(re.search(rf" (?:{names}) ", words) is not None for names in columns)
        for category, columns in _COLUMNS.items()
    }
    (best, score), (_, second) = Counter(scores).most_common(2)
    return best if score >= _MIN_COLUMNS and score > second else EvidenceCategory.OTHER


def detect(path: Path, runner: CommandRunner | None = None) -> FileTypeResult:
    with path.open("rb") as handle:
        head = handle.read(HEAD_BYTES)
    if not head:
        return unsupported("EMPTY")
    if b"%PDF-" in head[:1024] or head.startswith((_ZIP, _OLE)):
        return _probe(path, runner or SubprocessRunner())
    if head.startswith(_IMAGES) or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"):
        return needs_ocr(FileType.IMAGE)
    text = _decode(head)
    if text is None:
        return unsupported("UNKNOWN_FORMAT")
    is_table = _looks_like_table(text, path.suffix.lower() in (".csv", ".tsv"))
    return ready(FileType.CSV if is_table else FileType.TEXT, text)


def _decode(head: bytes) -> str | None:
    if head.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encodings = ["utf-16"]
    else:
        encodings = ["utf-8-sig", "cp1252"]
    for encoding in encodings:
        try:
            # Not final: the 64 KiB cut may fall inside a character.
            text = codecs.getincrementaldecoder(encoding)().decode(head)
        except UnicodeDecodeError:
            continue
        if not re.search(r"[\x00-\x08\x0e-\x1f]", text):
            return text
    return None


def _looks_like_table(text: str, named_csv: bool) -> bool:
    lines = [line for line in text.splitlines() if line.strip()][:200]
    for delimiter in ",;\t|":
        counts = Counter(line.count(delimiter) for line in lines)
        counts.pop(0, None)
        if not counts:
            continue
        columns, frequency = counts.most_common(1)[0]
        if named_csv or (columns >= 2 and frequency >= 2 and frequency * 2 >= len(lines)):
            return True
    return False


def _probe(path: Path, runner: CommandRunner) -> FileTypeResult:
    command = [*child_command("app.investigation.file_probe"), str(path.resolve())]
    result = runner.run(command, PROBE_SECONDS)
    if result.returncode == TIMED_OUT:
        return unsupported("TOO_SLOW")
    try:
        answer = json.loads(result.stdout)
        category = answer["category"]
        return FileTypeResult(
            FileType(answer["file_type"]), ProcessingStatus(answer["status"]),
            EvidenceCategory(category) if category else None, answer["reason"],
        )
    except (ValueError, KeyError, TypeError):  # it crashed or was cut off
        return unsupported("DAMAGED")
