"""Profile, timeline, links between cases, leads, next steps and summary, over HTTP.

Every expected number was counted by hand from the few lines below. Synthetic data only.
"""

from __future__ import annotations

import unittest
from uuid import uuid4

from app.investigation.analysis_text import rupees

from tests import test_auth_integration as base
from tests.test_cdr_import_integration import ImportTests, cdr
from tests.test_query_integration import A, B, C, call

setUpModule = base.setUpModule

D = "+919000000004"
IMEI = "352099001761481"
CAF = f"""Mobile Number,Subscriber Name,Father Name,Date of Birth,Address,ID Type,ID Number,SIM Number,IMEI,Activation Date,Operator,Circle
{A},Synthetic Person One,Synthetic Father,1990-01-15,"12, Test Street, Chennai",VOTER ID,TEST0001,8991000000000000001,{IMEI},2025-11-01,Test Telecom,Tamil Nadu
"""
BANK = """Account Number,Account Holder,Transaction Date,Narration,Reference No,Counterparty Account,Counterparty Name,Debit,Credit,Balance
000111222333,Synthetic Person One,2026-03-02 10:00:00,UPI/9000000002@test,REF1,999888777666,Synthetic Shop,,"50,000.00","60,000.00"
000111222333,Synthetic Person One,2026-03-02 10:20:00,NEFT OUT,REF2,555444333222,Synthetic Person Two,"30,000.00",,"30,000.00"
000111222333,Synthetic Person One,2026-03-02 10:40:00,NEFT OUT,REF3,555444333222,Synthetic Person Two,"15,000.00",,"15,000.00"
000111222333,Synthetic Person One,2026-03-05 09:00:00,GROCERY,REF4,,,"512.50",,"14,487.50"
"""
IPDR = f"""MSISDN,Private IP,Public IP,Public Port,Destination IP,Destination Port,Start Time,End Time,Upload Bytes,Download Bytes,IMEI
{A},10.0.0.5,203.0.113.7,40001,198.51.100.9,443,2026-03-02 11:00:00,2026-03-02 11:10:00,100,2000,{IMEI}
{B},10.0.0.6,203.0.113.7,40002,198.51.100.9,443,2026-03-02 12:00:00,2026-03-02 12:10:00,50,1000,
"""


