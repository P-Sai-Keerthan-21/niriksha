"""CAF parsing on synthetic tables and forms. No database."""

from __future__ import annotations

import json
import unittest
from datetime import date

from app.parsers.caf import CafFile, CafRow
from app.parsers.source_file import ImportFileError
from app.parsers.table_file import RejectedRow
from app.parsers.table_source import SourceLine

VALUES = {
    "Mobile Number": "9000000001", "Subscriber Name": "செயற்கை நபர்", "Father's Name": "Synthetic Parent",
    "Date of Birth": "25/12/1990", "Address": "12, மாதிரி தெரு, Chennai", "ID Type": "SYNTHETIC ID", "ID Number": "SYN-0001",
    "Alternate Number": "9000000002", "Email": "Person@Example.com", "SIM Number": "8991000000000000001",
    "IMEI": "350000000000001", "Activation Date": "02-Mar-2026", "Operator": "SYN-TEL", "Circle": "Tamil Nadu",
    "Point of Sale": "SYN SHOP"}
EXPECTED = (
    "+919000000001", "செயற்கை நபர்", "Synthetic Parent", date(1990, 12, 25), "12, மாதிரி தெரு, Chennai", "SYNTHETIC ID",
    "SYN-0001", "+919000000002", "person@example.com", "8991000000000000001", "350000000000001", date(2026, 3, 2),
    "SYN-TEL", "Tamil Nadu", "SYN SHOP")


def read(lines: list[SourceLine]) -> tuple[CafFile, list[CafRow | RejectedRow]]:
    source = CafFile(lines)
    return source, list(source.rows())


def text(content: str, place: str | None = None) -> list[SourceLine]:
    return [SourceLine(n, place, None, line) for n, line in enumerate(content.split("\n"), 1)]


def table(*rows: dict[str, str]) -> str:
    return "\n".join(["\t".join(rows[0]), *("\t".join(row.values()) for row in rows)])


def form(values: dict[str, str]) -> str:
    return "\n".join(f"{label}  : {value}" for label, value in values.items())


class CafTableTests(unittest.TestCase):
    def one(self, **values: str) -> CafRow | RejectedRow:
        return read(text(table(VALUES | {name.replace("_", " "): value for name, value in values.items()})))[1][0]

    def test_field_order_is_the_order_of_the_database(self) -> None:
        self.assertEqual(CafRow._fields, (
            "source_row", "phone", "subscriber_name", "father_or_spouse_name", "date_of_birth", "address", "id_type",
            "id_number", "alternate_phone", "email", "sim_number", "imei", "activated_at", "operator", "circle",
            "point_of_sale", "warnings", "source_values", "source_place"))

    def test_every_field_of_a_table(self) -> None:
        source, rows = read(text("CUSTOMER LIST\n" + table(VALUES, VALUES | {"Mobile Number": "9000000003"})))
        self.assertEqual((rows[0].source_row, rows[0][1:16], rows[0].warnings), (3, EXPECTED, ()))  # type: ignore[union-attr]
        self.assertEqual(json.loads(rows[0].source_values), list(VALUES.values()))
        self.assertEqual((len(rows), source.header_row, source.file_warnings), (2, 2, {}))

    def test_missing_columns(self) -> None:
        source, rows = read(text("Name,Phone No,Address,Remarks\nSynthetic Person,9000000001,x,y"))
        self.assertEqual(source.file_warnings, {"OPTIONAL_COLUMN_MISSING": 12, "COLUMN_NOT_RECOGNISED": 1})
        for header, fields in (("Name,Address,Email", ("phone",)), ("Phone No,Address,Email", ("subscriber_name",))):
            with self.assertRaises(ImportFileError) as caught:
                read(text(header))
            self.assertEqual((caught.exception.code, caught.exception.fields), ("MISSING_COLUMN", fields))

    def test_doubtful_values(self) -> None:
        self.assertEqual(self.one(Mobile_Number="90000XXXXX")[1:3], ("INVALID_PHONE_NUMBER", "phone"))
        self.assertEqual(self.one(Mobile_Number="")[1:3], ("MISSING_VALUE", "phone"))
        row = self.one(Subscriber_Name="", Alternate_Number="x", Email="x", SIM_Number="x", IMEI="1",
                       Activation_Date="02-03-26", Date_of_Birth="31/02/1990", Address="x" * 1001)
        self.assertEqual(row.warnings, (  # type: ignore[union-attr]
            "SUBSCRIBER_NAME_MISSING", "DATE_OF_BIRTH_INVALID", "ADDRESS_TOO_LONG", "ALTERNATE_PHONE_INVALID",
            "EMAIL_INVALID", "SIM_NUMBER_INVALID", "IMEI_INVALID", "ACTIVATION_DATE_INVALID"))

    def test_other_address_and_spouse_are_used_when_the_usual_ones_are_empty(self) -> None:
        header = "Name,Mobile No,Address,Permanent Address,Father Name,Husband Name\n"
        _, rows = read(text(header + "A B,9000000001,,Far Street,,C D\nA B,9000000002,Near,Far,E,F"))
        self.assertEqual([(row.address, row.father_or_spouse_name, row.warnings) for row in rows], [  # type: ignore[union-attr]
            ("Far Street", "C D", ("PERMANENT_ADDRESS_USED",)), ("Near", "E", ())])


