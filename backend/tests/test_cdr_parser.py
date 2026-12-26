"""CDR parsing on synthetic text. No database."""

from __future__ import annotations

import csv
import hashlib
import json
import tempfile
import tracemalloc
import unittest
from datetime import UTC, datetime
from pathlib import Path

from app.parsers.cdr import CdrFile, CdrRow, RejectedRow
from app.parsers.source_file import MAX_LINE_CHARACTERS, ImportFileError, check_file, read_lines

BENCHMARK = Path(__file__).resolve().parents[2] / "docs/planning/benchmark/SYN_CDR_A.csv"
HEADER = "calling_number,called_number,call_datetime,duration_sec,call_type,imei,imsi,cell_id,tower_location"
ROW = "+919000000001,+919000000002,2026-03-02 09:10:00,120,Voice-OUT,350000000000001,404000000000001,1001,SYN-TOWER"


def parse(text: str) -> tuple[CdrFile, list[CdrRow], list[RejectedRow]]:
    source = CdrFile((n, line) for n, line in enumerate(text.split("\n"), 1))
    rows = list(source.rows())
    return (source, [r for r in rows if isinstance(r, CdrRow)],
            [r for r in rows if isinstance(r, RejectedRow)])


def changed(**values: str) -> str:
    cells = dict(zip(HEADER.split(","), ROW.split(","), strict=True)) | values
    return ",".join(cells.values())


