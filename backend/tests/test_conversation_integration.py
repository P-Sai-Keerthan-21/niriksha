"""Conversations, case history and the first screen over HTTP, on a throwaway database."""

from __future__ import annotations

import unittest
from uuid import uuid4

from app.db import admin
from psycopg import errors

from tests import test_auth_integration as base
from tests.test_assistant_integration import AssistantTestCase, Json, plan
from tests.test_cdr_import_integration import cdr
from tests.test_cdr_parser import BENCHMARK
from tests.test_query_integration import A, B, call

setUpModule = base.setUpModule


class ConversationTests(AssistantTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.import_file("SYN_CDR_A.csv", BENCHMARK.read_bytes())
        self.talk = self.start()

    def start(self, **body: object) -> str:
        return self.expect(201, self.io, "POST", f"/cases/{self.case}/conversations", **(body or {"title": None}))["id"]

    def say(self, text: str, *plans: Json, code: int = 201, talk: str | None = None, session: dict[str, str] | None = None, **more: object) -> Json:
        if plans:
            self.fake.replies = list(plans)
        return self.expect(code, session or self.io, "POST", f"/cases/{self.case}/conversations/{talk or self.talk}/questions", question=text, **more)

    def value(self, message: Json) -> object:
        return message["response"]["answer"]["claims"][0]["calculated_value"]

    def test_a_chain_of_questions(self) -> None:
        first = self.say(f"How many calls did {A} have?", plan("number_summary", number=A, focus="CALLS"))
        self.assertEqual((first["position"], self.value(first), first["asked_by_name"], first["language"]), (1, 16, "Synthetic Officer", "en"))
        asked = len(self.fake.chats)
        second = self.say("Only incoming calls")
        third = self.say("Limit it to 3 March 2026")
        self.assertEqual(len(self.fake.chats), asked, "code changes a filter without the model")
        expected = [n for (n,) in self.sql("SELECT count(*) FROM app.cdr_records WHERE case_id = %s AND called_number = %s UNION ALL SELECT count(*) FROM app.cdr_records "
                                           "WHERE case_id = %s AND called_number = %s AND started_at >= '2026-03-03T00:00+05:30' AND started_at < '2026-03-04T00:00+05:30'",
                                           self.case, A, self.case, A)]
        self.assertEqual([self.value(second), self.value(third)], expected)
        understood = third["response"]["understood"]
        self.assertEqual((understood["number"], understood["direction"], understood["first_day"], set(understood["carried"])),
                         (A, "INCOMING", "2026-03-03", {"number", "direction"}))
        lines = self.say("Show the supporting records")
        self.assertEqual(lines["response"]["understood"]["tool"], "RECORD_SOURCES")
        self.assertEqual({c["status"] for c in lines["response"]["answer"]["claims"]}, {"VERIFIED"})
        tamil = self.say("Explain the result in Tamil")
        self.assertEqual((tamil["language"], self.value(tamil)), ("ta", expected[1]))

        stored = self.expect(200, self.io, "GET", f"/cases/{self.case}/conversations/{self.talk}/messages")
        self.assertEqual([m["position"] for m in stored], [1, 2, 3, 4, 5])
        self.assertEqual(stored[2]["response"], third["response"], "exactly what the officer was told")
        [listed] = self.expect(200, self.io, "GET", f"/cases/{self.case}/conversations")
        self.assertEqual((listed["title"], listed["message_count"]), (f"How many calls did {A} have?", 5))

    def test_context_stays_in_its_conversation(self) -> None:
        self.say(f"How many calls did {A} have?", plan("number_summary", number=A))
        other = self.start(title="Second")
        answer = self.say("Only incoming calls", plan("number_summary"), talk=other)["response"]
        self.assertEqual((answer["outcome"], answer["refusal"]["code"]), ("NEEDS_INPUT", "NUMBER_MISSING"))
        self.assertNotIn(A, str(self.fake.chats[-1]))

    def test_only_officers_of_the_case(self) -> None:
        message = self.say(f"Calls of {A}", plan("calls", number=A))
        name, _user = self.new_user()
        stranger = self.login(name, base.SECOND)
        path = f"/cases/{self.case}/conversations"
        for session in (stranger, self.admin):
            for method, url, body in (("GET", path, {}), ("GET", f"{path}/{self.talk}/messages", {}), ("POST", path, {"title": "x"}),
                                      ("POST", f"{path}/{self.talk}/questions", {"question": "x"}), ("PATCH", f"{path}/{self.talk}", {"title": "x"}),
                                      ("POST", f"/cases/{self.case}/feedback", {"message_id": message["id"], "rating": "HELPFUL"}),
                                      ("GET", f"/cases/{self.case}/history", {}), ("PATCH", f"/cases/{self.case}", {"station": "x"})):
                with self.subTest(url, method=method):
                    self.expect(403, session, method, url, **body)
        own_case = self.expect(201, stranger, "POST", "/cases", crime_number=f"X-{uuid4()}", incident_date="2026-03-01", station="S", district="D")["id"]
        self.expect(403, stranger, "GET", f"/cases/{own_case}/conversations/{self.talk}/messages")
        self.expect(403, stranger, "POST", f"/cases/{own_case}/conversations/{self.talk}/questions", question="x")

    def test_messages_cannot_be_changed(self) -> None:
        self.say(f"Calls of {A}", plan("calls", number=A))
        for statement in ("UPDATE app.messages SET question = 'x'", "DELETE FROM app.messages", "DELETE FROM app.conversations",
                          "UPDATE app.message_feedback SET rating = 'HELPFUL'"):
            with self.subTest(statement), self.assertRaises(errors.InsufficientPrivilege), base.POOL.connection() as db:
                db.execute(statement)  # type: ignore[arg-type]

    def test_rename_archive_and_restore(self) -> None:
        path = f"/cases/{self.case}/conversations"
        self.assertEqual(self.expect(200, self.io, "PATCH", f"{path}/{self.talk}", title="  Night calls ")["title"], "Night calls")
        self.assertIsNotNone(self.expect(200, self.io, "PATCH", f"{path}/{self.talk}", archived=True)["archived_at"])
        self.assertEqual(self.expect(200, self.io, "GET", path), [])
        self.assertEqual(len(self.expect(200, self.io, "GET", f"{path}?archived=true")), 1)
        self.assertIsNone(self.expect(200, self.io, "PATCH", f"{path}/{self.talk}", archived=False)["archived_at"])
        self.expect(422, self.io, "PATCH", f"{path}/{self.talk}", title=" ")
        self.expect(403, self.io, "PATCH", f"{path}/{uuid4()}", title="x")

    def test_replaced_evidence_is_shown(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, "2026-04-01 10:00:00")))
        self.say(f"Calls of {A} on 1 April 2026", plan("calls", number=A, first_day="2026-04-01", last_day="2026-04-01"))
        read = lambda: self.expect(200, self.io, "GET", f"/cases/{self.case}/conversations/{self.talk}/messages")[0]["evidence_replaced"]  # noqa: E731
        self.assertFalse(read())
        self.import_file("a.csv", cdr(call(A, B, "2026-04-01 11:00:00")), replace_earlier_version=True)
        self.assertTrue(read())

    def test_feedback(self) -> None:
        message = self.say(f"Calls of {A}", plan("calls", number=A))["id"]
        path = f"/cases/{self.case}/feedback"
        self.expect(204, self.io, "POST", path, message_id=message, rating="INCORRECT", comment="MARKERWORD")
        self.expect(422, self.io, "POST", path, message_id=message, rating="GUILTY")
        self.expect(403, self.io, "POST", path, message_id=str(uuid4()), rating="HELPFUL")
        self.assertEqual(self.sql("SELECT rating, comment FROM app.message_feedback WHERE message_id = %s", message), [("INCORRECT", "MARKERWORD")])
        self.assertNotIn("MARKERWORD", str(self.sql("SELECT metadata FROM app.audit_events WHERE case_id = %s", self.case)))

    def test_a_question_that_fails_leaves_no_message(self) -> None:
        self.fake.chat_status = 500
        self.say(f"Calls of {A}", plan("calls", number=A), code=503)
        self.assertEqual(self.expect(200, self.io, "GET", f"/cases/{self.case}/conversations/{self.talk}/messages"), [])


