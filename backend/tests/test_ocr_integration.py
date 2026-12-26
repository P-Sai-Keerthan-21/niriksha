"""Text recognition of scans, with the real engine, over HTTP (FR-6.1 to 6.5). Invented data."""

from __future__ import annotations

import base64
import hashlib
import io
import unittest
from collections.abc import Iterator
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw, ImageFont

from app.db.errors import ProvisioningError
from app.ocr import reader, service
from app.ocr.pages import Found, Piece, arrange, as_lines, doubtful, page_confidence
from app.ocr.reader import ReadPage, read_pages
from app.parsers.source_file import ImportFileError
from tests import test_auth_integration as base
from tests.test_cdr_import_integration import ImportTests

setUpModule = base.setUpModule

ROWS = (("Date", "Narration", "Reference", "Debit", "Credit", "Balance"),
        ("03/03/2026", "TRANSFER OUT", "REF001", "25,000.00", "", "1,20,450.00"),
        ("04/03/2026", "TRANSFER IN", "REF002", "", "50,000.00", "1,70,450.00"),
        ("04/03/2026", "CASH", "REF003", "10,000.00", "", "1,60,450.00"))


def page(rows: tuple[tuple[str, ...], ...] = ROWS, turn: float = 0.6) -> Image.Image:
    image = Image.new("RGB", (1654, 900), "white")
    draw, font = ImageDraw.Draw(image), ImageFont.truetype("arial.ttf", 28)
    draw.text((100, 60), "Account Number: 900000000101", font=font, fill=(20, 20, 20))
    for n, row in enumerate(rows):
        for x, text in zip((100, 330, 640, 860, 1090, 1340), row, strict=True):
            draw.text((x, 170 + n * 60), text, font=font, fill=(20, 20, 20))
    return image.rotate(turn, fillcolor="white")


def scan(*pages: Image.Image, kind: str = "PDF") -> bytes:
    out = io.BytesIO()
    pages[0].save(out, kind, save_all=len(pages) > 1, append_images=pages[1:])
    return out.getvalue()


def statement(debit: tuple[str, float]) -> list[Piece]:
    """One account line, the headings and one payment, as the engine would place them."""
    where = (45, 150, 290, 400, 500)
    head = zip(where, ("Date", "Narration", "Debit", "Credit", "Balance"), strict=True)
    row = ((45, "03/03/2026", 99.0), (150, "CASH", 99.0), (290, *debit), (500, "1,20,450.00", 99.0))
    return [Piece(line=1, left=45, right=240, text="Account Number: 900000000101", confidence=99),
            *(Piece(line=3, left=x, right=x + 50, text=t, confidence=99) for x, t in head),
            *(Piece(line=4, left=x, right=x + 60, text=t, confidence=c) for x, t, c in row)]


class ArrangeTests(unittest.TestCase):
    def test_a_place_that_cannot_be_read_is_shown_and_not_dropped(self) -> None:
        def box(x: float) -> list[list[float]]:
            return [[x, 0], [x + 50, 0], [x + 50, 20], [x, 20]]
        pieces = arrange([Found(box(0), "Balance", .99), Found(box(300), "", .1)], 1000)
        self.assertEqual([(p.text, doubtful(p, 95)) for p in pieces], [("Balance", False), ("", True)])
        self.assertLess(page_confidence(pieces), 99)
        self.assertEqual([x.text for x in as_lines([(1, [p.model_dump() for p in pieces])])], ["Balance"])

    def test_a_file_that_ends_the_reader_again_and_again_is_given_up(self) -> None:
        started: list[int] = []

        def dies(_mode: str, first: int, _path: object, _sha: str) -> Iterator[dict[str, int]]:
            started.append(first)
            yield {"pages": 400}
            raise ImportFileError("FILE_TOO_COMPLEX")
        with mock.patch.object(reader, "_messages", dies), self.assertRaises(ImportFileError):
            list(read_pages(Path("x"), "0"))
        self.assertEqual(started, [1, 2, 3])

    def test_a_tilted_page_gives_straight_lines(self) -> None:
        def box(x: float, y: float, width: float) -> list[list[float]]:
            return [[x, y + x * .05], [x + width, y + (x + width) * .05], [x + width, y + 20 + (x + width) * .05], [x, y + 20 + x * .05]]
        pieces = arrange([Found(box(500, 100, 100), "right", .99), Found(box(0, 100, 100), "left", .5), Found(box(0, 160, 80), "below", 1)], 1000)
        self.assertEqual([p.text for p in pieces], ["left", "right", "below"])
        self.assertEqual(pieces[0].line, pieces[1].line)
        self.assertGreater(pieces[2].line, pieces[1].line)

    def test_a_date_that_was_cut_apart_is_one_date(self) -> None:
        def box(x: float, width: float) -> list[list[float]]:
            return [[x, 0], [x + width, 0], [x + width, 20], [x, 20]]
        [piece] = arrange([Found(box(0, 50), "12/03", .99), Found(box(52, 60), "/2026", .97)], 1000)
        self.assertEqual((piece.text, piece.confidence), ("12/03/2026", 97.0))
        [kept] = arrange([Found(box(0, 50), "A / B 5", .99)], 1000)
        self.assertEqual(kept.text, "A / B 5")

    def test_confidence_counts_characters_and_is_never_rounded_up(self) -> None:
        [piece] = arrange([Found([[0, 0], [9, 0], [9, 9], [0, 9]], "x", .8999)], 100)
        self.assertEqual(piece.confidence, 89.9)
        long, short = Piece(line=1, left=0, right=1, text="a" * 9, confidence=100), Piece(line=1, left=2, right=3, text="b", confidence=0)
        self.assertEqual(page_confidence([long, short]), 90.0)

    def test_line_numbers_run_through_the_pages(self) -> None:
        one = [Piece(line=2, left=0, right=1, text="x", confidence=100).model_dump()]
        self.assertEqual([(x.number, x.place) for x in as_lines([(1, one), (2, one)])], [(2, "p. 1"), (5, "p. 2")])