class AnalysisTests(ImportTests):
    def calls_file(self) -> None:
        self.import_file("calls.csv", cdr(
            call(A, B, "2026-03-02 09:50:00"), call(B, A, "2026-03-02 10:05:00"), call(A, C, "2026-03-02 23:30:00"),
            call(A, C, "2026-03-03 00:15:00"), call(A, C, "2026-03-03 04:59:59"), call(A, "121", "2026-03-04 23:10:00")))

    def post(self, path: str, code: int = 200, session: dict[str, str] | None = None, **body: object):  # type: ignore[no-untyped-def]
        return self.expect(code, session or self.io, "POST", f"/cases/{self.case}/{path}", **body)

    def get(self, path: str, code: int = 200, session: dict[str, str] | None = None):  # type: ignore[no-untyped-def]
        return self.expect(code, session or self.io, "GET", f"/cases/{self.case}/{path}")

    def imported(self, name: str, content: str) -> None:
        run = self.import_file(name, content)
        self.assertEqual((run["status"], run["rows_rejected"]), ("SUCCEEDED", 0), run)

    def lead(self, kind: str, **body: object) -> list[dict]:  # type: ignore[type-arg]
        return self.post("indicators", types=[kind], **body)["leads"]

    def test_night_calls_and_their_lines(self) -> None:
        self.calls_file()
        found = {lead["subject"]: lead for lead in self.lead("NIGHT_ACTIVITY")}
        self.assertEqual(set(found), {A, C}, "a service number is no lead")
        self.assertEqual((found[A]["facts"]["night_calls"], found[A]["facts"]["calls"], found[A]["record_count"]), (4, 6, 4))
        self.assertEqual([r["source_row"] for r in found[A]["records"]], [5, 6, 7, 8])
        self.assertIn("4 of 6 calls between 23:00 and 05:00", found[A]["text_en"])
        self.assertRegex(found[A]["text_ta"], "[\u0b80-\u0bff]")
        [only] = self.lead("NIGHT_ACTIVITY", rules={"min_night_calls": 4})
        self.assertEqual(only["subject"], A)
        self.assertEqual(self.lead("NIGHT_ACTIVITY", start="2026-03-04T00:00"), [])

    def test_spike_needs_other_days_to_compare_with(self) -> None:
        quiet = [call(A, B, f"2026-03-0{day} 10:00:00") for day in (1, 2, 3)]
        busy = [call(A, C, f"2026-03-04 10:{n:02}:00") for n in range(10)]
        self.import_file("a.csv", cdr(*quiet[:2], *busy))
        self.assertEqual(self.lead("ACTIVITY_SPIKE"), [])
        self.import_file("a.csv", cdr(*quiet, *busy), replace_earlier_version=True)
        [lead] = self.lead("ACTIVITY_SPIKE")
        self.assertEqual((lead["subject"], lead["facts"]["day"], lead["facts"]["calls"], lead["facts"]["average"]), (A, "2026-03-04", 10, 1.0))

    def test_forwarding(self) -> None:
        self.import_file("a.csv", cdr(
            call(B, A, "2026-03-02 10:00:00"), call(A, C, "2026-03-02 10:00:04"), call(D, A, "2026-03-02 11:00:00"), call(A, C, "2026-03-02 11:00:09"),
            call(B, A, "2026-03-02 12:00:00"), call(A, C, "2026-03-02 12:00:30"), call(D, A, "2026-03-02 13:00:00"), call(A, D, "2026-03-02 13:00:02")))
        [lead] = self.lead("CALL_FORWARDING")
        self.assertEqual((lead["subject"], lead["facts"]["target"], lead["facts"]["times"]), (A, C, 2), "calling back is not forwarding")

    def test_payments_and_their_leads(self) -> None:
        self.imported("bank.csv", BANK)
        self.calls_file()
        [rapid] = self.lead("RAPID_CREDIT_DEBIT")
        self.assertEqual((rapid["facts"]["credit_paise"], rapid["facts"]["debit_paise"], rapid["facts"]["debits"], rapid["facts"]["minutes"]), (5000000, 4500000, 2, 40))
        self.assertIn("Rs 50,000.00", rapid["text_en"])
        self.assertEqual(self.lead("RAPID_CREDIT_DEBIT", rules={"rapid_minutes": 30}), [], "only 60 percent left within 30 minutes")
        [rounded] = self.lead("ROUND_AMOUNTS")
        self.assertEqual((rounded["facts"]["payments"], rounded["facts"]["total_paise"]), (3, 9500000))
        near = self.lead("CALL_NEAR_PAYMENT")
        self.assertEqual([(n["facts"]["credit_paise"], n["facts"]["debit_paise"], n["facts"]["calls"]) for n in near], [(5000000, None, 2), (None, 3000000, 1)])
        self.assertEqual({r["record_type"] for r in near[0]["records"]}, {"BANK_STATEMENT", "CDR"})

        page = self.post("transactions", side="DEBIT", min_paise=100000)
        self.assertEqual((page["total"], page["debit_paise"], page["credit_paise"]), (2, 4500000, 0))
        self.assertEqual(self.post("transactions", limit=1, offset=3)["results"][0]["debit_paise"], 51250)

    def test_overlapping_statements_are_counted_once(self) -> None:
        self.imported("bank.csv", BANK)
        self.imported("again.csv", "\n".join(BANK.splitlines()[:3]) + "\n")
        self.assertEqual(self.post("transactions", limit=100)["total"], 4)

    def test_profile(self) -> None:
        self.calls_file()
        self.imported("caf.csv", CAF)
        self.imported("bank.csv", BANK)
        self.imported("ipdr.csv", IPDR)
        found = self.post("profile", number=A)
        self.assertEqual({k: found["calls"][k] for k in ("calls", "incoming", "outgoing", "unique_contacts", "repeat_contacts", "active_days")},
                         {"calls": 6, "incoming": 1, "outgoing": 5, "unique_contacts": 3, "repeat_contacts": 2, "active_days": 3})
        [person] = found["subscribers"]
        self.assertEqual((person["subscriber_name"], person["date_of_birth"], person["operator"], person["source"]["source_row"]),
                         ("Synthetic Person One", "1990-01-15", "Test Telecom", 2))
        self.assertEqual((found["sessions"]["sessions"], found["sessions"]["download_bytes"], found["sessions"]["public_ips"]), (1, 2000, ["203.0.113.7"]))
        self.assertEqual((found["payment_count"], self.post("profile", number=B)["payment_count"]), (0, 1), "the UPI name holds the number")
        nobody = self.post("profile", number="+919999999999")
        self.assertEqual((nobody["calls"]["calls"], nobody["calls"]["first_at"], nobody["subscribers"]), (0, None, []))

    def test_timeline_mixes_all_records_in_order(self) -> None:
        self.calls_file()
        self.imported("bank.csv", BANK)
        self.imported("ipdr.csv", IPDR)
        found = self.post("timeline", start="2026-03-02T00:00", end="2026-03-02T12:30")
        self.assertEqual([e["kind"] for e in found["events"]], ["CALL", "PAYMENT", "CALL", "PAYMENT", "PAYMENT", "SESSION", "SESSION"])
        self.assertEqual(found["total"], 7)
        self.assertEqual(found["events"][1]["details"]["credit_paise"], 5000000)
        self.assertEqual(self.post("timeline", limit=2, offset=2, start="2026-03-02T00:00")["events"][0]["at"], "2026-03-02T10:05:00+05:30")
        self.assertEqual({e["kind"] for e in self.post("timeline", kinds=["SESSION"], number=B)["events"]}, {"SESSION"})
        self.assertEqual(self.post("timeline", kinds=["SMS"])["total"], 0)
        everything = self.post("timeline", limit=1)
        self.assertEqual(sum(d["count"] for d in everything["by_day"]), everything["total"], "the chart counts every page")
        self.assertIn({"day": "2026-03-05", "kind": "PAYMENT", "count": 1}, everything["by_day"])

    def test_shared_address(self) -> None:
        self.imported("ipdr.csv", IPDR)
        answer = self.post("indicators", types=["SHARED_IP"])
        [lead] = answer["leads"]
        self.assertEqual((lead["subject"], lead["facts"]["subscribers"]), ("203.0.113.7", [A, B]))
        self.assertIn("IP_SHARED_BY_OPERATOR", [n["code"] for n in answer["limitations"]])

    def test_links_show_both_sources_and_only_own_cases(self) -> None:
        self.calls_file()
        first = self.case
        self.case = self.new_case()
        self.folder = self.folder.parent / f"second-{uuid4()}"
        self.folder.mkdir()
        self.imported("caf.csv", CAF.replace(IMEI, ""))
        [match] = self.get("links")
        self.assertEqual((match["entity_type"], match["value"], match["source"]["record_type"]), ("PHONE", A, "CAF"))
        [other] = match["other_cases"]
        self.assertEqual((other["case_id"], other["source"]["original_filename"], other["source"]["source_row"]), (first, "calls.csv", 3))
        self.assertEqual(self.post("profile", number=A)["other_cases"], [other])
        # The line of the other case is read under that case, with its own check.
        self.post("sources", 403, record_type="CDR", record_ids=[other["source"]["record_id"]])
        self.case = first
        [line] = self.post("sources", record_type="CDR", record_ids=[other["source"]["record_id"]])
        self.assertEqual((line["fields"]["calling_number"], line["is_current"], line["source_values"][0]), (A, True, line["source_values"][0]))

        name, _user = self.new_user()
        stranger = self.login(name, base.SECOND)
        self.case = self.expect(201, stranger, "POST", "/cases", crime_number=f"X-{uuid4()}", incident_date="2026-03-01", station="S", district="D")["id"]
        self.assertEqual(self.get("links", session=stranger), [], "another officer learns nothing")

    def test_every_step_names_its_finding_and_source(self) -> None:
        self.assertEqual(self.get("guidance"), [])
        self.calls_file()
        self.imported("bank.csv", BANK)
        steps = self.get("guidance")
        codes = {(s["code"], s["subject"]) for s in steps}
        self.assertLessEqual({("REQUEST_SUBSCRIBER_DETAILS", A), ("REQUEST_CALL_RECORDS", B), ("TRACE_RECIPIENT_ACCOUNT", "555444333222")}, codes)
        self.assertNotIn(("REQUEST_CALL_RECORDS", A), codes, "the file is about this number")
        for step in steps:
            self.assertTrue(step["evidence_ids"] and step["text_en"] and step["text_ta"], step)
        self.imported("caf.csv", CAF)
        codes = {(s["code"], s["subject"]) for s in self.get("guidance")}
        self.assertNotIn(("REQUEST_SUBSCRIBER_DETAILS", A), codes)
        self.assertIn(("VERIFY_ADDRESS", A), codes)

    def test_summary_lists_every_file(self) -> None:
        self.calls_file()
        self.imported("bank.csv", BANK)
        found = self.get("summary")
        self.assertEqual([(f["original_filename"], f["rows_imported"]) for f in found["files"]], [("bank.csv", 4), ("calls.csv", 6)])
        self.assertEqual(found["counts"], {"CDR": 6, "IPDR": 0, "BANK_STATEMENT": 4})
        self.assertTrue(found["leads"] and found["next_steps"])

    def test_no_result_judges_a_person(self) -> None:
        self.calls_file()
        self.imported("bank.csv", BANK)
        words = str(self.get("summary")).lower()
        for word in ("guilty", "criminal", "fraudster", "suspicious", "offender", "குற்றவாளி"):
            self.assertNotIn(word, words)

    def test_only_officers_of_the_case(self) -> None:
        name, _user = self.new_user()
        for session in (self.login(name, base.SECOND), self.admin):
            for path, body in (("profile", {"number": A}), ("timeline", {"limit": 1}), ("transactions", {"limit": 1}), ("indicators", {"types": ["SHARED_IP"]}),
                               ("sources", {"record_type": "CDR", "record_ids": [str(uuid4())]})):
                self.post(path, 403, session=session, **body)
            for path in ("links", "guidance", "summary"):
                self.get(path, 403, session=session)

    def test_bad_requests(self) -> None:
        for path, body in (("profile", {"number": "x"}), ("indicators", {"types": []}), ("indicators", {"rules": {"rapid_percent": 0}}),
                           ("timeline", {"kinds": ["GUILT"]}), ("transactions", {"side": "BOTH"}), ("timeline", {"nummer": A})):
            with self.subTest(path, body=body):
                self.post(path, 422, **body)


class MoneyTests(unittest.TestCase):
    def test_indian_grouping(self) -> None:
        for paise, text in ((0, "Rs 0.00"), (51250, "Rs 512.50"), (12345678, "Rs 1,23,456.78"), (123456789012, "Rs 1,23,45,67,890.12"), (-100, "-Rs 1.00")):
            self.assertEqual(rupees(paise), text)


if __name__ == "__main__":
    unittest.main()
