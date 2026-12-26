"""Excel, PDF and text files of every record type, imported over HTTP. Synthetic data only."""

from __future__ import annotations

import io
import unittest

import openpyxl
from fpdf import FPDF

from tests import test_auth_integration as base
from tests.test_analysis_integration import BANK, CAF, IPDR
from tests.test_cdr_import_integration import HEADER, ImportTests, cdr
from tests.test_query_integration import A, B, call

setUpModule = base.setUpModule


def excel(content: str, sheet: str = "Records") -> bytes:
    import csv
    book = openpyxl.Workbook()
    page = book.active
    page.title = sheet  # type: ignore[union-attr]
    for row in csv.reader(io.StringIO(content)):
        page.append(row)  # type: ignore[union-attr]
    data = io.BytesIO()
    book.save(data)
    return data.getvalue()


def pdf(*lines: str) -> bytes:
    page = FPDF()
    page.add_page()
    page.set_font("Helvetica", size=10)
    for line in lines:
        page.cell(0, 8, line, new_x="LMARGIN", new_y="NEXT")
    return bytes(page.output())


class RecordImportTests(ImportTests):
    def read(self, name: str, content: str | bytes, kind: str, count: int) -> dict:  # type: ignore[type-arg]
        run = self.import_file(name, content)
        self.assertEqual((run["status"], run["record_type"], run["rows_imported"], run["rows_rejected"]), ("SUCCEEDED", kind, count, 0), run)
        return run

    def test_the_same_records_from_text_and_excel(self) -> None:
        for kind, content, count, table in (("CDR", cdr(call(A, B, "2026-03-02 10:00:00")), 1, "cdr_records"), ("IPDR", IPDR, 2, "ipdr_records"),
                                            ("CAF", CAF, 1, "caf_records"), ("BANK_STATEMENT", BANK, 4, "bank_records")):
            with self.subTest(kind):
                self.read(f"{kind}.csv", content, kind, count)
                run = self.read(f"{kind}.xlsx", excel(content), kind, count)
                self.assertEqual(run["warnings"].get("CALL_ALSO_IN_OTHER_FILE" if kind == "CDR" else "RECORD_ALSO_IN_OTHER_FILE"), count)
                places = self.sql(f"SELECT DISTINCT source_place FROM app.{table} WHERE case_id = %s ORDER BY 1", self.case)
                self.assertEqual(places, [("Records",), (None,)])

    def test_a_subscriber_form_in_a_pdf(self) -> None:
        self.read("form.pdf", pdf("Customer Application Form", f"Mobile Number: {A}", "Subscriber Name: Synthetic Person One", "Date of Birth: 15-Jan-1990",
                                  "Address: 12 Test Street Chennai", "Operator: Test Telecom", "Circle: Tamil Nadu"), "CAF", 1)
        [row] = self.sql("SELECT phone, subscriber_name, date_of_birth::text, operator, source_place FROM app.caf_records WHERE case_id = %s", self.case)
        self.assertEqual(row, (A, "Synthetic Person One", "1990-01-15", "Test Telecom", "p. 1"))

    def test_rejected_lines_of_other_types_are_kept(self) -> None:
        run = self.import_file("ipdr.csv", IPDR + f"{A},,not-an-address,1,,,2026-03-02 13:00:00,,1,1,\n")
        self.assertEqual((run["rows_read"], run["rows_imported"], run["rows_rejected"]), (3, 2, 1))
        self.assertTrue(run["reject_reasons"])

    def test_a_wrongly_corrected_type_fails_with_a_reason(self) -> None:
        self.put("a.csv", "\n".join([HEADER, call(A, B, "2026-03-02 10:00:00")]) + "\n")
        self.link(self.case)
        [evidence] = self.expect(200, self.io, "GET", f"/cases/{self.case}/evidence")
        self.expect(204, self.io, "POST", f"/cases/{self.case}/evidence/{evidence['id']}/category", category="BANK_STATEMENT")
        self.expect(204, self.io, "POST", f"/cases/{self.case}/evidence/confirm", evidence_ids=[evidence["id"]])
        run = self.run_import(evidence["id"])
        self.assertEqual((run["status"], run["record_type"]), ("FAILED", "BANK_STATEMENT"))
        self.assertIn(run["failure_code"], ("HEADER_NOT_FOUND", "MISSING_COLUMN"))


if __name__ == "__main__":
    unittest.main()