class OverviewTests(AssistantTestCase):
    def test_history_shows_only_this_case(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, "2026-04-01 10:00:00")))
        history = self.expect(200, self.io, "GET", f"/cases/{self.case}/history")
        self.assertTrue({"CASE_CREATED", "EVIDENCE_IMPORTED"} <= {e["action"] for e in history})
        self.assertEqual(set(history[0]), {"seq", "occurred_at", "actor_name", "action", "outcome", "target_type"})
        [(mine,)] = self.sql("SELECT count(*) FROM app.audit_events WHERE case_id = %s", self.case)
        self.assertEqual(len(history), mine)

    def test_overview_and_status(self) -> None:
        self.import_file("a.csv", cdr(call(A, B, "2026-04-01 10:00:00")))
        found = self.expect(200, self.io, "GET", "/overview")
        self.assertEqual((found["cases"], found["open_cases"], found["evidence_files"], found["waiting_files"], found["failed_files"]), (1, 1, 1, 0, 0))
        self.assertEqual({e["case_id"] for e in found["recent"]}, {self.case})
        self.assertEqual(found["to_do"], [])
        self.put("b.csv", cdr(call(A, B, "2026-04-02 10:00:00")))
        self.confirm("b.csv")
        [mine] = self.expect(200, self.io, "GET", "/overview")["to_do"]
        self.assertEqual((mine["case_id"], mine["waiting"], mine["unread"], mine["failed"]), (self.case, 1, 0, 0))
        self.expect(403, self.admin, "GET", "/overview")
        status = self.expect(200, self.admin, "GET", "/system/status")
        self.assertEqual((status["database"]["state"], status["database"]["schema_version"]), ("READY", admin.load_migrations()[-1].version))
        self.assertGreater(status["storage"]["database_bytes"], 0)

    def test_corrections_of_a_case(self) -> None:
        path = f"/cases/{self.case}"
        changed = self.expect(200, self.io, "PATCH", path, station="Synthetic North", description="")
        self.assertEqual((changed["station"], changed["description"]), ("Synthetic North", ""))
        for bad in ({"station": " "}, {"crime_number": "x"}, {"owner_id": str(uuid4())}, {"station": None}):
            with self.subTest(bad):
                self.expect(422, self.io, "PATCH", path, **bad)
        name, user = self.new_user()
        self.expect(204, self.io, "POST", f"{path}/assignments", user_id=user)
        self.expect(403, self.login(name, base.SECOND), "PATCH", path, station="x")


if __name__ == "__main__":
    unittest.main()
