"""Writes the demonstration dataset: two invented cases that are connected.

    .venv\\Scripts\\python.exe -m scripts.make_demo_data ..\\synthetic-data

Everything is invented. Numbers come from +91 90000 00xxx, IP addresses from the ranges
reserved for documentation. The same call always writes the same content.

``EXPECTED.json`` is counted here while the story is written, not by the application,
so that the application can be checked against it. It lies outside the case folders.
"""

from __future__ import annotations

import csv
import io
import json
import random
import sys
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import openpyxl
from fpdf import FPDF
from PIL import Image, ImageDraw, ImageFont

VICTIM, CALLER, PARTNER = "+919000000101", "+919000000201", "+919000000202"
MULE, HIDDEN = "+919000000301", "+919000000203"
SECOND_VICTIM = "+919000000102"
OTHERS = [f"+9190000009{n:02}" for n in range(1, 41)]
CALLER_IMEI, MULE_IMEI = "352099001761481", "356938035643809"
MULE_ACCOUNT, NEXT_ACCOUNT = "000111222333", "555444333222"
SHARED_IP = "203.0.113.45"
INCIDENT = date(2026, 3, 12)
CDR_HEADER = ("record_no", "calling_number", "called_number", "call_datetime", "duration_sec",
              "call_type", "imei", "imsi", "cell_id", "tower_location")
TOWERS = (("404-40-101-5001", "Chennai Central"), ("404-40-101-5002", "Chennai Egmore"),
          ("404-40-101-5003", "Tambaram"), ("404-40-102-6001", "Coimbatore Gandhipuram"))
Call = tuple[str, str, datetime, int]


def at(day: int, clock: str) -> datetime:
    return datetime.fromisoformat(f"2026-03-{day:02} {clock}")


def case_a_calls(dice: random.Random) -> list[Call]:
    """The calls of the caller's number, 1 to 20 March."""
    calls: list[Call] = []
    for day in range(1, 21):  # an ordinary day: a few calls between 9 and 20 o'clock
        if day == INCIDENT.day:
            continue
        for _ in range(dice.randint(3, 5)):
            other = dice.choice([*OTHERS[:12], PARTNER, PARTNER])
            start = at(day, f"{dice.randint(9, 19):02}:{dice.randint(0, 59):02}:07")
            pair = (CALLER, other) if dice.random() < 0.7 else (other, CALLER)
            calls.append((*pair, start, dice.randint(20, 400)))
    for day, clock in ((9, "01:12:00"), (10, "02:40:00"), (11, "03:05:00"), (12, "01:30:00"),
                       (13, "02:15:00")):  # at night, always the same partner
        calls.append((CALLER, PARTNER, at(day, clock), 240))
    for n in range(20):  # the day of the incident: many different people are called
        calls.append((CALLER, OTHERS[15 + n], at(12, f"{10 + n // 8:02}:{n % 8 * 7:02}:30"), 35))
    calls += [(CALLER, VICTIM, at(12, "14:02:00"), 610),
              (CALLER, VICTIM, at(12, "14:16:00"), 180),
              (CALLER, MULE, at(12, "14:25:00"), 45),
              (VICTIM, CALLER, at(12, "16:40:00"), 0)]
    return sorted(calls, key=lambda call: call[2])


def mule_calls(dice: random.Random) -> list[Call]:
    """The calls of the second number. Three calls are passed on within seconds."""
    calls: list[Call] = []
    for day in range(5, 16):
        for _ in range(2):
            calls.append((MULE, dice.choice(OTHERS[30:]),
                          at(day, f"{dice.randint(9, 19):02}:{dice.randint(0, 59):02}:11"),
                          dice.randint(20, 200)))
    for clock in ("21:00:10", "21:12:10", "21:30:10"):
        start = at(13, clock)
        calls.append((SECOND_VICTIM, MULE, start, 95))
        calls.append((MULE, HIDDEN, start + timedelta(seconds=4), 90))
    return sorted(calls, key=lambda call: call[2])


def cdr_rows(calls: list[Call], owner: str, imei: str, dice: random.Random) -> list[list[str]]:
    """The type is seen from the number that the report is about, as operators do."""
    rows = []
    for n, (calling, called, start, seconds) in enumerate(calls, 1):
        kind = "OUTGOING" if calling == owner else "INCOMING"
        cell, tower = dice.choice(TOWERS)
        rows.append([str(n), calling, called, f"{start:%Y-%m-%d %H:%M:%S}", str(seconds), kind,
                     imei, "404400000000001", cell, tower])
    return rows


def write_csv(path: Path, above: list[str], rows: list[list[str]]) -> None:
    text = io.StringIO()
    text.write("".join(line + "\n" for line in above))
    csv.writer(text, lineterminator="\n").writerows(rows)
    path.write_bytes(text.getvalue().encode())


