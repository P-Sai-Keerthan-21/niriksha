"""Which model is used: the list, the administrator's choice and stopping a question (FR-15.1, 15.9)."""

from __future__ import annotations

import threading
import time
import unittest
from collections.abc import Iterator
from pathlib import Path
from unittest import mock

from tests import test_auth_integration as base
from tests.fake_model import DIGEST, entry, write_registry
from tests.test_assistant_integration import AssistantTestCase, plan
from tests.test_query_integration import A

setUpModule = base.setUpModule


class ModelChoiceTests(AssistantTestCase):
    def setUp(self) -> None:
        super().setUp()
        folder = Path(self.runtime._config_file).parent
        write_registry(folder, entry(), entry("other", display_name="Other", model="other:1b"), entry("absent", model="absent:1b"))
        self.fake.models = [{"name": "test-model:1b", "digest": DIGEST}, {"name": "other:1b", "digest": DIGEST}]
        models = folder / "ollama" / "manifests" / "registry.ollama.ai" / "library"
        for name in ("test-model", "other"):
            (models / name).mkdir(parents=True)
            (models / name / "1b").write_text("{}", encoding="utf-8")
        self.runtime._models = folder / "ollama"
        self.addCleanup(self.sql_commit, "UPDATE app.settings SET text_value = NULL WHERE key = 'assistant_model'")

    def sql_commit(self, statement: str) -> None:
        with base.admin.owner_connection(base.OWNER, base.ACCESS.database) as db:
            db.execute(statement)

    def choose(self, model_id: str, code: int = 204, session: dict[str, str] | None = None) -> None:
        self.expect(code, session or self.admin, "POST", "/admin/settings/assistant-model", model_id=model_id)

    def status(self) -> dict:  # type: ignore[type-arg]
        return self.expect(200, self.io, "GET", "/assistant/status")

    def test_the_list_says_what_is_installed_and_selected(self) -> None:
        shown = {m["id"]: (m["installed"], m["selected"]) for m in self.status()["models"]}
        self.assertEqual(shown, {"test": (True, True), "other": (True, False), "absent": (False, False)})

    def test_the_administrator_selects_and_it_is_recorded(self) -> None:
        self.choose("other")
        self.assertEqual((self.status()["model"]["id"], self.status()["model"]["name"]), ("other", "other:1b"))
        self.question(f"How many calls did {A} have?", plan("number_summary", number=A, focus="CALLS"))
        self.assertEqual(self.fake.chats[-1]["model"], "other:1b")
        self.assertEqual(len(self.sql("SELECT 1 FROM app.audit_events WHERE action = 'ASSISTANT_MODEL_CHANGED' AND actor_id = (SELECT id FROM app.users WHERE username = %s)", self.admin_name)), 1)

    def test_only_a_listed_and_downloaded_model_by_an_administrator(self) -> None:
        self.choose("nothing", 409)
        self.choose("absent", 409)
        self.choose("other", 403, self.io)
        self.assertEqual(self.status()["model"]["id"], "test")

    def test_a_selected_model_that_disappears_is_not_replaced(self) -> None:
        self.choose("other")
        self.fake.models = [{"name": "test-model:1b", "digest": DIGEST}]
        self.question(f"How many calls did {A} have?", plan("number_summary", number=A), code=503)
        self.assertEqual((self.status()["state"], self.fake.chats), ("MODEL_MISSING", []))

    def test_loading_the_model_does_not_use_up_the_time_of_the_question(self) -> None:
        """Seen with a real model: a cold start took longer than the question may take."""
        ready = self.runtime.ready

        def slow_start(limit: float) -> object:
            time.sleep(2)
            return ready(limit)

        with mock.patch("app.assistant.service.QUESTION_LIMIT", 1.5), mock.patch.object(self.runtime, "ready", slow_start):
            answer = self.question(f"How many calls did {A} have?", plan("number_summary", number=A, focus="CALLS"))
        # Nothing is imported here, so there is nothing to find. What matters: no time limit struck.
        self.assertEqual((answer["outcome"], answer["understood"]["tool"]), ("REFUSED", "NUMBER_SUMMARY"))

    def test_a_question_can_be_stopped(self) -> None:
        def slow() -> Iterator[bytes]:
            yield b'{"message": {"content": "{"}, "done": false}\n'
            time.sleep(5)

        self.fake.stream = slow
        stop = threading.Thread(target=lambda: (self.wait_for_chat(), self.expect(204, self.io, "POST", f"/cases/{self.case}/assistant/cancel")))
        stop.start()
        began = time.monotonic()
        answer = self.question(f"How many calls did {A} have?", code=409)
        stop.join()
        self.assertEqual(answer["code"], "ai_cancelled", answer)
        self.assertLess(time.monotonic() - began, 4)
        [(outcome, _case, metadata)] = [r for r in self.audited("ASSISTANT_ANSWERED")][-1:]
        self.assertEqual((outcome, metadata["failure_code"]), ("FAILED", "CANCELLED"))

    def wait_for_chat(self) -> None:
        for _ in range(100):
            if self.fake.chats:
                return
            time.sleep(0.05)


if __name__ == "__main__":
    unittest.main()