class CafFormTests(unittest.TestCase):
    def test_every_field_of_a_form(self) -> None:
        for place in (None, "p. 1"):
            with self.subTest(place):
                source, rows = read(text("CUSTOMER APPLICATION FORM\n\n" + form(VALUES), place))
                self.assertEqual([row[1:16] for row in rows], [EXPECTED])
                self.assertEqual((rows[0].source_row, rows[0].source_place, rows[0].warnings), (3, place, ()))  # type: ignore[union-attr]
                self.assertEqual((source.header_row, source.columns[:2]), (3, ["Mobile Number", "Subscriber Name"]))
                self.assertIn("செயற்கை நபர்", rows[0].source_values)

    def test_two_columns_wrapped_address_and_missing_fields(self) -> None:
        _, rows = read(text("Name  :  Synthetic Person  Mobile No  :  9000000001\nAddress : 12 Synthetic Street,\n"
                            "Chennai 600001\n\nCustomer Signature", "p. 1"))
        row = rows[0]
        self.assertEqual(row[1:3], ("+919000000001", "Synthetic Person"))
        self.assertEqual(row.address, "12 Synthetic Street, Chennai 600001")  # type: ignore[union-attr]
        self.assertEqual(row.warnings[0], "ADDRESS_JOINED_FROM_LINES")  # type: ignore[union-attr]
        self.assertIn("DATE_OF_BIRTH_MISSING", row.warnings)  # type: ignore[union-attr]
        self.assertIn("CIRCLE_MISSING", row.warnings)  # type: ignore[union-attr]

    def test_an_empty_value_does_not_take_its_neighbour(self) -> None:
        for lines in (text("Name :  Father Name : Q\nMobile No : 9000000001", "p. 1"),
                      [SourceLine(1, "S", ["Name", "", "Father Name", "Q"], None), SourceLine(2, "S", ["Mobile No", "9000000001"], None)],
                      [SourceLine(1, "S", ["Name", "", "Nominee", "", "Q"], None), SourceLine(2, "S", ["Mobile No", "9000000001"], None)]):
            _, rows = read(lines)
            self.assertIsNone(rows[0].subscriber_name)  # type: ignore[union-attr]

    def test_several_forms_and_repeated_labels(self) -> None:
        second = VALUES | {"Mobile Number": "9000000003", "Subscriber Name": "Other Person"}
        _, rows = read(text(form(VALUES) + "\n" + form(second)))
        self.assertEqual([row[1:3] for row in rows], [EXPECTED[:2], ("+919000000003", "Other Person")])
        _, rows = read(text("Mobile No : 9000000001\nName : A B\nName : C D\nEmail : a@example.com"))
        self.assertEqual((len(rows), rows[0].subscriber_name), (1, None))  # type: ignore[union-attr]
        self.assertIn("FIELD_REPEATED", rows[0].warnings)  # type: ignore[union-attr]
        _, rows = read(text("Name : A B\nMobile No : 9000000001\nPhone No : 9000000002"))
        self.assertEqual(rows[0][1:3], ("AMBIGUOUS_VALUE", "phone"))

    def test_a_form_in_a_sheet_or_in_delimited_text(self) -> None:
        pairs = [["Name", "", "Synthetic Person"], ["Mobile No", "9000000001", "Email", "a@example.com", "Circle", "SYN"]]
        source, rows = read([SourceLine(n, "Form", cells, None) for n, cells in enumerate(pairs, 4)]
                            + [SourceLine(1, "Notes", ["x"], None)])
        self.assertEqual((rows[0][1:3], rows[0].circle), (("+919000000001", "Synthetic Person"), "SYN"))  # type: ignore[union-attr]
        self.assertEqual(source.file_warnings["OTHER_SHEET_NOT_READ"], 1)
        _, rows = read(text('Name,Synthetic Person\nMobile No,9000000001\nAddress,"12, Street"'))
        self.assertEqual((rows[0][1:3], rows[0].address), (("+919000000001", "Synthetic Person"), "12, Street"))  # type: ignore[union-attr]

    def test_text_that_is_no_form(self) -> None:
        for content in ("", "a note\nabout nothing", "Name : x"):
            with self.assertRaisesRegex(ImportFileError, "HEADER_NOT_FOUND"):
                read(text(content))


if __name__ == "__main__":
    unittest.main()