def write_excel(path: Path, rows: list[list[str]]) -> None:
    book = openpyxl.Workbook()
    sheet = book.worksheets[0]
    sheet.title = "CDR"
    for row in rows:
        sheet.append(row)
    book.properties.created = book.properties.modified = datetime(2026, 3, 25)
    book.save(path)


def write_form(path: Path, lines: list[str]) -> None:
    page = FPDF()
    page.set_creation_date(datetime(2026, 3, 25, tzinfo=UTC))
    page.add_page()
    page.set_font("Helvetica", size=11)
    for line in lines:
        page.cell(0, 9, line, new_x="LMARGIN", new_y="NEXT")
    page.output(str(path))


def bank_rows() -> list[list[str]]:
    header = ["Account Number", "Account Holder", "Transaction Date", "Narration", "Reference No",
              "Counterparty Account", "Counterparty Name", "Debit", "Credit", "Balance"]
    story = (  # clock, narration, reference, account, name, debit, credit
        ("2026-03-10 11:05:00", "POS GROCERY", "SYNREF0001", "", "Synthetic Store", 842, 0),
        ("2026-03-12 14:20:00", "UPI/9000000101@synbank", "SYNREF0002", "999888777666",
         "Synthetic Victim", 0, 50_000),
        ("2026-03-12 14:31:00", "IMPS OUT", "SYNREF0003", NEXT_ACCOUNT, "Synthetic Receiver",
         30_000, 0),
        ("2026-03-12 14:45:00", "ATM CASH", "SYNREF0004", "", "", 18_000, 0),
        ("2026-03-14 09:30:00", "MOBILE RECHARGE", "SYNREF0005", "", "Synthetic Telecom", 299, 0))
    balance, rows = 5_000, [header]
    for moment, text, reference, account, name, debit, credit in story:
        balance += credit - debit
        rows.append([MULE_ACCOUNT, "Synthetic Account Holder", moment, text, reference, account,
                     name, f"{debit:,}.00" if debit else "", f"{credit:,}.00" if credit else "",
                     f"{balance:,}.00"])
    return rows


def write_scan(path: Path) -> None:
    """The receiver's statement as a slightly turned picture, as from an office scanner."""
    rows = (("Date", "Narration", "Reference", "Debit", "Credit", "Balance"),
            ("12/03/2026", "IMPS IN", "SYNREF0003", "", "30,000.00", "31,200.00"),
            ("12/03/2026", "ATM CASH", "SYNREF2001", "20,000.00", "", "11,200.00"),
            ("13/03/2026", "ATM CASH", "SYNREF2002", "10,000.00", "", "1,200.00"))
    page = Image.new("RGB", (1654, 2339), "white")
    draw, font = ImageDraw.Draw(page), ImageFont.truetype("arial.ttf", 28)
    draw.text((100, 90), "SYNTHETIC DATA - NOT A REAL RECORD", font=font, fill=(25, 25, 25))
    draw.text((100, 150), f"Account Number: {NEXT_ACCOUNT}", font=font, fill=(25, 25, 25))
    for n, row in enumerate(rows):
        for x, text in zip((100, 330, 640, 860, 1090, 1340), row, strict=True):
            draw.text((x, 260 + n * 60), text, font=font, fill=(25, 25, 25))
    moment = datetime(2026, 3, 25).timetuple()
    page.rotate(0.5, fillcolor="white").save(path, "PDF", resolution=200, creationDate=moment,
                                             modDate=moment)


