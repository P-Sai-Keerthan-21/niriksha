"""Bank, internet and subscriber questions, next steps and letters in the chat (FR-7, 9, 10, 12.1).

Expected values were counted by hand from the lines in ``test_analysis_integration``.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from app.assistant import records
from tests import test_auth_integration as base
from tests.test_analysis_integration import BANK, CAF, IPDR
from tests.test_assistant_integration import AssistantTestCase, Json, plan
from tests.test_cdr_import_integration import cdr
from tests.test_query_integration import A, B, call

setUpModule = base.setUpModule
DESKTOP = Path(__file__).resolve().parents[2] / "desktop" / "src" / "renderer" / "i18n"


class RecordChatTests(AssistantTestCase):
    def setUp(self) -> None:
        super().setUp()
        for name, content in (("bank.csv", BANK), ("caf.csv", CAF), ("ipdr.csv", IPDR),
                              ("calls.csv", cdr(call(A, B, "2026-03-02 09:50:00"), call(B, A, "2026-03-02 10:05:00")))):
            self.import_file(name, content)
        self.talk = self.expect(201, self.io, "POST", f"/cases/{self.case}/conversations", title=None)["id"]

    def say(self, text: str, *plans: Json) -> Json:
        if plans:
            self.fake.replies = list(plans)
        return self.expect(201, self.io, "POST", f"/cases/{self.case}/conversations/{self.talk}/questions", question=text)["response"]

    def test_payments_with_their_lines(self) -> None:
        answer = self.say("Which payments went out of account 000111222333 in March 2026?")
        found = answer["records"]
        self.assertEqual((answer["outcome"], answer["opens"], found["total"]), ("ANSWERED", "PAYMENTS", 3))
        self.assertIn("Rs 45,512.50 paid out", found["lines"][0]["text_en"])
        self.assertEqual([[s["source_row"] for s in line["sources"]] for line in found["lines"][1:]], [[3], [4], [5]])
        self.assertIn("account 000111222333, money paid out, 1 Mar 2026 to 31 Mar 2026", found["searched_en"])
        self.assertRegex(found["lines"][1]["text_ta"], "[\u0b80-\u0bff]")
        self.assertEqual(self.fake.chats, [], "no model takes part")

    def test_the_suggested_questions_are_understood(self) -> None:
        for language in ("en", "ta"):
            text = (DESKTOP / f"{language}.ts").read_text(encoding="utf-8")
            block = re.search(r"\n    suggested: \[(.*?)\n    \]", text, re.DOTALL)
            assert block
            questions = re.findall(r'"([^"]+)"', block[1])
            self.assertEqual(len(questions), 7)
            for at, topic in ((0, "SUMMARY"), (1, "NEXT_STEPS"), (4, "PAYMENTS"), (5, "LINKS")):
                with self.subTest(questions[at]):
                    found = self.say(questions[at])
                    self.assertEqual(found["records"] and found["records"]["topic"], topic, found["refusal"])
            for at in (2, 3, 6):  # about calls: these need the model
                with self.subTest(questions[at]):
                    self.assertIsNone(records.topic_of(questions[at], None))
        self.assertEqual(self.fake.chats, [], "no model takes part")

    def test_an_amount_and_a_follow_up(self) -> None:
        self.assertEqual(self.say("Show payments above Rs 15,000")["records"]["total"], 2, "exactly 15,000 is not above it")
        found = self.say("Show payments of at least Rs 15,000")["records"]
        self.assertEqual((found["total"], found["min_paise"], found["first_day"]), (3, 1500000, None), "the screen can open the same search")
        for text, least in (("Show payments of Rs 15,000 or more", 1500000), ("ரூ 15,000 அல்லது அதற்கு மேற்பட்ட பரிவர்த்தனைகள்", 1500000),
                            ("ரூ 15,000க்கு மேற்பட்ட பரிவர்த்தனைகள்", 1500001), ("Show payments of at least Rs 15,000", 1500000)):
            with self.subTest(text):
                answer = self.say(text)
                self.assertEqual(answer["records"] and answer["records"]["min_paise"], least, answer["refusal"])
        later = self.say("Only on 5 March 2026")
        self.assertEqual((later["outcome"], later["refusal"]["code"]), ("REFUSED", "NOTHING_PAYMENTS"), "the amount still counts")

    def test_a_condition_that_cannot_be_searched_is_not_left_out(self) -> None:
        for text in ("Payments to Ravi", "Which is the largest payment?", "Payments below Rs 500", "Show UPI payments"):
            with self.subTest(text):
                answer = self.say(text)
                self.assertEqual((answer["outcome"], answer["refusal"]["code"], answer["records"]), ("NEEDS_INPUT", "UNSUPPORTED_CONDITION", None))

    def test_the_subscriber_of_a_number(self) -> None:
        answer = self.say(f"Whose number is {A}?")
        [line] = answer["records"]["lines"]
        self.assertIn("Name: Synthetic Person One", line["text_en"])
        self.assertEqual([(s["original_filename"], s["source_row"]) for s in line["sources"]], [("caf.csv", 2)])
        self.assertEqual(self.say(f"Whose number is {B}?")["refusal"]["code"], "NOTHING_SUBSCRIBER")
        self.say(f"How many calls did {A} have?", plan("number_summary", number=A, focus="CALLS"))
        self.assertIn(A, self.say("Whose number is it?")["records"]["searched_en"])

    def test_internet_sessions(self) -> None:
        answer = self.say(f"Which IP addresses did {A} use on 2 March 2026?")
        [line] = answer["records"]["lines"]
        self.assertIn("public IP 203.0.113.7, port 40001", line["text_en"])
        self.assertEqual(line["sources"][0]["source_row"], 2)

    def test_the_model_may_point_to_the_other_records(self) -> None:
        answer = self.say(f"Please identify the person behind {A}", plan("cannot_answer", reason="SUBSCRIBER_DETAILS"))
        self.assertEqual((answer["records"]["topic"], answer["records"]["total"]), ("SUBSCRIBER", 1))

    def test_next_steps_name_finding_and_record(self) -> None:
        answer = self.say("What next?")
        steps = answer["records"]["lines"]
        self.assertTrue(any("555444333222" in s["text_en"] and s["sources"] for s in steps))
        self.assertEqual(self.say("அடுத்த படி என்ன?")["records"]["total"], answer["records"]["total"])

    def test_legal_provisions_only_when_asked_and_always_advisory(self) -> None:
        self.assertNotIn("section", str(self.say("What next?")["records"]).lower())
        legal = self.say("Which sections apply?")["records"]
        self.assertIn("Legal Cell", legal["advisory_en"])
        self.assertTrue(legal["lines"])
        self.assertTrue(all("Supported by" in line["text_en"] for line in legal["lines"]))

    def test_summary_and_leads(self) -> None:
        summary = self.say("Summarise the case")["records"]
        self.assertIn("9 records from 4 files", summary["lines"][0]["text_en"])
        self.assertGreater(self.say("Anything suspicious?")["records"]["total"], 0)
        self.assertEqual(self.say("Anything suspicious in January 2026?")["refusal"]["code"], "NOTHING_LEADS")

    def test_earlier_questions_of_this_case_only(self) -> None:
        self.say(f"Whose number is {A}?")
        self.say("What next?")
        again = self.say(f"What did we ask earlier about {A}?")["records"]
        self.assertEqual(again["total"], 1)
        self.assertIn("Whose number is", again["lines"][0]["text_en"])
        self.case = self.new_case()
        self.talk = self.expect(201, self.io, "POST", f"/cases/{self.case}/conversations", title=None)["id"]
        self.assertEqual(self.say("What did we ask earlier?")["refusal"]["code"], "NOTHING_EARLIER")

    def test_a_colleague_does_not_learn_about_other_cases_from_an_answer(self) -> None:
        """What was found in a case is only for officers who may open that case."""
        shared, talk = self.case, self.talk
        self.case = self.new_case()
        self.import_file("other.csv", cdr(call(A, "+919000000777", "2026-03-05 09:50:00")))
        [crime] = [c["crime_number"] for c in self.expect(200, self.io, "GET", "/cases") if c["id"] == self.case]
        self.case, self.talk = shared, talk
        for text in ("Which numbers are also in my other cases?", "What next?", "Summarise the case"):
            self.assertIn(crime, str(self.say(text)["records"]))
        path = f"/cases/{shared}/conversations/{talk}/messages"
        self.assertIn(crime, str(self.expect(200, self.io, "GET", path)))
        name, person = self.new_user()
        colleague = self.login(name, base.SECOND)
        self.expect(204, self.io, "POST", f"/cases/{shared}/assignments", user_id=person)
        seen = self.expect(200, colleague, "GET", path)
        self.assertNotIn(crime, str(seen))
        self.assertNotIn("other.csv", str(seen))
        self.assertEqual([m["response"]["records"]["for_asker"] for m in seen], [True, True, True])
        self.assertEqual(seen[0]["response"]["records"]["lines"], [])
        self.assertTrue(seen[2]["response"]["records"]["lines"], "the rest of the summary stays")

    def test_only_the_officers_own_questions_are_earlier_questions(self) -> None:
        self.say(f"Whose number is {A}?")
        name, person = self.new_user()
        self.expect(204, self.io, "POST", f"/cases/{self.case}/assignments", user_id=person)
        self.io = self.login(name, base.SECOND)
        self.talk = self.expect(201, self.io, "POST", f"/cases/{self.case}/conversations", title=None)["id"]
        self.assertEqual(self.say("What did I ask earlier?")["refusal"]["code"], "NOTHING_EARLIER")

    def test_a_letter_takes_its_details_from_the_sentence(self) -> None:
        answer = self.say(f"Generate notice to Airtel for {A} from 1 March 2026 to 10 March 2026")
        self.assertEqual(answer["opens"], "DOCUMENTS")
        self.assertEqual(answer["document"], {"template": "LETTER_TELECOM", "language": "en", "fields": {
            "recipient": "The Nodal Officer\nBharti Airtel Limited", "numbers": A, "period": "2026-03-01 to 2026-03-10"}})

    def test_the_audit_log_names_the_kind_of_search_and_no_values(self) -> None:
        self.say(f"Whose number is {A}?")
        details = self.audited("ASSISTANT_ANSWERED")[-1][2]
        self.assertEqual((details["query_type"], details["result_count"]), ("RECORDS_SUBSCRIBER", 1))
        self.assertNotIn(A[-10:], str(details))


if __name__ == "__main__":
    unittest.main()
