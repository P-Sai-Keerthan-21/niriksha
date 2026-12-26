"""Excel and PDF files, built here, read by the child process and by the parsers."""

from __future__ import annotations

import hashlib
import io
import struct
import subprocess
import sys
import tempfile
import unittest
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from unittest import mock

from app.child_process import child_command
from app.investigation.models import EvidenceCategory, FileType
from app.parsers import bank, caf, cdr, ipdr, table_source
from app.parsers.registry import parser_for
from app.parsers.source_file import ImportFileError
from app.parsers.table_source import SourceLine, TableLines, open_table

BACKEND = Path(__file__).resolve().parents[1]
CDR_HEADER = ["Calling Number", "Called Number", "Call Date", "Call Time", "Duration (Sec)", "Call Type", "IMEI"]


def xlsx(sheets: dict[str, list[list[object]]], formats: dict[str, str] | None = None) -> bytes:
    from openpyxl import Workbook

    book, out = Workbook(), io.BytesIO()
    book.remove(book.active)
    for name, rows in sheets.items():
        sheet = book.create_sheet(name)
        for row in rows:
            sheet.append(row)
        for cell, number_format in (formats or {}).items():
            sheet[cell].number_format = number_format
    book.save(out)
    return out.getvalue()


def xls(rows: list[list[object]], name: str = "Old") -> bytes:
    """A small .xls (BIFF8 in an OLE file). A date is given as (number, number format)."""
    def record(kind: int, data: bytes) -> bytes:
        return struct.pack("<HH", kind, len(data)) + data

    def text(value: str, size: str) -> bytes:
        return struct.pack(size, len(value)) + b"\x01" + value.encode("utf-16-le")

    formats = sorted({cell[1] for row in rows for cell in row if isinstance(cell, tuple)})
    font = record(0x31, struct.pack("<HHHHHBBBB", 200, 0, 0x7FFF, 400, 0, 0, 0, 0, 0) + text("Arial", "<B"))
    xf = lambda key: record(0xE0, struct.pack("<HHHBBBBIIH", 0, key, 0, 0x20, 0, 0, 0, 0, 0, 0))  # noqa: E731
    head = record(0x809, struct.pack("<HHHHII", 0x600, 5, 0, 1997, 0, 6)) + record(0x42, struct.pack("<H", 1200)) + font
    head += b"".join(record(0x41E, struct.pack("<H", 164 + n) + text(f, "<H")) for n, f in enumerate(formats))
    head += xf(0) + b"".join(xf(164 + n) for n in range(len(formats)))
    end = record(0x0A, b"")
    size = len(head) + len(record(0x85, b"\0" * 6 + text(name, "<B"))) + len(end)
    body = record(0x809, struct.pack("<HHHHII", 0x600, 0x10, 0, 1997, 0, 6))
    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            if isinstance(cell, str):
                body += record(0x204, struct.pack("<HHH", r, c, 0) + text(cell, "<H"))
            elif cell is not None:
                number, key = cell if isinstance(cell, tuple) else (cell, None)
                style = 0 if key is None else 1 + formats.index(key)  # type: ignore[arg-type]
                body += record(0x203, struct.pack("<HHHd", r, c, style, number))
    stream = head + record(0x85, struct.pack("<IH", size, 0) + text(name, "<B")) + end + body + end
    stream += b"\0" * (max(4096, -(-len(stream) // 512) * 512) - len(stream))

    sectors = len(stream) // 512  # sector 0: allocation table, 1: directory, then the stream
    table = [0xFFFFFFFD, 0xFFFFFFFE, *range(3, sectors + 2), 0xFFFFFFFE]
    assert len(table) <= 128
    fat = struct.pack("<128I", *table, *[0xFFFFFFFF] * (128 - len(table)))

    def entry(label: str, kind: int, child: int, start: int, length: int) -> bytes:
        raw = (label + "\0").encode("utf-16-le") if label else b""
        return (raw.ljust(64, b"\0") + struct.pack("<HBBIII", len(raw), kind, 1, 0xFFFFFFFF, 0xFFFFFFFF, child)
                + b"\0" * 36 + struct.pack("<IQ", start, length))
    folder = (entry("Root Entry", 5, 1, 0xFFFFFFFE, 0) + entry("Workbook", 2, 0xFFFFFFFF, 2, len(stream))
              + entry("", 0, 0xFFFFFFFF, 0, 0) * 2)
    start = (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 16 + struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6) + b"\0" * 6
             + struct.pack("<IIIIIIIII", 0, 1, 1, 0, 4096, 0xFFFFFFFE, 0, 0xFFFFFFFE, 0) + struct.pack("<109I", 0, *[0xFFFFFFFF] * 108))
    return start + fat + folder + stream


def pdf(pages: list[list[tuple[float, float, str]]], word_by_word: bool = False) -> bytes:
    """Text at (x, y) in 9 points. Any language: each character gets a code and its Unicode value."""
    characters = sorted({character for page in pages for *_, text in page for character in text} | {" "})
    code = {character: number for number, character in enumerate(characters, 1)}
    unicode_map = ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapType 2 def\n"
                   "1 begincodespacerange <0000> <FFFF> endcodespacerange\n" + "".join(
                       f"1 beginbfchar <{number:04X}> <{character.encode('utf-16-be').hex()}> endbfchar\n"
                       for character, number in code.items()) + "endcmap end end").encode()

    def show(x: float, y: float, text: str) -> str:
        return f"BT /F1 9 Tf {x} {y} Td <{''.join(f'{code[c]:04X}' for c in text)}> Tj ET\n"

    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(b"%d 0 R" % (6 + 2 * n) for n in range(len(pages))), len(pages)),
               b"<< /Type /Font /Subtype /Type0 /BaseFont /Syn /Encoding /Identity-H /DescendantFonts [4 0 R] /ToUnicode 5 0 R >>",
               b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /Syn /DW 500 /CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> >>",
               b"<< /Length %d >>\nstream\n%s\nendstream" % (len(unicode_map), unicode_map)]
    for number, page in enumerate(pages):
        drawn = ""
        for x, y, text in page:
            if word_by_word:
                for word in text.split(" "):
                    drawn += show(x, y, word)
                    x += (len(word) + 1) * 4.5
            else:
                drawn += show(x, y, text)
        objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents %d 0 R /Resources << /Font << /F1 3 0 R >> >> >>" % (7 + 2 * number))
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(drawn), drawn.encode()))
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    begin = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return bytes(out + b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, begin))


class SourceTestCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "SYN evidence.bin"

    def open(self, content: bytes, file_type: FileType = FileType.EXCEL) -> TableLines:
        self.path.write_bytes(content)
        lines = open_table(self.path, file_type, "utf-8-sig", hashlib.sha256(content).hexdigest())
        self.addCleanup(lines.close)
        return lines

    def fails(self, code: str, content: bytes, file_type: FileType = FileType.EXCEL) -> None:
        with self.assertRaises(ImportFileError) as caught:
            list(self.open(content, file_type))
        self.assertEqual(caught.exception.code, code)


class ChildTests(SourceTestCase):
    def test_a_sheet_name_always_fits_the_database(self) -> None:
        for name, kept in (("n" * 150, "n" * 100), ("a\0b", "a\ufffdb"), ("", "-")):
            with self.subTest(name[:5]):
                self.assertEqual({line.place for line in self.open(xls([["a", "b"]], name))}, {kept})

    def test_how_a_child_is_started(self) -> None:
        self.assertEqual(child_command("app.x"), [sys.executable, "-m", "app.x"])
        with mock.patch.object(sys, "frozen", True, create=True):
            self.assertEqual(child_command("app.x"), [sys.executable, "--child", "app.x"])

    def limited(self, code: str) -> subprocess.CompletedProcess[str]:
        before = "from app.child_process import limit_this_process as limit\n"
        return subprocess.run([sys.executable, "-c", before + code], cwd=BACKEND, capture_output=True, text=True, timeout=60)

    def test_limits_are_enforced_by_windows(self) -> None:
        memory = self.limited("limit(200 * 2**20, 60)\ntry:\n    b'x' * 300 * 2**20\nexcept MemoryError:\n    print('refused')")
        self.assertEqual(memory.stdout.strip(), "refused")
        self.assertNotEqual(self.limited("limit(2**30, 1)\nwhile True: pass").returncode, 0)
        other = self.limited("limit(2**30, 60)\nimport subprocess, sys\ntry:\n    subprocess.run([sys.executable, '-c', ''])\n"
                             "    print('started')\nexcept OSError:\n    print('refused')")
        self.assertEqual(other.stdout.strip(), "refused")

    def test_a_silent_child_is_ended(self) -> None:
        with (mock.patch.object(table_source, "SILENT_SECONDS", 0.5),
              mock.patch.object(table_source, "child_command", return_value=[sys.executable, "-c", "import time; time.sleep(60)"])):
            self.fails("TOO_SLOW", b"x")

    def test_a_child_that_dies_is_not_the_end_of_the_file(self) -> None:
        for code in ("", "print('[1, [\"a\"], []]')", "print('{\"sha256\"')"):
            with mock.patch.object(table_source, "child_command", return_value=[sys.executable, "-c", code]):
                with self.assertRaises(ImportFileError):
                    list(self.open(b"x"))

    def test_other_bytes_than_the_registered_ones_are_refused(self) -> None:
        self.path.write_bytes(xlsx({"A": [["a"]]}))
        with self.assertRaisesRegex(ImportFileError, "EVIDENCE_CHANGED"):
            next(open_table(self.path, FileType.EXCEL, "", "0" * 64))

    def test_damaged_and_unsupported_files(self) -> None:
        self.fails("FILE_DAMAGED", xlsx({"A": [["a"]]})[:900])
        self.fails("FILE_DAMAGED", xls([["a"]])[:2000])
        self.fails("FILE_DAMAGED", b"%PDF-1.7\ngarbage", FileType.PDF_TEXT)
        self.fails("TOO_MANY_SHEETS", xlsx({f"S{n}": [["a"]] for n in range(51)}))
        self.path.write_bytes(b"x")
        with self.assertRaisesRegex(ImportFileError, "FILE_TYPE_NOT_SUPPORTED"):
            open_table(self.path, FileType.IMAGE, "", "")


