"""File identification with synthetic files of every kind, including misnamed ones."""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path

from app.db.commands import TIMED_OUT, CommandResult
from app.investigation.evidence_files import list_files
from app.investigation.file_types import classify, detect

CDR = ("Operator: SYNTHETIC\nSubject: x\n\nCallingNumber;CalledNumber;Duration (Sec);Call Type;IMEI\n"
       "9000000001;9000000002;10;OUT;1\n9000000001;9000000003;20;OUT;1\n9000000001;9000000004;5;IN;1\n")
IPDR = "Private IP,Public IP,Source Port,Destination IP,Destination Port,Start Time\n" + "10.0.0.1,1.1.1.1,1,2.2.2.2,2,x\n" * 3
BANK = "Txn Date,Narration,Chq No,Debit,Credit,Balance\n" + "01-01-2026,SYNTHETIC,1,10,0,90\n" * 3
CAF = "Customer Application Form\nSubscriber Name: Synthetic Person\nFather Name: X\nDate of Birth: X\nAddress: X\n"


def text_pdf(text: str) -> bytes:
    """A minimal one-page PDF whose text can be extracted."""
    lines = "".join(f"({line}) Tj T* " for line in text.splitlines())
    stream = f"BT /F1 12 Tf 14 TL 50 700 Td {lines}ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    start = len(out)
    out += b"xref\n0 5\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return bytes(out + b"trailer << /Size 5 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % start)


def scanned_pdf(password: str | None = None, algorithm: str = "AES-256") -> bytes:
    from pypdf import PdfWriter

    writer, out = PdfWriter(), io.BytesIO()
    writer.add_blank_page(612, 792)
    if password is not None:
        writer.encrypt(password, "owner", algorithm=algorithm)
    writer.write(out)
    return out.getvalue()


def workbook(text: str) -> bytes:
    from openpyxl import Workbook

    book, out = Workbook(), io.BytesIO()
    for line in text.splitlines():
        book.active.append(line.split(","))
    book.save(out)
    return out.getvalue()


OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600
# name -> (content, file type, status, record type, reason)
SAMPLES: dict[str, tuple[bytes, str, str, str | None, str | None]] = {
    "cdr.csv": (CDR.encode(), "CSV", "REGISTERED", "CDR", None),
    "cdr named as text.txt": (CDR.encode(), "CSV", "REGISTERED", "CDR", None),
    "utf16.csv": (IPDR.encode("utf-16"), "CSV", "REGISTERED", "IPDR", None),
    "bank.xlsx": (workbook(BANK), "EXCEL", "REGISTERED", "BANK_STATEMENT", None),
    "excel named as csv.csv": (workbook(IPDR), "EXCEL", "REGISTERED", "IPDR", None),
    "caf.pdf": (text_pdf(CAF), "PDF_TEXT", "REGISTERED", "CAF", None),
    "scan.pdf": (scanned_pdf(), "PDF_SCANNED", "NEEDS_OCR", None, "NO_TEXT_LAYER"),
    "opens without password.pdf": (scanned_pdf(""), "PDF_SCANNED", "NEEDS_OCR", None, "NO_TEXT_LAYER"),
    "locked aes.pdf": (scanned_pdf("x"), "UNSUPPORTED", "UNSUPPORTED", None, "PASSWORD_PROTECTED"),
    "locked rc4.pdf": (scanned_pdf("x", "RC4-128"), "UNSUPPORTED", "UNSUPPORTED", None, "PASSWORD_PROTECTED"),
    "broken.pdf": (b"%PDF-1.7\ngarbage", "UNSUPPORTED", "UNSUPPORTED", None, "DAMAGED"),
    "broken.xlsx": (workbook(BANK)[:900], "UNSUPPORTED", "UNSUPPORTED", None, "DAMAGED"),
    "old.xls": (OLE + "Workbook".encode("utf-16-le"), "EXCEL", "REGISTERED", "OTHER", None),
    "locked.xlsx": (OLE + "EncryptedPackage".encode("utf-16-le"), "UNSUPPORTED", "UNSUPPORTED", None, "PASSWORD_PROTECTED"),
    "photo.png": (b"\x89PNG\r\n\x1a\n" + b"\0" * 20, "IMAGE", "NEEDS_OCR", None, "NO_TEXT_LAYER"),
    "photo named as csv.csv": (b"\xff\xd8\xff\xe0" + b"\0" * 20, "IMAGE", "NEEDS_OCR", None, "NO_TEXT_LAYER"),
    "note.txt": ("குறிப்பு, a short note.\nNothing else.\n".encode(), "TEXT", "REGISTERED", "OTHER", None),
    "empty.csv": (b"", "UNSUPPORTED", "UNSUPPORTED", None, "EMPTY"),
    "program.bin": (bytes(range(256)) * 4, "UNSUPPORTED", "UNSUPPORTED", None, "UNKNOWN_FORMAT"),
}


class FileTypeTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def test_every_sample_is_identified_by_its_content(self) -> None:
        for name, (content, *expected) in SAMPLES.items():
            path = self.folder / name
            path.write_bytes(content)
            before = path.stat().st_mtime_ns
            with self.subTest(name):
                found = detect(path)
                self.assertEqual([found.file_type, found.status, found.category, found.reason], expected)
                self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), (content, before))

    def test_a_file_that_takes_too_long_is_given_up(self) -> None:
        class Slow:
            def run(self, args: object, timeout: float) -> CommandResult:
                return CommandResult(TIMED_OUT)

        path = self.folder / "slow.pdf"
        path.write_bytes(b"%PDF-1.7")
        self.assertEqual(detect(path, Slow()).reason, "TOO_SLOW")

    def test_record_type_needs_several_matching_columns(self) -> None:
        self.assertEqual(classify("Balance sheet, address, duration"), "OTHER")
        self.assertEqual(classify("a_party_number,b_party_number,call_type"), "CDR")

    def test_record_type_is_known_from_every_column_name_that_the_parsers_accept(self) -> None:
        from app.investigation.models import EvidenceCategory
        from app.parsers.registry import PARSERS

        usual = {
            EvidenceCategory.CDR: ["called_number", "call_datetime", "duration_seconds", "calling_number", "call_type"],
            EvidenceCategory.IPDR: ["private_ip", "destination_ip", "started_at", "public_ip", "destination_port"],
            EvidenceCategory.CAF: ["subscriber_name", "phone", "address", "id_type", "father_or_spouse_name"],
            EvidenceCategory.BANK_STATEMENT: ["transaction_at", "debit_paise", "credit_paise", "description", "balance_paise"]}
        for category, fields in usual.items():
            aliases = PARSERS[category].aliases
            for field in fields:
                others = [aliases[other][0] for other in fields if other != field]
                for name in aliases[field]:
                    with self.subTest(category=category, name=name):
                        self.assertEqual(classify(f"x\n{','.join([name, *others])}\n1,2,3"), category)

    def test_words_in_a_sentence_are_not_columns(self) -> None:
        for text in ("Name, address and mobile were noted.\nDate, time, amount: see page 2.", "Name: X\nDate: Y\nTime: Z"):
            self.assertEqual(classify(text), "OTHER")

    def test_old_excel_files_are_classified_by_their_content(self) -> None:
        from tests.test_table_source_parser import xls

        for text, category in ((BANK, "BANK_STATEMENT"), (IPDR, "IPDR"), (CDR.replace(";", ","), "CDR"), ("a,b\nc,d", "OTHER")):
            path = self.folder / "old.xls"
            path.write_bytes(xls([line.split(",") for line in text.splitlines()]))
            found = detect(path)
            self.assertEqual((found.file_type, found.status, found.category), ("EXCEL", "REGISTERED", category))

    def test_an_excel_table_below_a_wrong_sheet_size_or_on_a_later_sheet(self) -> None:
        from tests.test_table_source_parser import xlsx

        path = self.folder / "later.xlsx"
        path.write_bytes(xlsx({"Cover": [["SYNTHETIC"]], "Data": [line.split(",") for line in BANK.splitlines()]}))
        self.assertEqual(detect(path).category, "BANK_STATEMENT")

    def test_probe_prints_codes_and_never_content(self) -> None:
        from app.db.commands import SubprocessRunner

        outputs: list[str] = []

        class Recording(SubprocessRunner):
            def run(self, args: object, timeout: float) -> CommandResult:
                result = super().run(args, timeout)  # type: ignore[arg-type]
                outputs.append(result.stdout + result.stderr)
                return result

        for name, content in (("a.pdf", text_pdf(CAF)), ("b.xlsx", workbook(BANK)), ("c.pdf", b"%PDF-SECRET")):
            (self.folder / name).write_bytes(content)
            detect(self.folder / name, Recording())
        self.assertEqual(len(outputs), 3)
        for secret in ("Synthetic", "SYNTHETIC", "SECRET"):
            self.assertNotIn(secret, "".join(outputs))

    def test_listing_skips_links_and_system_files(self) -> None:
        import _winapi

        outside = self.folder / "outside"
        case = self.folder / "case"
        (case / "sub").mkdir(parents=True)
        outside.mkdir()
        (outside / "other case.csv").write_text("x")
        for name in ("a.csv", "sub/b.csv", "Thumbs.db", "~$open.xlsx"):
            (case / name).write_text("x")
        _winapi.CreateJunction(str(outside), str(case / "link"))
        _winapi.CreateJunction(str(case), str(case / "circle"))
        self.assertEqual(list_files(case), ["a.csv", "sub/b.csv"])


if __name__ == "__main__":
    unittest.main()
