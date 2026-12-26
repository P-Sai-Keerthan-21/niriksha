"""Bank statement parsing on synthetic text. No database."""

from __future__ import annotations

import json
import unittest
from datetime import UTC, date, datetime

from app.parsers.bank import BankFile, BankRow
from app.parsers.source_file import ImportFileError
from app.parsers.table_file import RejectedRow
from app.parsers.table_source import SourceLine

ABOVE = "SYNTHETIC BANK\nAccount Number : 900000000012\nAccount Holder : Synthetic Person\n\n"
HEADER = "Txn Date;Value Date;Narration;Chq No;Debit;Credit;Balance\n"


def parse(text: str) -> tuple[BankFile, list[BankRow | RejectedRow]]:
    source = BankFile((n, line) for n, line in enumerate(text.split("\n"), 1))
    return source, list(source.rows())


class BankTests(unittest.TestCase):
    def one(self, line: str, header: str = HEADER) -> BankRow | RejectedRow:
        return parse(ABOVE + header + line)[1][0]

    def fails(self, code: str, text: str) -> tuple[str, ...]:
        with self.assertRaises(ImportFileError) as caught:
            parse(text)
        self.assertEqual(caught.exception.code, code)
        return caught.exception.fields

    def test_every_field(self) -> None:
        header = ("Transaction Date;Value Date;Description;UTR No;Beneficiary Account;Beneficiary Name;"
                  "Withdrawal Amt.;Deposit Amt.;Closing Balance;Mode\n")
        line = "25/03/2026 10:15:30;26/03/2026;TO X;SYNB0000000012345;900000000099;Other Person;1,23,456.78;;10,00,000.00 Cr;NEFT"
        source, rows = parse(ABOVE + header + line)
        self.assertEqual(rows[0][:-2], (
            6, "900000000012", "Synthetic Person", datetime(2026, 3, 25, 4, 45, 30, tzinfo=UTC), True, date(2026, 3, 26),
            "TO X", "SYNB0000000012345", "900000000099", "Other Person", 12345678, None, 100000000, "NEFT", ()))
        self.assertEqual((json.loads(rows[0].source_values), rows[0].source_place), (line.split(";"), None))
        self.assertEqual(source.file_warnings, {"TIME_ZONE_ASSUMED": 1})

    def test_a_date_alone_is_marked_as_having_no_time(self) -> None:
        for text in ("02-Mar-2026", "2 March 2026", "2026-03-02", "2026-03-02 00:00:00"):
            row = self.one(f"{text};;x;;10;;")
            self.assertEqual(row[3:5], (datetime(2026, 3, 1, 18, 30, tzinfo=UTC), False), text)
        row = self.one("02-03-2026;10:15;x;10;;", "Date;Time;Particulars;Debit;Credit;Balance\n")
        self.assertEqual(row[3:5], (datetime(2026, 3, 2, 4, 45, tzinfo=UTC), True))
        for text in ("02/03/26", "31/02/2026", "Total"):
            self.assertEqual(self.one(f"{text};;x;;10;;")[1:3], ("INVALID_TIMESTAMP", "transaction_at"), text)
        self.assertEqual(self.one(";;x;;10;;")[1:3], ("MISSING_VALUE", "transaction_at"))
        self.assertEqual(self.one("02-Mar-2026;soon;x;;10;;").warnings, ("VALUE_DATE_INVALID",))  # type: ignore[union-attr]

    def test_amounts_are_whole_paise(self) -> None:
        for text, paise in (("1,23,456.78", 12345678), ("1,234,567.8", 123456780), ("500", 50000), ("0.07", 7), ("Rs. 5.00", 500),
                            ("\u20b9 1,000", 100000), ("INR 12.50 Dr", 1250), ("4.35(Dr)", 435), ("90071992547409.93", 9007199254740993)):
            with self.subTest(text):
                self.assertEqual(self.one(f"02-Mar-2026;;x;;{text};;").debit_paise, paise)  # type: ignore[union-attr]
        for text in ("1,2345", "12.345", "1e5", "-5", "5 Cr", "abc", "1,23", "1.2.3", "1" * 16):
            with self.subTest(text):
                self.assertEqual(self.one(f"02-Mar-2026;;x;;{text};;")[1:3], ("INVALID_AMOUNT", "debit_paise"))

    def test_exactly_one_of_debit_and_credit(self) -> None:
        self.assertEqual(self.one("02-Mar-2026;;x;;0.00;7;")[10:12], (None, 700))
        self.assertEqual(self.one("02-Mar-2026;;x;;-;7;")[10:12], (None, 700))
        self.assertEqual(self.one("02-Mar-2026;;Opening Balance;;;;7").reason, "NO_AMOUNT")  # type: ignore[union-attr]
        self.assertEqual(self.one("02-Mar-2026;;x;;5;7;").reason, "DEBIT_AND_CREDIT")  # type: ignore[union-attr]

    def test_one_amount_column_with_a_direction(self) -> None:
        header = "Date;Details;Amount;Dr/Cr;Balance\n"
        self.assertEqual(self.one("02-Mar-2026;x;5;DR;", header)[10:12], (500, None))
        self.assertEqual(self.one("02-Mar-2026;x;5;Credit;", header)[10:12], (None, 500))
        self.assertEqual(self.one("02-Mar-2026;x;5 Cr;;", header)[10:12], (None, 500))
        for line in ("02-Mar-2026;x;5;;", "02-Mar-2026;x;-5;;", "02-Mar-2026;x;5 Cr;Dr;", "02-Mar-2026;x;5;NEFT;"):
            self.assertEqual(self.one(line, header).reason, "AMOUNT_DIRECTION_UNKNOWN")  # type: ignore[union-attr]

    def test_balances_must_run_on(self) -> None:
        def warned(*lines: str) -> list[int]:
            _, rows = parse("Date;Details;Debit;Credit;Balance;Account No\n" + "\n".join(lines))
            return [n for n, row in enumerate(rows) if "BALANCE_MISMATCH" in getattr(row, "warnings", ())]

        up = ["01-Mar-2026;a;;100;100;900000000001", "02-Mar-2026;b;30;;70;900000000001",
              "03-Mar-2026;c;80;;10 Dr;900000000001", "04-Mar-2026;d;;20;10;900000000001"]
        self.assertEqual(warned(*up), [])
        self.assertEqual(warned(*reversed(up)), [], "newest first")
        self.assertEqual(warned(*up[:2], "03-Mar-2026;c;80;;5;900000000001"), [2])
        self.assertEqual(warned(up[0], up[1].replace(";70;", ";;"), *up[2:]), [], "a missing balance is bridged")
        other = [line.replace("0001", "0002").replace(";100;100;", ";50;550;").replace(";70;", ";520;") for line in up[:2]]
        self.assertEqual(warned(up[0], other[0], up[1], other[1]), [], "each account has its own balance")

    def test_account_and_holder(self) -> None:
        def account(above: str) -> tuple[object, ...]:
            source, rows = parse(above + "\n" + HEADER + "02-Mar-2026;;x;;10;;")
            return rows[0][1], source.file_warnings["ACCOUNT_NUMBER_NOT_FOUND"]

        self.assertEqual(account("A/C No,9000 0000 0012"), ("900000000012", 0))
        self.assertEqual(account("Account No : XXXXXXXX0012"), (None, 1))
        self.assertEqual(account("Account No : 900000000012\nAccount Number : 900000000013"), (None, 1))
        self.assertEqual(account("nothing"), (None, 1))

    def test_reference_and_channel_from_the_description(self) -> None:
        def found(text: str, cheque: str = "") -> tuple[object, ...]:
            row = self.one(f"02-Mar-2026;;{text};{cheque};10;;")
            return row[7], row[13]

        self.assertEqual(found("UPI/606112345678/SYNTHETIC/x@synbank"), ("606112345678", "UPI"))
        self.assertEqual(found("NEFT-SYNB52026030200-X"), (None, "NEFT"))
        self.assertEqual(found("NEFT-SYNB062345678901-X"), ("SYNB062345678901", "NEFT"))
        self.assertEqual(found("UPI/919000000001/606112345678"), ("606112345678", "UPI"))
        self.assertEqual(found("UPI/606112345678/606112345679"), (None, "UPI"))
        self.assertEqual(found("NEFT OR RTGS"), (None, None))
        self.assertEqual(found("CHQ PAID", "000123"), ("000123", "CHEQUE"))
        self.assertEqual(found("CASH", "000000"), (None, "CASH"))
        self.assertEqual(found("SUPIMA STORES"), (None, None))

    def test_columns(self) -> None:
        self.assertEqual(self.fails("MISSING_COLUMN", "Date;Narration;Debit;Balance"), ("credit_paise",))
        self.assertEqual(self.fails("MISSING_COLUMN", "Date;Narration;Balance"), ("debit_paise", "credit_paise"))
        self.assertEqual(self.fails("MISSING_COLUMN", "Narration;Debit;Credit;Balance"), ("transaction_at",))
        self.assertEqual(self.fails("AMBIGUOUS_COLUMN", "Date;Amount;Debit;Credit"), ("amount",))
        self.fails("HEADER_NOT_FOUND", "nothing here")
        source, rows = parse("Date;Chq No;Ref No;Debit;Credit;Remarks\n25/03/2026;12;R1;5;;x\n25/03/2026;13;;5;;x")
        self.assertEqual([row.reference for row in rows], ["R1", "13"])  # type: ignore[union-attr]
        self.assertEqual(source.file_warnings["COLUMN_NOT_RECOGNISED"], 1)

    def page(self, *lines: tuple[int, str]) -> list[BankRow | RejectedRow]:
        """Lines of a PDF; every text stands where its columns in the string stand."""
        def line(number: int, text: str) -> SourceLine:
            import re

            parts = list(re.finditer(r"\S+(?: \S+)*", text))
            return SourceLine(number, "p. 1", None, "  ".join(part[0] for part in parts), (), tuple(part.span() for part in parts))
        header = "Date         Narration                Debit     Credit    Balance"
        return list(BankFile([line(1, "Account No : 900000000012"), line(2, header), *(line(*item) for item in lines)]).rows())

    def test_columns_and_wrapped_text_on_a_page(self) -> None:
        rows = self.page(
            (4, "02-Mar-2026  UPI/606112345678/SYNTH              100.00    100.00"),
            (5, "             PERSON"),
            (7, "03-Mar-2026  CASH                    40.00              60.00"),
            (9, "             LOOSE"),
            (10, "04-Mar-2026  CASH                    10.00               50.00"),
            (12, "                        Page 1 of 1"),
            (13, "Date         Narration                Debit     Credit    Balance"))
        self.assertEqual([(row.source_row, row.source_place) for row in rows], [(n, "p. 1") for n in (4, 7, 9, 10, 12, 13)])
        first, second, loose, last, footer, header = rows
        self.assertEqual((first[6], first[10:13], first.warnings), ("UPI/606112345678/SYNTH PERSON", (None, 10000, 10000), ("WRAPPED_TEXT_JOINED",)))  # type: ignore[union-attr]
        self.assertEqual((second[10:13], second.warnings), ((4000, None, 6000), ()))  # type: ignore[union-attr]
        self.assertEqual((loose.reason, footer.reason, header.reason), ("TEXT_WITHOUT_ROW", "COLUMN_UNCLEAR", "HEADER_REPEATED"))  # type: ignore[union-attr]
        self.assertEqual(last.warnings, ("TEXT_MAY_BE_INCOMPLETE",))  # type: ignore[union-attr]


if __name__ == "__main__":
    unittest.main()