class ExcelTests(SourceTestCase):
    def test_values_become_text(self) -> None:
        moment = datetime(2026, 3, 2, 9, 10, 5)
        rows = [["text", 919000000001, 919000000001.0, 12.5, 0.1 + 0.2, True, None, "  "],
                [],
                [moment, date(2026, 3, 2), time(9, 10, 5), timedelta(hours=30, minutes=1), datetime(2026, 3, 2), "=1+1", "x"],
                [1234567890123456, 123456789012345, 1.5e17]]
        lines = list(self.open(xlsx({"S": rows}, {"E3": "yyyy-mm-dd hh:mm:ss"})))
        self.assertEqual(lines, [
            SourceLine(1, "S", ["text", "919000000001", "919000000001", "12.5", "0.3", "TRUE", "", "  "], None),
            SourceLine(3, "S", ["2026-03-02 09:10:05", "2026-03-02", "09:10:05", "30:01:00", "2026-03-02 00:00:00", "", "x"], None),
            SourceLine(4, "S", ["1234567890123456", "123456789012345", "1.5e+17"], None, (0, 2))])

    def test_the_size_that_a_sheet_claims_is_not_believed(self) -> None:
        import re
        import zipfile

        original, changed = io.BytesIO(xlsx({"S": [["a", "b"], ["c", "d"]]})), io.BytesIO()
        with zipfile.ZipFile(original) as old, zipfile.ZipFile(changed, "w") as new:
            for name in old.namelist():
                data = old.read(name)
                if name.endswith("sheet1.xml"):
                    data, count = re.subn(rb'<dimension ref="[^"]+"', b'<dimension ref="A1"', data)
                    self.assertEqual(count, 1)
                new.writestr(name, data)
        self.assertEqual([line.cells for line in self.open(changed.getvalue())], [["a", "b"], ["c", "d"]])

    def test_cdr_in_xlsx_and_xls_equals_the_same_calls_in_text(self) -> None:
        text = ",".join(CDR_HEADER) + "\n9000000001,9000000002,2026-03-02,09:10:05,75,Voice-OUT,350000000000001"
        expected = next(cdr.CdrFile(enumerate(text.split("\n"), 3)).rows())
        day, clock = 46083, (9 * 3600 + 10 * 60 + 5) / 86400
        new = xlsx({"Cover": [["SYNTHETIC"]], "Calls": [["Period IST"], [], CDR_HEADER, [
            9000000001, 9000000002.0, date(2026, 3, 2), time(9, 10, 5), 75, "Voice-OUT", 350000000000001]], "Notes": [["x"]]})
        old = xls([["Period IST"], [], CDR_HEADER, [
            9000000001, 9000000002, (day, "dd/mm/yyyy"), (clock, "hh:mm:ss"), 75, "Voice-OUT", 350000000000001]], "Calls")
        for content, others in ((new, 2), (old, 0)):
            source = cdr.CdrFile(self.open(content))
            rows = list(source.rows())
            self.assertEqual([(row[:10], row.warnings, row.source_place) for row in rows], [(expected[:10], (), "Calls")])  # type: ignore[union-attr]
            self.assertEqual((source.header_row, source.file_warnings["OTHER_SHEET_NOT_READ"]), (3, others))

    def test_xls_dates_keep_their_time_and_midnight(self) -> None:
        lines = list(self.open(xls([[(46083.5, "dd/mm/yyyy hh:mm"), (46083, "dd/mm/yyyy hh:mm"), (46083, "dd-mmm-yy"), 1.5e17]])))
        self.assertEqual(lines, [SourceLine(1, "Old", ["2026-03-02 12:00:00", "2026-03-02 00:00:00", "2026-03-02", "1.5e+17"], None, (3,))])

    def test_numbers_that_excel_cut_are_not_used(self) -> None:
        header = ["Txn Date", "Narration", "Debit", "Credit", "Balance", "Account No", "Beneficiary Account"]
        row = [date(2026, 3, 2), "x", 5, None, 95.5, 90000000000000012, 900000000012]
        got = next(bank.BankFile(self.open(xlsx({"S": [header, row]}))).rows())
        self.assertEqual((got.account_number, got.counterparty_account, got.warnings), (None, "900000000012", ("NUMBER_DIGITS_LOST",)))  # type: ignore[union-attr]
        got = next(caf.CafFile(self.open(xlsx({"S": [["Name", "Mobile No", "Email"], ["A B", 9000000001000000, ""]]}))).rows())
        self.assertEqual(got[1:3], ("NUMBER_DIGITS_LOST", "phone"))


