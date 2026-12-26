"""Reports, letters, templates and legal references over HTTP. Synthetic data only."""

from __future__ import annotations

import hashlib
import io
import unittest
import zipfile
from pathlib import Path
from typing import Any

import docx
import pypdf

from tests import test_auth_integration as base
from tests.test_analysis_integration import BANK, CAF
from tests.test_cdr_import_integration import ImportTests, cdr
from tests.test_query_integration import A, B, call

setUpModule = base.setUpModule

DISCLAIMER = "This document is a processed extract. Original files are preserved unaltered."
LETTER = {"recipient": "Test Telecom\nChennai", "numbers": A, "records": "CDR and CAF", "period": "2026-03-01 to 2026-03-31",
          "legal_basis": "typed by the officer", "reply_by": "2026-04-15", "designation": "Inspector"}


class DocumentTests(ImportTests):
    def create(self, code: int = 201, **body: Any) -> Any:
        return self.expect(code, self.io, "POST", f"/cases/{self.case}/documents", **body)

    def preview(self, document: dict[str, Any]) -> dict[str, Any]:
        return self.expect(200, self.io, "GET", f"/cases/{self.case}/documents/{document['id']}/preview")  # type: ignore[no-any-return]

    def path(self, document: dict[str, Any], file_format: str) -> Path:
        [name] = [f["filename"] for f in document["files"] if f["file_format"] == file_format]
        return self.own_folder / "documents" / self.case / name

    def template(self, code: int, name: str, content: bytes, kind: str = "LETTER") -> Any:
        path = self.own_folder / name
        path.write_bytes(content)
        return self.expect(code, self.io, "POST", "/document-templates", name="Synthetic template", kind=kind, path=str(path))

    @staticmethod
    def docx(*lines: str) -> bytes:
        document, data = docx.Document(), io.BytesIO()
        for line in lines:
            document.add_paragraph(line)
        document.save(data)
        return data.getvalue()

    def test_a_report_names_files_hashes_person_time_and_disclaimer(self) -> None:
        content = cdr(call(A, B, "2026-03-02 10:00:00"))
        run = self.import_file("calls.csv", content)
        report = self.create(template="CASE_REPORT", language="en")
        self.assertEqual((report["status"], report["version"], {f["file_format"] for f in report["files"]}), ("DRAFT", 1, {"docx", "pdf"}))
        case = self.expect(200, self.io, "GET", f"/cases/{self.case}")
        shown = self.preview(report)
        self.assertEqual(shown["intact"], {"docx": True, "pdf": True})
        pages = "".join(p.extract_text() for p in pypdf.PdfReader(self.path(report, "pdf")).pages)
        for text in (shown["text"], pages):
            for part in (case["crime_number"], "calls.csv", run["source_sha256"], "Synthetic Officer", "IST", DISCLAIMER):
                self.assertIn(part.replace(" ", ""), "".join(text.split()))
        self.assertEqual(shown["text"].strip().splitlines()[-1], DISCLAIMER)

    def test_a_letter_asks_for_missing_fields_and_names_no_files(self) -> None:
        self.import_file("calls.csv", cdr(call(A, B, "2026-03-02 10:00:00")))
        answer = self.create(422, template="LETTER_TELECOM", language="en", fields={**LETTER, "legal_basis": " ", "period": ""})
        self.assertEqual((answer["code"], answer["detail"]), ("missing_fields", "period, legal_basis"))
        self.assertEqual(self.expect(200, self.io, "GET", f"/cases/{self.case}/documents"), [])
        for language in ("en", "ta"):
            letter = self.create(template="LETTER_TELECOM", language=language, fields=LETTER)
            text = self.preview(letter)["text"]
            for part in (A, "typed by the officer", "Synthetic Officer", "IST"):
                self.assertIn(part, text)
            for part in ("calls.csv", "SHA-256", DISCLAIMER, "{{"):
                self.assertNotIn(part, text)

    def test_fields_are_suggested_from_the_case(self) -> None:
        self.import_file("bank.csv", BANK)
        self.import_file("calls.csv", cdr(*(call(A, B, f"2026-03-0{day} 10:00:00") for day in (1, 2, 3, 4, 5, 6))))
        fields = {t["key"]: {f["key"]: f["suggestion"] for f in t["fields"]} for t in self.expect(200, self.io, "GET", f"/cases/{self.case}/document-templates")}
        self.assertIn(B, fields["LETTER_TELECOM"]["numbers"])
        self.assertIn("555444333222", fields["LETTER_BANK"]["accounts"])
        self.assertEqual(fields["LETTER_BANK"]["period"], "2026-03-01 to 2026-03-06")
        self.assertIsNone(fields["LETTER_BANK"]["legal_basis"], "legal provisions are never offered unasked")

    def test_nothing_is_overwritten_and_a_review_happens_once(self) -> None:
        first = self.create(template="LETTER_TELECOM", fields=LETTER)
        self.assertEqual({k: first["fields"][k] for k in LETTER}, LETTER, "a new version starts from these")
        before = self.path(first, "docx").read_bytes()
        second = self.create(template="LETTER_TELECOM", fields=LETTER)
        self.assertEqual((first["version"], second["version"]), (1, 2))
        self.assertEqual(self.path(first, "docx").read_bytes(), before)
        url = f"/cases/{self.case}/documents/{first['id']}/review"
        reviewed = self.expect(200, self.io, "POST", url)
        self.assertEqual((reviewed["status"], reviewed["reviewed_by_name"]), ("REVIEWED", "Synthetic Officer"))
        self.expect(409, self.io, "POST", url)
        self.path(first, "pdf").write_bytes(b"changed")
        self.assertEqual(self.preview(first)["intact"], {"docx": True, "pdf": False})

    def test_an_email_is_only_a_text_draft(self) -> None:
        draft = self.create(template="EMAIL_DRAFT", fields={"recipient": "nodal@example.invalid", "subject": "Records", "message": "{{officer}} stays text", "designation": "SI"})
        self.assertEqual([f["file_format"] for f in draft["files"]], ["txt"])
        self.assertIn("{{officer}} stays text", self.preview(draft)["text"])

    def test_a_supplied_template_is_filled_and_kept(self) -> None:
        content = self.docx("Case {{crime_number}}", "To {{ recipient }}", "Ref {{my_reference}}")
        key = self.template(201, "own.docx", content)["id"]
        self.template(409, "own.docx", content)
        [listed] = [t for t in self.expect(200, self.io, "GET", f"/cases/{self.case}/document-templates") if t["supplied"]]
        self.assertEqual((listed["key"], [f["key"] for f in listed["fields"]]), (key, ["recipient", "my_reference"]))
        self.assertEqual(self.create(422, template=key, fields={"recipient": "X"})["detail"], "my_reference")
        letter = self.create(template=key, fields={"recipient": "Bank\nChennai", "my_reference": "R-1"})
        text = self.preview(letter)["text"]
        self.assertIn("To Bank\nChennai", text)
        self.assertIn("Ref R-1", text)
        name, _ = self.new_user()
        other = self.login(name, base.SECOND)
        theirs = self.expect(201, other, "POST", "/cases", crime_number="SYN-X", incident_date="2026-03-01", station="S", district="D")["id"]
        self.expect(403, other, "POST", f"/cases/{theirs}/documents", template=key, fields={"recipient": "X", "my_reference": "Y"})

    def test_a_supplied_report_template_still_ends_with_files_and_disclaimer(self) -> None:
        self.import_file("calls.csv", cdr(call(A, B, "2026-03-02 10:00:00")))
        key = self.template(201, "r.docx", self.docx("Report {{crime_number}}"), "REPORT")["id"]
        text = self.preview(self.create(template=key))["text"]
        self.assertIn(hashlib.sha256((self.folder / "calls.csv").read_bytes()).hexdigest(), text)
        self.assertTrue(text.strip().endswith(DISCLAIMER))

    def test_dangerous_or_broken_templates_are_refused(self) -> None:
        def with_part(name: str, content: bytes) -> bytes:
            data = io.BytesIO(self.docx("x"))
            with zipfile.ZipFile(data, "a") as archive:
                archive.writestr(name, content)
            return data.getvalue()
        link = b'<Relationships><Relationship TargetMode="External" Target="http://example.invalid"/></Relationships>'
        for code, name, content in (
                ("template_has_active_content", "a.docx", with_part("word/vbaProject.bin", b"x")),
                ("template_has_active_content", "b.docx", with_part("word/embeddings/o.bin", b"x")),
                ("template_has_links", "c.docx", with_part("word/_rels/other.xml.rels", link)),
                ("template_too_large", "d.docx", with_part("word/big.xml", b"0" * 60_000_000)),
                ("placeholder_malformed", "e.docx", self.docx("Hello {{Name}}")),
                ("placeholder_reserved", "f.docx", self.docx("{{evidence_files}}")),
                ("template_not_readable", "g.docx", b"not a document"),
                ("template_format", "h.docm", self.docx("x"))):
            with self.subTest(name):
                self.assertEqual(self.template(422, name, content)["code"], code)

    def test_hidden_links_fields_and_foreign_parts_are_refused(self) -> None:
        """Each of these passed an earlier check that only looked for one spelling."""
        kinds = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

        def changed(body: str = "", rel: str = "", part: tuple[str, bytes] | None = None, encoding: str = "utf-8") -> bytes:
            data = io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(self.docx("Hello"))) as old, zipfile.ZipFile(data, "w") as new:
                for item in old.namelist():
                    content = old.read(item)
                    if item == "word/document.xml":
                        content = content.replace(b"<w:sectPr", body.encode() + b"<w:sectPr", 1)
                    if item == "word/_rels/document.xml.rels" and rel:
                        text = content.decode().replace("</Relationships>", rel + "</Relationships>")
                        content = text.replace("UTF-8", "UTF-16").encode("utf-16") if encoding == "utf-16" else text.encode()
                    if item == "[Content_Types].xml" and part:
                        content = content.replace(b"</Types>", b'<Default Extension="bin" ContentType="application/octet-stream"/><Default Extension="html" ContentType="text/html"/></Types>')
                    new.writestr(item, content)
                if part:
                    new.writestr(*part)
            return data.getvalue()

        def field(text: str) -> str:
            return (f'<w:p><w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText>{text[:4]}</w:instrText></w:r><w:r><w:instrText>{text[4:]}</w:instrText></w:r>'
                    '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>')
        outside = f'<Relationship Id="rId900" Type="{kinds}/image" Target="http://example.invalid/x" TargetMode="%s"/>'
        cases = {
            "coded.docx": changed(rel=outside % "&#69;xternal"), "utf16.docx": changed(rel=outside % "External", encoding="utf-16"),
            "attached.docx": changed(rel=f'<Relationship Id="rId900" Type="{kinds}/attachedTemplate" Target="media/x.bin"/>', part=("word/media/x.bin", b"x")),
            "picture.docx": changed(field('INCLUDEPICTURE "http://example.invalid/x"')), "dde.docx": changed(field("DDEAUTO cmd x")),
            "simple.docx": changed('<w:p><w:fldSimple w:instr="INCLUDETEXT x"/></w:p>'),
            "chunk.docx": changed('<w:altChunk r:id="rId900" xmlns:r="' + kinds + '"/>', f'<Relationship Id="rId900" Type="{kinds}/aFChunk" Target="x.html"/>', ("word/x.html", b"<img>")),
            "ole.docx": changed(rel=f'<Relationship Id="rId900" Type="{kinds}/oleObject" Target="obj/x.bin"/>', part=("word/obj/x.bin", b"x")),
        }
        for name, content in cases.items():
            with self.subTest(name):
                self.assertIn(self.template(422, name, content)["code"], ("template_has_links", "template_has_active_content"))
        self.template(201, "page.docx", changed(field(" PAGE ")))

    def test_small_files_with_huge_tables_are_refused(self) -> None:
        document, data = docx.Document(), io.BytesIO()
        table = document.add_table(2, 2)
        table.cell(0, 0)._tc.grid_span = 1_000_000
        document.save(data)
        self.assertEqual(self.template(422, "wide.docx", data.getvalue())["code"], "template_too_large")
        document, data = docx.Document(), io.BytesIO()
        table = document.add_table(1_500, 1)
        for row in table.rows:
            row._tr.tc_lst[0].vMerge = "continue"
        table.rows[0]._tr.tc_lst[0].vMerge = "restart"
        document.save(data)
        key = self.template(201, "tall.docx", data.getvalue())["id"]
        self.preview(self.create(template=key))

    def test_a_report_names_no_other_case(self) -> None:
        """An officer who is only assigned to this case may read its documents."""
        self.import_file("calls.csv", cdr(call(A, B, "2026-03-02 10:00:00")))
        other = self.expect(201, self.io, "POST", "/cases", crime_number="SYN-SECRET-2", incident_date="2026-03-01", station="S", district="D")["id"]
        mine, self.case = self.case, other
        self.expect(200, self.io, "POST", f"/cases/{other}/folder", path=str(self.folder))
        self.run_import(self.confirm("calls.csv"))
        self.case = mine
        self.assertTrue(self.expect(200, self.io, "GET", f"/cases/{mine}/links"))
        self.assertNotIn("SYN-SECRET-2", self.preview(self.create(template="CASE_REPORT"))["text"])

    def test_documents_stay_in_their_case(self) -> None:
        letter = self.create(template="LETTER_TELECOM", fields=LETTER)
        other = self.new_case()
        self.expect(403, self.io, "GET", f"/cases/{other}/documents/{letter['id']}/preview")
        self.expect(403, self.io, "POST", f"/cases/{other}/documents/{letter['id']}/review")

    def test_legal_references_need_case_facts_and_follow_the_date(self) -> None:
        self.assertEqual(self.expect(200, self.io, "GET", f"/cases/{self.case}/legal")["suggestions"], [])
        self.import_file("bank.csv", BANK)
        self.import_file("caf.csv", CAF)
        answer = self.expect(200, self.io, "GET", f"/cases/{self.case}/legal")
        self.assertIn("Legal Cell", answer["advisory_en"])
        self.assertTrue(answer["suggestions"])
        for suggestion in answer["suggestions"]:
            self.assertTrue(suggestion["facts"], suggestion)
            self.assertFalse(suggestion["reviewed"])
            self.assertNotIn("Penal Code", suggestion["act"])
        old = self.expect(200, self.io, "PATCH", f"/cases/{self.case}", incident_date="2024-06-30")
        self.assertEqual(old["incident_date"], "2024-06-30")
        acts = {s["act"] for s in self.expect(200, self.io, "GET", f"/cases/{self.case}/legal")["suggestions"]}
        self.assertFalse([act for act in acts if act.startswith("Bharatiya")])

    def test_the_program_folder_cannot_be_an_evidence_folder(self) -> None:
        from app.db.paths import app_folder
        folder = app_folder()
        if folder.is_dir():
            self.expect(409, self.io, "POST", f"/cases/{self.case}/folder", path=str(folder))
        self.expect(409, self.io, "POST", f"/cases/{self.case}/folder", path=str(folder.parent))


if __name__ == "__main__":
    unittest.main()