class ParserTests(unittest.TestCase):
    def one(self, **values: str) -> CdrRow | RejectedRow:
        _, rows, rejects = parse(f"IST\n{HEADER}\n{changed(**values)}")
        return (rows + rejects)[0]  # type: ignore[operator]

    def fails(self, code: str, text: str) -> tuple[str, ...]:
        with self.assertRaises(ImportFileError) as caught:
            parse(text)
        self.assertEqual(caught.exception.code, code)
        return caught.exception.fields

    def test_every_field_of_the_benchmark_equals_an_independent_reading(self) -> None:
        source, rows, rejects = parse(BENCHMARK.read_text(encoding="utf-8").rstrip("\n"))
        lines = BENCHMARK.read_text(encoding="utf-8").splitlines()
        expected = list(csv.DictReader(lines[2:]))
        self.assertEqual((source.header_row, len(rows), rejects, dict(source.file_warnings)), (3, 16, [], {}))
        for number, (row, want) in enumerate(zip(rows, expected, strict=True), 4):
            self.assertEqual(row.source_row, number)
            self.assertEqual(json.loads(row.source_values), list(want.values()))
            local = datetime.fromisoformat(want["call_datetime"] + "+05:30")
            self.assertEqual(row[1:-3], (
                want["calling_number"], want["called_number"], local, int(want["duration_sec"]),
                want["call_type"].upper().replace("-", "_"), want["imei"], want["imsi"], want["cell_id"],
                want["tower_location"]))
            self.assertEqual((row.warnings, row.source_place), ((), None))

    def test_column_names_order_and_delimiter_may_differ(self) -> None:
        for header in ("Tower Location;Duration(Sec);A Party No.;B PARTY NO;Call Date;Call Time;Remarks",
                       "TowerLocation|DurationSec|CallingNumber|CalledNumber|Call-Date|Call_Time|Remarks",
                       '"Tower"\t"Call Duration (Seconds)"\t"Caller"\t"B Number"\t"Date"\t"Time"\t"Remarks"'):
            delimiter = next(d for d in ";|\t" if d in header)
            row = delimiter.join(("SYN, NORTH", "7", "9000000001", "09000000002", "02-03-2026", "09:10:05", "x"))
            with self.subTest(header):
                source, rows, _ = parse(f"{header}\n{row}")
                self.assertEqual(rows[0][1:5], ("+919000000001", "+919000000002", datetime(2026, 3, 2, 3, 40, 5, tzinfo=UTC), 7))
                self.assertEqual((rows[0].tower_location, rows[0].call_type), ("SYN, NORTH", None))
                self.assertEqual(source.file_warnings["COLUMN_NOT_RECOGNISED"], 1)
                self.assertEqual(source.file_warnings["OPTIONAL_COLUMN_MISSING"], 4)

    def test_missing_or_unclear_columns_stop_the_import(self) -> None:
        without = lambda name: ",".join(c for c in HEADER.split(",") if c != name)  # noqa: E731
        for name in ("calling_number", "called_number", "call_datetime", "duration_sec"):
            field = {"duration_sec": "duration_seconds"}.get(name, name)
            with self.subTest(name):
                self.assertEqual(self.fails("MISSING_COLUMN", without(name)), (field,))
        self.assertEqual(self.fails("MISSING_COLUMN", HEADER.replace("call_datetime", "call_date")), ("call_time",))
        # A duration in minutes must not be read as seconds.
        self.assertEqual(self.fails("MISSING_COLUMN", HEADER.replace("duration_sec", "duration_min")), ("duration_seconds",))
        self.assertEqual(self.fails("AMBIGUOUS_COLUMN", HEADER + ",A Party"), ("calling_number",))
        self.assertEqual(self.fails("AMBIGUOUS_COLUMN", HEADER + ",Call Date"), ("call_datetime",))
        for text in ("", "\n\n", ROW, "a,b,c\n1,2,3", "x\n" * 50 + HEADER):
            with self.subTest(text[:20]):
                self.fails("HEADER_NOT_FOUND", text)
        self.assertEqual(parse("x\n" * 49 + HEADER)[0].header_row, 50)

    def test_an_optional_column_that_appears_twice_is_not_used(self) -> None:
        source, rows, _ = parse(f"{HEADER},First CGI\n{ROW},2002")
        self.assertEqual((rows[0].cell_id, source.file_warnings["COLUMN_AMBIGUOUS"]), (None, 1))

    def test_timestamps_become_utc(self) -> None:
        expected = datetime(2026, 3, 2, 15, 40, 7, tzinfo=UTC)
        for text in ("2026-03-02 21:10:07", "2026-03-02T21:10:07", "02-03-2026 21:10:07", "02/03/2026  21:10:07",
                     "2.3.2026 21:10:07", "02-MAR-2026 21:10:07", "02-Oct-2026 21:10:07", "02/03/2026 09:10:07 PM",
                     "2026-03-02T15:40:07Z", "2026-03-02 21:10:07+05:30", "2026-03-02 10:40:07-0500"):
            with self.subTest(text):
                row = self.one(call_datetime=text)
                self.assertEqual(row.started_at, expected.replace(month=10) if "Oct" in text else expected)  # type: ignore[union-attr]
        self.assertEqual(self.one(call_datetime="2026-03-02 12:05:00 AM").started_at, datetime(2026, 3, 1, 18, 35, tzinfo=UTC))  # type: ignore[union-attr]
        self.assertEqual(self.one(call_datetime="2026-03-02 21:10").warnings, ("TIME_WITHOUT_SECONDS",))  # type: ignore[union-attr]

    def test_invalid_timestamps_are_rejected(self) -> None:
        for text in ("2026-02-30 10:00:00", "2026-03-02 24:00:00", "2026-03-02 10:60:00", "2026-03-02", "10:00:00",
                     "02-03-26 10:00:00", "46083.5", "0026-03-02 10:00:00", "02-XXX-2026 10:00:00", "2026-03-02 13:00 PM",
                     "2026-03-02 10:00:00 +05:99", "2026-03-02 10:00:00+99:00", "9999-12-31 10:00:00", "02/03-2026 10:00:00",
                     "\u0be8\u0be6\u0be8\u0bec-03-02 10:00:00"):
            with self.subTest(text):
                self.assertEqual(self.one(call_datetime=text)[1:3], ("INVALID_TIMESTAMP", "call_datetime"))

    def test_day_and_month_order_is_never_guessed_against_evidence(self) -> None:
        def file(*dates: str) -> str:
            return "\n".join(["IST", HEADER, *(changed(call_datetime=f"{d} 10:00:00") for d in dates)])

        self.fails("DATE_ORDER_UNCLEAR", file("03/04/2026", "03/25/2026"))
        self.assertEqual(parse(file("03/04/2026", "05/04/2026"))[0].file_warnings, {"DATE_ORDER_ASSUMED": 2})
        self.assertEqual(parse(file("03/04/2026", "25/04/2026"))[0].file_warnings, {})
        mixed, rows, rejects = parse(file("03/04/2026", "25/04/2026", "03/25/2026"))
        self.assertEqual((mixed.file_warnings, len(rows), rejects[0].reason), ({"DATE_ORDER_MIXED": 1}, 2, "INVALID_TIMESTAMP"))

    def test_time_zone(self) -> None:
        zone = lambda above, time="2026-03-02 09:10:00": parse(  # noqa: E731
            f"{above}\n{HEADER}\n{changed(call_datetime=time)}")[0].file_warnings["TIME_ZONE_ASSUMED"]
        self.assertEqual([zone("Period IST"), zone("Times in GMT+05:30"), zone("nothing"), zone("DISTRICT x")], [0, 0, 1, 1])
        self.assertEqual(zone("nothing", "2026-03-02 09:10:00+05:30"), 0)
        for above in ("All times UTC", "GMT", "GMT+4"):
            self.fails("TIME_ZONE_NOT_SUPPORTED", f"{above}\n{HEADER}\n{ROW}")

    def test_phone_numbers_are_normalised_but_never_repaired(self) -> None:
        for text, number in (("9000000001", "+919000000001"), ("0091 90000-00001", "+919000000001"), ("121", "121"),
                             ("+14155550100", "+14155550100")):
            with self.subTest(text):
                row = self.one(calling_number=text)
                self.assertEqual(row.calling_number, number)  # type: ignore[union-attr]
                self.assertEqual(json.loads(row.source_values)[0], text)
        for text in ("9.19E+11", "919000000001.0", "90000XXXXX", "12", "9" * 16, "AD-SYNBNK", "=1+1"):
            with self.subTest(text):
                self.assertEqual(self.one(called_number=text)[1:3], ("INVALID_PHONE_NUMBER", "called_number"))
        self.assertEqual(self.one(calling_number=" ")[1:3], ("MISSING_VALUE", "calling_number"))

    def test_durations(self) -> None:
        for text, seconds in (("0", 0), ("0075", 75), ("00:01:15", 75), ("90000", 90000)):
            self.assertEqual(self.one(duration_sec=text).duration_seconds, seconds)  # type: ignore[union-attr]
        self.assertEqual(self.one(duration_sec="90000").warnings, ("DURATION_OVER_24_HOURS",))  # type: ignore[union-attr]
        for text in ("-5", "12.5", "1e3", "01:15", "abc", "00:75:00", "9999999999"):
            with self.subTest(text):
                self.assertEqual(self.one(duration_sec=text)[1:3], ("INVALID_DURATION", "duration_seconds"))
        self.assertEqual(self.one(duration_sec="").reason, "MISSING_VALUE")  # type: ignore[union-attr]
        self.assertIsNone(self.one(duration_sec="", call_type="SMS-OUT").duration_seconds)  # type: ignore[union-attr]
        source, _, _ = parse(HEADER.replace("duration_sec", "Duration") + "\n" + ROW)
        self.assertEqual(source.file_warnings["DURATION_UNIT_ASSUMED"], 1)

    def test_doubtful_optional_values_are_left_empty_with_a_warning(self) -> None:
        row = self.one(call_type="CFW", imei="3.5E+14", imsi="12", cell_id="x" * 101)
        self.assertEqual((row.call_type, row.imei, row.imsi, row.cell_id), (None,) * 4)  # type: ignore[union-attr]
        self.assertEqual(row.warnings, ("CALL_TYPE_UNKNOWN", "IMEI_INVALID", "IMSI_INVALID", "CELL_ID_TOO_LONG"))  # type: ignore[union-attr]
        self.assertEqual(json.loads(row.source_values)[4:6], ["CFW", "3.5E+14"])

    def test_malformed_rows_never_hide_their_neighbours(self) -> None:
        good = [changed(duration_sec=str(n)) for n in range(3)]
        text = "\n".join([HEADER, good[0], '"+919000000001,' + ROW, ROW + ",extra", "Total: 5", "", ",,,,,,,,",
                          good[1], "a\0b," + ROW, good[2] + ",,", ""])
        source, rows, rejects = parse(text)
        self.assertEqual([r.source_row for r in rows], [2, 8, 10])
        self.assertEqual([(r.source_row, r.reason) for r in rejects], [
            (3, "MALFORMED_ROW"), (4, "WRONG_COLUMN_COUNT"), (5, "WRONG_COLUMN_COUNT"), (9, "INVALID_CHARACTER")])
        self.assertEqual(source.file_warnings["EMPTY_LINE"], 3)
        self.assertTrue(all("\\u0000" not in r.source_values for r in rejects))

    def test_only_rows_identical_in_every_cell_are_duplicates(self) -> None:
        header, other = HEADER + ",Record Ref", changed(duration_sec="121")
        text = "\n".join([header, ROW + ",1", other + ",1", ROW + ",1", ROW + ",2", ROW + ",1"])
        _, rows, rejects = parse(text)
        self.assertEqual([r.source_row for r in rows], [2, 3, 5], "row 5 differs in an unrecognised column")
        self.assertEqual([(r.source_row, r.reason, r.duplicate_of) for r in rejects], [(4, "DUPLICATE_ROW", 2), (6, "DUPLICATE_ROW", 2)])


class SourceFileTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "SYN.csv"

    def write(self, content: bytes) -> str:
        self.path.write_bytes(content)
        return hashlib.sha256(content).hexdigest()

    def test_encodings_and_line_endings(self) -> None:
        text = f"{HEADER}\r\n{changed(tower_location='கோபுரம்')}\r\n"
        for name, used in (("utf-8", "utf-8-sig"), ("utf-8-sig", "utf-8-sig"), ("utf-16", "utf-16")):
            with self.subTest(name):
                digest = self.write(text.encode(name))
                encoding = check_file(self.path, digest)
                self.assertEqual(encoding, used)
                rows = list(CdrFile(read_lines(self.path, encoding, digest)).rows())
                self.assertEqual((rows[0].source_row, rows[0].tower_location), (2, "கோபுரம்"))  # type: ignore[union-attr]
        # The first bad byte may come after any amount of good text.
        digest = self.write(b"x" * 1_200_000 + "é".encode("cp1252"))
        self.assertEqual(check_file(self.path, digest), "cp1252")
        digest = self.write(b"\xe9 \x81\n")
        with self.assertRaisesRegex(ImportFileError, "ENCODING_NOT_SUPPORTED"):
            list(read_lines(self.path, check_file(self.path, digest), digest))

    def test_other_bytes_than_the_registered_ones_are_refused(self) -> None:
        digest = self.write(b"a\nb\n")
        self.assertEqual(list(read_lines(self.path, "utf-8-sig", digest)), [(1, "a"), (2, "b")])
        self.write(b"a\nc\n")
        with self.assertRaisesRegex(ImportFileError, "EVIDENCE_CHANGED"):
            check_file(self.path, digest)
        lines = read_lines(self.path, "utf-8-sig", digest)
        self.assertEqual([next(lines), next(lines)], [(1, "a"), (2, "c")])
        with self.assertRaisesRegex(ImportFileError, "EVIDENCE_CHANGED"):
            next(lines)

    def test_a_huge_line_is_dropped_in_constant_memory(self) -> None:
        digest = self.write(b"first\n" + b"x" * 30_000_000 + b"\nlast")
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        self.assertEqual(list(read_lines(self.path, "utf-8-sig", digest)), [(1, "first"), (2, None), (3, "last")])
        self.assertLess(tracemalloc.get_traced_memory()[1], 5_000_000)
        exact = "y" * MAX_LINE_CHARACTERS
        digest = self.write(exact.encode())
        self.assertEqual(list(read_lines(self.path, "utf-8-sig", digest)), [(1, exact)])


if __name__ == "__main__":
    unittest.main()