def main(target: Path) -> dict[str, object]:
    dice = random.Random(20260312)
    a, b = target / "CASE_A", target / "CASE_B"
    for folder in (a, b):
        folder.mkdir(parents=True, exist_ok=True)

    calls, second = case_a_calls(dice), mule_calls(dice)
    rows = cdr_rows(calls, CALLER, CALLER_IMEI, dice)
    # Two lines that cannot be used: they must be reported, never dropped silently.
    broken = [["901", CALLER, "12", "2026-13-45 10:00:00", "60", "OUTGOING", CALLER_IMEI, "", "", ""],
              ["902", CALLER, OTHERS[0], "2026-03-08 10:00:00", "minus five", "OUTGOING",
               CALLER_IMEI, "", "", ""]]
    write_csv(a / "SYN_A_CDR_caller.csv",
              ["SYNTHETIC DATA - NOT A REAL RECORD", "Report for: 9000000201",
               "Period: 01/03/2026 to 20/03/2026, IST"], [list(CDR_HEADER), *rows, *broken])
    write_excel(a / "SYN_A_CDR_account_holder.xlsx",
                [list(CDR_HEADER), *cdr_rows(second, MULE, MULE_IMEI, dice)])
    write_csv(a / "SYN_A_BANK_statement.csv", [], bank_rows())
    sessions = [["MSISDN", "Private IP", "Public IP", "Public Port", "Destination IP",
                 "Destination Port", "Start Time", "End Time", "Upload Bytes", "Download Bytes",
                 "IMEI"]]
    for n, (number, imei, clock) in enumerate(((CALLER, CALLER_IMEI, "13:55:00"),
                                               (MULE, MULE_IMEI, "14:28:00"),
                                               (CALLER, CALLER_IMEI, "18:10:00"))):
        start = at(12, clock)
        sessions.append([number, f"10.0.0.{n + 5}", SHARED_IP if n < 2 else "203.0.113.80",
                         str(40_000 + n), "198.51.100.9", "443", f"{start:%Y-%m-%d %H:%M:%S}",
                         f"{start + timedelta(minutes=12):%Y-%m-%d %H:%M:%S}", "20480", "734003",
                         imei])
    write_csv(a / "SYN_A_IPDR_sessions.csv", [], sessions)
    write_form(a / "SYN_A_CAF_caller.pdf", [
        "Customer Application Form (SYNTHETIC)", "Mobile Number: 9000000201",
        "Subscriber Name: Synthetic Caller", "Father Name: Synthetic Parent",
        "Date of Birth: 15-Jan-1990", "Address: 12 Example Street Chennai 600001",
        "ID Type: VOTER ID", "ID Number: SYN0000001", "SIM Number: 8991000000000000001",
        f"IMEI: {CALLER_IMEI}", "Activation Date: 02-Feb-2026", "Operator: Synthetic Telecom",
        "Circle: Tamil Nadu"])
    write_scan(a / "SYN_A_BANK_receiver_scan.pdf")

    # The other case: another victim, the same caller, the same device and account.
    other: list[Call] = [
        (CALLER, SECOND_VICTIM, at(17, "11:00:00"), 420),
        (CALLER, SECOND_VICTIM, at(17, "11:20:00"), 60),
        (SECOND_VICTIM, "+919000000950", at(17, "12:00:00"), 80),
        (SECOND_VICTIM, "+919000000951", at(18, "10:00:00"), 30)]
    write_csv(b / "SYN_B_CDR_victim.csv", ["SYNTHETIC DATA - NOT A REAL RECORD", "IST"],
              [list(CDR_HEADER), *cdr_rows(other, SECOND_VICTIM, CALLER_IMEI, dice)])
    write_csv(b / "SYN_B_BANK_statement.csv", [], [
        bank_rows()[0],
        ["777666555444", "Synthetic Victim Two", "2026-03-17 11:25:00", "NEFT OUT", "SYNREF1001",
         MULE_ACCOUNT, "Synthetic Account Holder", "25,000.00", "", "3,000.00"]])

    mine = [call for call in [*calls, *second] if CALLER in call[:2]]
    contacts = Counter(called if calling == CALLER else calling for calling, called, *_ in mine)
    expected: dict[str, object] = {
        "note": "Counted by scripts/make_demo_data.py while writing the files, not by the app.",
        "case_a": {
            "incident_date": INCIDENT.isoformat(),
            "files": {"SYN_A_CDR_caller.csv": [len(calls), 2],
                      "SYN_A_CDR_account_holder.xlsx": [len(second), 0],
                      "SYN_A_BANK_statement.csv": [5, 0], "SYN_A_IPDR_sessions.csv": [3, 0],
                      "SYN_A_CAF_caller.pdf": [1, 0]},
            "caller": {"number": CALLER, "calls": len(mine), "contacts": len(contacts),
                       "outgoing": sum(call[0] == CALLER for call in mine),
                       "top_contact": contacts.most_common(1)[0]},
            "calls_with_victim": sum(VICTIM in call[:2] for call in mine),
            "calls_on_incident_day": sum(call[2].date() == INCIDENT for call in mine),
            "leads": {"NIGHT_ACTIVITY": [CALLER, PARTNER], "ACTIVITY_SPIKE": [CALLER],
                      "CALL_FORWARDING": [MULE], "RAPID_CREDIT_DEBIT": [MULE_ACCOUNT],
                      "ROUND_AMOUNTS": [MULE_ACCOUNT], "SHARED_IP": [SHARED_IP]},
            "links_with_case_b": {"PHONE": [SECOND_VICTIM, CALLER], "IMEI": [CALLER_IMEI],
                                  "BANK_ACCOUNT": [MULE_ACCOUNT]}},
        "scan": {"file": "SYN_A_BANK_receiver_scan.pdf", "account": NEXT_ACCOUNT,
                 "rows": 3, "credit_paise": 3_000_000, "debit_paise": 3_000_000},
        "case_b": {"files": {"SYN_B_CDR_victim.csv": [4, 0], "SYN_B_BANK_statement.csv": [1, 0]}},
    }
    (target / "EXPECTED.json").write_text(
        json.dumps(expected, indent=1) + "\n", encoding="utf-8", newline="\n")
    return expected


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python -m scripts.make_demo_data <folder>")
    main(Path(sys.argv[1]))
    print("The demonstration data was written.")
