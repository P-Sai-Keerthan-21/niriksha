"""IPDR parsing on synthetic text. No database."""

from __future__ import annotations

import json
import unittest
from datetime import UTC, datetime

from app.parsers.ipdr import IpdrFile, IpdrRow
from app.parsers.source_file import ImportFileError
from app.parsers.table_file import RejectedRow
from app.parsers.table_source import SourceLine

HEADER = ("MSISDN,Private IP,Public IP,Public Port,Destination IP,Destination Port,Start Time,End Time,"
          "Upload Bytes,Download Bytes,IMEI,IMSI,Cell ID")
VALUES = {
    "MSISDN": "9000000001", "Private IP": "10.0.0.1", "Public IP": "203.0.113.7", "Public Port": "40000",
    "Destination IP": "198.51.100.9", "Destination Port": "443", "Start Time": "02/03/2026 09:10:00",
    "End Time": "02/03/2026 09:20:00", "Upload Bytes": "100", "Download Bytes": "2000",
    "IMEI": "350000000000001", "IMSI": "404000000000001", "Cell ID": "1001"}


def parse(text: str) -> tuple[IpdrFile, list[IpdrRow | RejectedRow]]:
    source = IpdrFile((n, line) for n, line in enumerate(text.split("\n"), 1))
    return source, list(source.rows())


def table(*rows: dict[str, str]) -> str:
    return "\n".join([",".join(rows[0]), *(",".join(row.values()) for row in rows)])