class OcrTests(ImportTests):
    def found(self, name: str, content: bytes) -> str:
        self.put(name, content)
        self.link(self.case)
        [row] = self.expect(200, self.io, "GET", f"/cases/{self.case}/evidence")
        self.assertEqual(row["processing_status"], "NEEDS_OCR")
        return row["id"]

    def ocr(self, evidence: str, path: str = "", method: str = "POST", code: int = 200, **body: object) -> dict:  # type: ignore[type-arg]
        return self.expect(code, self.io, method, f"/cases/{self.case}/evidence/{evidence}/ocr{path}", **body)

    def fake(self, *pages: ReadPage) -> object:
        def reads(_path: object, _sha: str, first: int = 1) -> Iterator[ReadPage]:
            yield from (p for p in pages if p.page >= first)
        return mock.patch.object(service, "read_pages", reads)

    @staticmethod
    def text(number: int, *texts: tuple[str, float], count: int = 1) -> ReadPage:
        return ReadPage(number, count, [Piece(line=n + 1, left=0, right=100, text=t, confidence=c) for n, (t, c) in enumerate(texts)])

    def test_a_scanned_statement_from_picture_to_payment(self) -> None:
        content = scan(page())
        evidence = self.found("statement.pdf", content)
        read = self.ocr(evidence)
        [only] = read["pages"]
        self.assertEqual((read["label"], read["page_count"], only["status"]), ("processed extract (OCR)", 1, "READ"))
        self.assertGreater(only["confidence"], 90)
        if not read["finished"]:
            read = self.ocr(evidence, "/review?page=1", corrections=[])
        self.assertTrue(read["finished"])
        [row] = self.expect(200, self.io, "GET", f"/cases/{self.case}/evidence")
        self.assertEqual((row["processing_status"], row["category"]), ("REGISTERED", "BANK_STATEMENT"))
        self.expect(204, self.io, "POST", f"/cases/{self.case}/evidence/confirm", evidence_ids=[evidence])
        run = self.run_import(evidence)
        self.assertEqual((run["status"], run["rows_imported"], run["rows_rejected"], run["warnings"].get("READ_FROM_SCAN")), ("SUCCEEDED", 3, 0, 1), run)
        paid = self.expect(200, self.io, "POST", f"/cases/{self.case}/transactions", limit=50)
        self.assertEqual([(p["debit_paise"], p["credit_paise"]) for p in paid["results"]], [(2500000, None), (None, 5000000), (1000000, None)])
        self.assertEqual({p["source"]["ocr_confidence"] for p in paid["results"]}, {only["confidence"]})
        self.assertEqual((self.folder / "statement.pdf").read_bytes(), content, "the original is not touched")
        [(outcome, details)] = self.sql("SELECT outcome, metadata FROM app.audit_events WHERE action = 'OCR_RUN' AND case_id = %s", self.case)
        self.assertEqual((outcome, details["page_count"], details["failed_count"]), ("SUCCESS", 1, 0))

    def test_a_picture_and_its_preview(self) -> None:
        evidence = self.found("photo.png", scan(page(turn=0), kind="PNG"))
        self.assertIn("25,000.00", str(self.ocr(evidence)["pages"]))
        shown = self.ocr(evidence, "/picture?page=1", "GET")["png_base64"]
        self.assertTrue(base64.b64decode(shown).startswith(b"\x89PNG"))
        self.ocr(evidence, "/picture?page=2", "GET", code=422)

    def test_doubtful_text_waits_for_the_officer(self) -> None:
        evidence = self.found("scan.pdf", scan(page()))
        with self.fake(self.text(1, ("Account 12B", 71.0), ("clear", 99.0))):
            read = self.ocr(evidence)
        self.assertEqual((read["finished"], read["pages"][0]["doubtful"]), (False, 1))
        self.expect(409, self.io, "POST", f"/cases/{self.case}/evidence/confirm", evidence_ids=[evidence])
        done = self.ocr(evidence, "/review?page=1", corrections=[{"piece": 0, "text": "Account 128"}])
        self.assertEqual((done["finished"], done["editable"], done["pages"][0]["pieces"][0]["text"], done["pages"][0]["pieces"][0]["corrected"]),
                         (True, False, "Account 128", True))
        self.assertEqual(done["pages"][0]["pieces"][0]["read_as"], "Account 12B", "what the machine read stays")
        self.ocr(evidence, "/review?page=1", code=409, corrections=[])
        with self.assertRaisesRegex(ProvisioningError, "CheckViolation"):
            self.sql("UPDATE app.ocr_pages SET confidence = 100 WHERE evidence_id = %s RETURNING page", evidence)

    def test_what_was_read_cannot_be_overwritten_even_before_the_import(self) -> None:
        evidence = self.found("scan.pdf", scan(page()))
        with self.fake(self.text(1, ("x", 71.0))):
            self.ocr(evidence)
        for change in ("pieces = '[]'", "confidence = 100", "status = 'FAILED', confidence = NULL"):
            with self.subTest(change), self.assertRaisesRegex(ProvisioningError, "CheckViolation"):
                self.sql(f"UPDATE app.ocr_pages SET {change} WHERE evidence_id = %s RETURNING page", evidence)

    def test_a_deleted_piece_moves_no_other_and_a_page_is_compared_once(self) -> None:
        evidence = self.found("scan.pdf", scan(page(), page()))
        with self.fake(self.text(1, ("smudge", 40.0), ("1,000.00", 99.0), ("2,000.00", 99.0), count=2), self.text(2, ("y", 40.0), count=2)):
            self.ocr(evidence)
        after = self.ocr(evidence, "/review?page=1", corrections=[{"piece": 0, "text": ""}])
        self.assertEqual([p["text"] for p in after["pages"][0]["pieces"]], ["", "1,000.00", "2,000.00"])
        self.ocr(evidence, "/review?page=1", code=409, corrections=[{"piece": 1, "text": "1,000.50"}])
        self.assertEqual(self.ocr(evidence, "", "GET")["pages"][0]["pieces"][1]["text"], "1,000.00")

    def test_an_unreadable_page_is_only_left_out_on_purpose(self) -> None:
        evidence = self.found("scan.pdf", scan(page(), page()))
        with self.fake(self.text(1, ("Account Number: 900000000101", 99.0), count=2), ReadPage(2, 2, None)):
            self.assertFalse(self.ocr(evidence)["finished"])
        self.ocr(evidence, "/review?page=2", code=409, corrections=[])
        self.ocr(evidence, "/review?page=1", code=409, leave_out=True)
        done = self.ocr(evidence, "/review?page=2", leave_out=True)
        self.assertEqual((done["finished"], done["pages"][1]["status"], bool(done["pages"][1]["reviewed_at"])), (True, "FAILED", True))
        [(details,)] = self.sql("SELECT metadata FROM app.audit_events WHERE action = 'OCR_PAGE_LEFT_OUT' AND case_id = %s", self.case)
        self.assertEqual(details["selected_count"], 2)

    def test_the_source_line_names_what_the_officer_changed(self) -> None:
        evidence = self.found("statement.pdf", scan(page()))
        with self.fake(ReadPage(1, 1, statement(("10,000.00", 60.0)))):
            self.ocr(evidence)
        done = self.ocr(evidence, "/review?page=1", corrections=[{"piece": 8, "text": "1,000.00"}])
        self.assertTrue(done["finished"])
        self.sql("UPDATE app.evidence SET category = 'BANK_STATEMENT' WHERE id = %s RETURNING id", evidence)
        self.expect(204, self.io, "POST", f"/cases/{self.case}/evidence/confirm", evidence_ids=[evidence])
        self.assertEqual(self.run_import(evidence)["rows_imported"], 1)
        [paid] = self.expect(200, self.io, "POST", f"/cases/{self.case}/transactions", limit=50)["results"]
        [line] = self.expect(200, self.io, "POST", f"/cases/{self.case}/sources", record_type="BANK_STATEMENT", record_ids=[paid["source"]["record_id"]])
        [changed] = line["corrections"]
        self.assertEqual((changed["read_as"], changed["text"], bool(changed["by_name"])), ("10,000.00", "1,000.00", True))

    def test_every_way_a_run_ends_is_recorded(self) -> None:
        evidence = self.found("scan.pdf", scan(page()))
        (self.folder / "scan.pdf").unlink()
        self.expect(409, self.io, "POST", f"/cases/{self.case}/evidence/{evidence}/ocr")
        actions = self.sql("SELECT action, outcome FROM app.audit_events WHERE action LIKE 'OCR%%' AND case_id = %s ORDER BY seq", self.case)
        self.assertEqual(actions, [("OCR_STARTED", "SUCCESS"), ("OCR_RUN", "FAILED")])

    def test_reading_ends_when_the_officer_logs_out(self) -> None:
        evidence = self.found("scan.pdf", scan(page(), page()))

        def reads(_path: object, _sha: str, first: int = 1) -> Iterator[ReadPage]:
            yield self.text(1, ("one", 99.0), count=2)
            self.expect(204, self.io, "POST", "/auth/logout")
            yield self.text(2, ("two", 99.0), count=2)
        with mock.patch.object(service, "read_pages", reads):
            self.ocr(evidence, code=401)
        self.assertEqual(self.sql("SELECT page FROM app.ocr_pages WHERE evidence_id = %s", evidence), [(1,)])
        [(outcome, details)] = self.sql("SELECT outcome, metadata FROM app.audit_events WHERE action = 'OCR_RUN' AND case_id = %s", self.case)
        self.assertEqual((outcome, details["failure_code"], details["page_count"]), ("FAILED", "SESSION_ENDED", 1))

    def test_looking_at_a_page_is_recorded(self) -> None:
        evidence = self.found("photo.png", scan(page(turn=0), kind="PNG"))
        self.ocr(evidence, "/picture?page=1", "GET")
        [(details,)] = self.sql("SELECT metadata FROM app.audit_events WHERE action = 'OCR_READ' AND case_id = %s", self.case)
        self.assertEqual(details["selected_count"], 1)

    def test_continues_after_a_stop_and_after_a_bad_page(self) -> None:
        evidence = self.found("long.pdf", scan(page(), page(), page()))
        with self.fake(self.text(1, ("one", 99.0), count=3)):
            self.assertFalse(self.ocr(evidence)["finished"])
        read: list[int] = []

        def rest(_path: object, _sha: str, first: int = 1) -> Iterator[ReadPage]:
            read.append(first)
            yield ReadPage(2, 3, None)
            yield self.text(3, ("three", 99.0), count=3)
        with mock.patch.object(service, "read_pages", rest):
            after = self.ocr(evidence)
        self.assertEqual((read, [p["status"] for p in after["pages"]], after["finished"]), ([2], ["READ", "FAILED", "READ"], False))
        with self.fake(self.text(2, ("two", 99.0), count=3)):
            self.assertTrue(self.ocr(evidence)["finished"])

    def test_the_threshold_is_the_administrators(self) -> None:
        self.expect(403, self.io, "POST", "/admin/settings/ocr-confidence", percent=60)
        self.expect(204, self.admin, "POST", "/admin/settings/ocr-confidence", percent=60)
        self.addCleanup(self.expect, 204, self.admin, "POST", "/admin/settings/ocr-confidence", percent=95)
        evidence = self.found("scan.pdf", scan(page()))
        with self.fake(self.text(1, ("x", 71.0))):
            self.assertTrue(self.ocr(evidence)["finished"])

    def test_an_administrator_and_a_stranger_are_refused(self) -> None:
        evidence = self.found("scan.pdf", scan(page()))
        for path, method in (("", "POST"), ("", "GET"), ("/picture", "GET"), ("/review", "POST"), ("/stop", "POST")):
            with self.subTest(path):
                self.expect(403, self.admin, method, f"/cases/{self.case}/evidence/{evidence}/ocr{path}", **({"corrections": []} if path == "/review" else {}))

    def test_another_file_than_the_registered_one_is_refused(self) -> None:
        content = scan(page())
        (self.folder / "x.pdf").write_bytes(content)
        with self.assertRaises(ImportFileError) as caught:
            list(read_pages(self.folder / "x.pdf", hashlib.sha256(b"other").hexdigest()))
        self.assertEqual(caught.exception.code, "EVIDENCE_CHANGED")

    def test_no_picture_at_all(self) -> None:
        content = b"\x89PNG\r\n\x1a\n" + b"broken" * 20
        evidence = self.found("broken.png", content)
        self.ocr(evidence, code=422)
        self.assertEqual(self.sql("SELECT outcome FROM app.audit_events WHERE action = 'OCR_RUN' AND case_id = %s", self.case), [("FAILED",)])


if __name__ == "__main__":
    unittest.main()
