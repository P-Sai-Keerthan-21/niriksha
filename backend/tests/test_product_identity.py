"""The product name, and the old names that must stay because data hangs on them."""

import io
import unittest
from unittest.mock import MagicMock

from pypdf import PdfReader

from app.api import create_app
from app.assistant import wording
from app.db.connection import APP_DATABASE
from app.db.credentials import SecretValue
from app.db.paths import APP_DIR_NAME
from app.documents import render, report
from app.documents.templates import TEMPLATES, Text
from app.security import APP_ORIGIN


class ProductIdentityTests(unittest.TestCase):
    def test_the_backend_and_the_ai_part_carry_the_product_name(self) -> None:
        self.assertEqual(create_app(MagicMock(), SecretValue("x" * 43)).title, "NIRIKSHA Backend")
        self.assertIn("NIRIKSHA AI Engine", wording._TEXTS["LEGAL"])
        self.assertIn("NIRIKSHA AI Engine", wording._ELSEWHERE)
        self.assertFalse([text for text in wording._TEXTS.values() if "assistant" in text.lower()])

    def test_documents_name_the_program_in_their_properties(self) -> None:
        pdf = PdfReader(io.BytesIO(render.to_pdf([Text("x")], "Case report", "SYN 1/2026")))
        self.assertEqual((pdf.metadata or {}).get("/Creator"), "NIRIKSHA")
        self.assertEqual(render.new_docx().core_properties.author, "NIRIKSHA")

    def test_the_case_report_names_the_program_once_and_letters_do_not(self) -> None:
        case = MagicMock(crime_number="SYN 1/2026")
        for language in ("en", "ta"):
            end = render.to_text(report.closing(case, MagicMock(files=[]), "Officer", "now", language))
            self.assertEqual(end.count("NIRIKSHA, AI-Powered Cybercrime Investigation System"), 1)
            self.assertNotIn("NIRIKSHA", report.signature(case, "Officer", "now", language))
        self.assertNotIn("NIRIKSHA", repr(TEMPLATES))

    def test_names_that_lead_to_existing_data_are_unchanged(self) -> None:
        self.assertEqual(APP_DIR_NAME, "TN Investigation")
        self.assertEqual(APP_DATABASE, "tn_investigation")
        self.assertEqual(APP_ORIGIN, "app://tn-investigation")


if __name__ == "__main__":
    unittest.main()