class PdfTests(SourceTestCase):
    HEADER = [(40, "Date"), (110, "Narration"), (300, "Chq No"), (375, "Debit"), (445, "Credit"), (520, "Balance")]

    def statement(self, shift: float = 0) -> list[list[tuple[float, float, str]]]:
        def line(y: float, *items: tuple[float, str]) -> list[tuple[float, float, str]]:
            return [(x + shift, y, text) for x, text in items]

        first = [*line(740, (40, "SYNTHETIC BANK")), *line(720, (40, "Account Number : 900000000012"), (300, "Account Holder : செயற்கை நபர்")),
                 *line(690, *self.HEADER), *line(670, (40, "02/03/2026"), (110, "UPI/606112345678/SYNTHETIC"), (430, "1,00,000.00"), (505, "1,00,000.00")),
                 *line(659, (110, "OTHER PERSON")), *line(635, (40, "25/03/2026"), (110, "ATM CASH"), (355, "40,000.00"), (510, "60,000.00"))]
        # The next page has no header, and only short lines: its texts must keep their columns.
        second = [*line(740, (40, "26/03/2026"), (110, "X"), (365, "10,000.00"), (510, "50,000.00")), *line(40, (250, "Page 2"))]
        return [first, second]

    def test_a_bank_statement(self) -> None:
        for word_by_word in (False, True):
            with self.subTest(word_by_word):
                source = bank.BankFile(self.open(pdf(self.statement(), word_by_word), FileType.PDF_TEXT))
                rows = list(source.rows())
                good = [row for row in rows if isinstance(row, bank.BankRow)]
                self.assertEqual([(row.source_place, row.debit_paise, row.credit_paise, row.balance_paise, row.warnings) for row in good], [
                    ("p. 1", None, 10000000, 10000000, ("WRAPPED_TEXT_JOINED",)),
                    ("p. 1", 4000000, None, 6000000, ()), ("p. 2", 1000000, None, 5000000, ())])
                self.assertEqual((good[0].account_number, good[0].holder_name), ("900000000012", "செயற்கை நபர்"))
                self.assertEqual((good[0].description, good[0].reference), ("UPI/606112345678/SYNTHETIC OTHER PERSON", "606112345678"))
                self.assertEqual([row.reason for row in rows if row not in good], ["COLUMN_UNCLEAR"])  # type: ignore[union-attr]

    def test_a_form_with_tamil_text(self) -> None:
        page = [(40.0, 740.0, "CUSTOMER APPLICATION FORM"), (40, 700, "Name"), (150, 700, ": செயற்கை நபர்"), (320, 700, "Mobile No : 9000000001"),
                (40, 680, "Address"), (150, 680, ": 12, மாதிரி தெரு,"), (156, 669, "சென்னை 600001"), (40, 640, "Circle : Tamil Nadu")]
        rows = list(caf.CafFile(self.open(pdf([page]), FileType.PDF_TEXT)).rows())
        self.assertEqual([(row[1:3], row.address, row.circle, row.source_place) for row in rows], [  # type: ignore[union-attr]
            (("+919000000001", "செயற்கை நபர்"), "12, மாதிரி தெரு, சென்னை 600001", "Tamil Nadu", "p. 1")])

    def test_a_page_that_cannot_be_read_is_reported(self) -> None:
        source = bank.BankFile(self.open(pdf([*self.statement(), []]), FileType.PDF_TEXT))
        list(source.rows())
        self.assertEqual(source.file_warnings["PAGE_WITHOUT_TEXT"], 1)

    def test_a_locked_file(self) -> None:
        from tests.test_file_types import scanned_pdf

        self.fails("PASSWORD_PROTECTED", scanned_pdf("x"), FileType.PDF_TEXT)