class IpdrTests(unittest.TestCase):
    def one(self, **values: str) -> IpdrRow | RejectedRow:
        changes = {name.replace("_", " "): value for name, value in values.items()}
        self.assertLessEqual(changes.keys(), VALUES.keys())
        return parse("IST\n" + table(VALUES | changes))[1][0]

    def fails(self, code: str, text: str) -> tuple[str, ...]:
        with self.assertRaises(ImportFileError) as caught:
            parse(text)
        self.assertEqual(caught.exception.code, code)
        return caught.exception.fields

    def test_every_field(self) -> None:
        source, rows = parse("Period IST\n" + table(VALUES) + "\n\n")
        self.assertEqual(rows[0][:-2], (
            3, "+919000000001", "10.0.0.1", "203.0.113.7", 40000, "198.51.100.9", 443,
            datetime(2026, 3, 2, 3, 40, tzinfo=UTC), datetime(2026, 3, 2, 3, 50, tzinfo=UTC), 100, 2000,
            "350000000000001", "404000000000001", "1001", ()))
        self.assertEqual(json.loads(rows[0].source_values), list(VALUES.values()))
        self.assertEqual(source.file_warnings, {"EMPTY_LINE": 2, "DATE_ORDER_ASSUMED": 2})

    def test_addresses_are_normalised_or_the_row_is_rejected(self) -> None:
        row = self.one(Destination_IP="2001:DB8:0:0::1", Private_IP="")
        self.assertEqual((row.destination_ip, row.private_ip), ("2001:db8::1", None))  # type: ignore[union-attr]
        for text in ("10.0.0.256", "10.0.0", "203.0.113.7:443", "010.0.0.1", "x", "fe80::1%eth0", "1"):
            with self.subTest(text):
                self.assertEqual(self.one(Destination_IP=text)[1:3], ("INVALID_IP_ADDRESS", "destination_ip"))

    def test_a_start_time_and_an_own_address_are_needed(self) -> None:
        self.assertEqual(self.one(Private_IP="-", Public_IP="NA")[1:3], ("MISSING_VALUE", "public_ip"))
        self.assertEqual(self.one(Private_IP="0.0.0.0").warnings, ("IP_ADDRESS_UNSPECIFIED",))
        self.assertEqual(self.one(Start_Time="")[1:3], ("MISSING_VALUE", "started_at"))
        self.assertEqual(self.one(Start_Time="02/03/2026")[1:3], ("INVALID_TIMESTAMP", "started_at"))
        self.assertEqual(self.fails("MISSING_COLUMN", "MSISDN,Destination IP,IMEI"), ("started_at", "public_ip"))
        self.fails("AMBIGUOUS_COLUMN", "Private IP,Private IP,Start Time,IMEI,IMSI")
        self.fails("TIME_ZONE_NOT_SUPPORTED", "Times in UTC\n" + HEADER)

    def test_doubtful_optional_values_are_left_empty(self) -> None:
        row = self.one(MSISDN="90000XXXXX", Public_Port="70000", Destination_Port="x", End_Time="soon",
                       Upload_Bytes="1.5", Download_Bytes="-1", IMEI="1", IMSI="2", Cell_ID="x" * 101)
        self.assertEqual(row.warnings, (  # type: ignore[union-attr]
            "SUBSCRIBER_INVALID", "PORT_INVALID", "PORT_INVALID", "END_TIME_INVALID", "BYTES_INVALID",
            "BYTES_INVALID", "IMEI_INVALID", "IMSI_INVALID", "CELL_ID_TOO_LONG"))
        self.assertEqual([value for value in row[1:14] if value is not None],
                         ["10.0.0.1", "203.0.113.7", "198.51.100.9", datetime(2026, 3, 2, 3, 40, tzinfo=UTC)])
        early = self.one(End_Time="02/03/2026 09:00:00")
        self.assertEqual((early.ended_at, early.warnings), (None, ("END_BEFORE_START",)))  # type: ignore[union-attr]

    def test_date_and_time_in_two_columns(self) -> None:
        _, rows = parse("Start Date,Start Time,End Date,End Time,Public IP\n"
                        "02 Mar 2026,09:10:00,02 Mar 2026,09:11:00,203.0.113.7")
        self.assertEqual(rows[0][7:9], (datetime(2026, 3, 2, 3, 40, tzinfo=UTC), datetime(2026, 3, 2, 3, 41, tzinfo=UTC)))
        source, rows = parse("Date,Start Time,End Time,Public IP\n2026-03-02,09:10:00,09:11:00,203.0.113.7")
        self.assertIsNone(rows[0].ended_at)  # type: ignore[union-attr]
        self.assertEqual(source.file_warnings["END_TIME_WITHOUT_DATE"], 1)

    def test_a_source_address_is_private_or_public_by_its_range(self) -> None:
        text = ("Source IP,Source Port,Destination IP,Start Time\n10.1.1.1,5,198.51.100.9,2026-03-02 09:10:00\n"
                "203.0.113.9,6,198.51.100.9,2026-03-02 09:10:00\n100.64.0.1,7,198.51.100.9,2026-03-02 09:10:00")
        source, rows = parse(text)
        self.assertEqual([row[2:5] for row in rows], [
            ("10.1.1.1", None, None), (None, "203.0.113.9", 6), ("100.64.0.1", None, None)])
        self.assertEqual(rows[0].warnings, ("SOURCE_PORT_NOT_USED",))  # type: ignore[union-attr]

    def test_a_volume_without_a_unit_is_not_taken_as_bytes(self) -> None:
        source, rows = parse("Public IP,Start Time,Uplink Volume,Upload KB\n203.0.113.7,2026-03-02 09:10:00,5,6")
        self.assertIsNone(rows[0].upload_bytes)  # type: ignore[union-attr]
        self.assertEqual((source.file_warnings["VOLUME_UNIT_NOT_STATED"], source.file_warnings["COLUMN_NOT_RECOGNISED"]), (1, 1))

    def test_duplicates_and_damaged_rows(self) -> None:
        text = table(VALUES)
        _, rows = parse(f"{text}\n{text.splitlines()[1]}\nTotal,1\n" + '"' + text.splitlines()[1])
        self.assertEqual([getattr(row, "reason", None) for row in rows], [None, "DUPLICATE_ROW", "WRONG_COLUMN_COUNT", "MALFORMED_ROW"])
        self.assertEqual(rows[1].duplicate_of, 2)  # type: ignore[union-attr]

    def test_rows_of_a_sheet_keep_its_name(self) -> None:
        lines = [SourceLine(n, "Sheet 7", line.split(","), None) for n, line in enumerate(table(VALUES).splitlines(), 1)]
        self.assertEqual([row.source_place for row in IpdrFile(lines).rows()], ["Sheet 7"])


if __name__ == "__main__":
    unittest.main()