class RegistryTests(unittest.TestCase):
    def test_every_record_type_has_a_parser(self) -> None:
        for category, module, name in ((EvidenceCategory.CDR, cdr, "CdrFile"), (EvidenceCategory.IPDR, ipdr, "IpdrFile"),
                                       (EvidenceCategory.CAF, caf, "CafFile"), (EvidenceCategory.BANK_STATEMENT, bank, "BankFile")):
            parser = parser_for(category)
            self.assertIs(parser, getattr(module, name))
            self.assertEqual(parser.parser_version, module.PARSER_VERSION)
        with self.assertRaisesRegex(ImportFileError, "RECORD_TYPE_NOT_SUPPORTED"):
            parser_for(EvidenceCategory.OTHER)

    def test_every_row_ends_with_the_same_three_fields(self) -> None:
        for row in (cdr.CdrRow, ipdr.IpdrRow, caf.CafRow, bank.BankRow):
            self.assertEqual((row._fields[0], row._fields[-3:]), ("source_row", ("warnings", "source_values", "source_place")))
        self.assertEqual(cdr.RejectedRow._fields[-2:], ("source_values", "source_place"))

    def test_a_column_name_belongs_to_one_field(self) -> None:
        for category in (EvidenceCategory.CDR, EvidenceCategory.IPDR, EvidenceCategory.CAF, EvidenceCategory.BANK_STATEMENT):
            names = [name for names in parser_for(category).aliases.values() for name in names]
            self.assertEqual(len(names), len(set(names)), category)


if __name__ == "__main__":
    unittest.main()
