"""The connection to the local model: configuration, client, process and readiness."""

from __future__ import annotations

import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from collections.abc import Iterator
from pathlib import Path
from unittest import mock

from app.assistant import process
from app.assistant.config import CONFIG_FILE, ConfigInvalid, load_config, load_registry
from app.assistant.model_client import Cancelled, BadOutput, ModelFailed, OllamaClient, PromptTooLong, TooSlow
from app.assistant.runtime import ModelRuntime, ModelUnavailable, State
from tests.fake_model import CONFIG, DIGEST, FakeOllama, FakeProcess, stalled, trickling, write_config, entry, write_registry

MESSAGES = [{"role": "user", "content": "hello"}]


class ModelTestCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.fake = FakeOllama()
        self.addCleanup(self.fake.close)
        self.config_file = write_config(self.folder)


class ConfigTests(ModelTestCase):
    def test_a_complete_configuration_is_read(self) -> None:
        config = load_config(self.config_file)
        self.assertEqual((config.model, config.options.num_ctx, config.evaluated), ("test-model:1b", 8192, False))

    def test_incomplete_or_wrong_values_are_refused(self) -> None:
        for change in ({"model": ""}, {"digest": "abc"}, {"digest": None}, {"licence": ""}, {"extra": 1}, {"config_version": "lower"},
                       {"options": {**CONFIG["options"], "num_ctx": 0}}, {"options": {}}, {"keep_alive": "-1"}):  # type: ignore[dict-item]
            with self.subTest(change), self.assertRaises(ConfigInvalid):
                load_config(write_config(self.folder, **change))
        for text in ("", "{", "[]"):
            self.config_file.write_text(text, encoding="utf-8")
            with self.subTest(text), self.assertRaises(ConfigInvalid):
                load_config(self.config_file)
        with self.assertRaises(ConfigInvalid):
            load_config(self.folder / "missing.json")

    def test_a_penalty_that_comes_with_a_model_cannot_apply_silently(self) -> None:
        """Some packages punish repeated text, which could change a telephone number. What we send wins, so it must be stated."""
        for name in ("presence_penalty", "frequency_penalty", "repeat_penalty"):
            options = {k: v for k, v in CONFIG["options"].items() if k != name}  # type: ignore[attr-defined]
            with self.subTest(name), self.assertRaises(ConfigInvalid):
                load_config(write_config(self.folder, options=options))
        delivered = load_config(CONFIG_FILE).options
        self.assertEqual((delivered.presence_penalty, delivered.frequency_penalty, delivered.repeat_penalty), (0, 0, 1))

    def test_the_delivered_file_is_valid_and_no_module_names_a_model(self) -> None:
        names = {m.model.split(":")[0] for m in load_registry(CONFIG_FILE).models}
        for file in CONFIG_FILE.parent.glob("*.py"):
            for name in names:
                self.assertNotIn(name, file.read_text(encoding="utf-8"), file.name)

    def test_the_three_candidates_are_registered(self) -> None:
        registry = load_registry(CONFIG_FILE)
        tags = {m.model for m in registry.models}
        self.assertTrue({"gemma4:e4b-it-q4_K_M", "qwen3.5:9b-q4_K_M", "qwen3.5:4b-q4_K_M"} <= tags, tags)
        # Measured on 23 Dec 2026 and none reached the limits (docs/ai/LLM_MODEL_EVALUATION.md).
        self.assertFalse(any(m.evaluated for m in registry.models), "none is called proven")
        self.assertEqual(registry.get(None).id, "gemma4-e4b")

    def test_a_registry_with_two_models(self) -> None:
        path = write_registry(self.folder, entry(), entry("other", model="other:1b", timeout_s=120))
        self.assertEqual((load_config(path).id, load_config(path, "other").model, load_config(path, "other").timeout_s), ("test", "other:1b", 120))
        with self.assertRaises(ConfigInvalid):
            load_config(path, "missing")
        for models, default in (((entry(), entry()), "test"), ((entry(),), "missing"), ((), "test")):
            with self.subTest(default=default), self.assertRaises(ConfigInvalid):
                load_config(write_registry(self.folder, *models, default=default))


class ClientTests(ModelTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.client = OllamaClient(self.fake.port, load_config(self.config_file))

    def test_a_complete_answer_and_what_is_sent(self) -> None:
        self.fake.replies = ['{"tool": "days"}']
        self.assertEqual(self.client.complete(MESSAGES, {"type": "object"}, limit=5), '{"tool": "days"}')
        [body] = self.fake.chats
        self.assertEqual(body, {"model": "test-model:1b", "messages": MESSAGES, "format": {"type": "object"}, "stream": True,
                                "think": False, "options": CONFIG["options"], "keep_alive": "10m"})

    def test_a_cancelled_answer_stops_at_once(self) -> None:
        def slow() -> Iterator[bytes]:
            yield b'{"message": {"content": "{"}, "done": false}\n'
            time.sleep(4)

        self.fake.stream = slow
        threading.Timer(0.3, self.client.cancel).start()
        began = time.monotonic()
        with self.assertRaises(Cancelled):
            self.client.complete(MESSAGES, {}, limit=20)
        self.assertLess(time.monotonic() - began, 3)

    def test_a_cut_off_answer_is_refused(self) -> None:
        self.fake.replies = ['{"tool": "days"}']
        self.fake.done_reason = "length"
        with self.assertRaises(BadOutput):
            self.client.complete(MESSAGES, {}, limit=5)

    def test_a_stream_without_an_end_is_refused(self) -> None:
        self.fake.stream = lambda: iter([b'{"message": {"content": "{}"}, "done": false}\n'])
        with self.assertRaises(ModelFailed):
            self.client.complete(MESSAGES, {}, limit=5)

    def test_errors_never_carry_the_text_of_the_server(self) -> None:
        def broken() -> Iterator[bytes]:
            yield b'{"error": "SECRET-ERROR-TEXT"}\n'
        for status, stream in ((500, None), (404, None), (503, None), (200, broken), (200, lambda: iter([b"SECRET-ERROR-TEXT\n"]))):
            self.fake.chat_status, self.fake.stream = status, stream
            with self.subTest(status), self.assertRaises(ModelFailed) as caught:
                self.client.complete(MESSAGES, {}, limit=5)
            self.assertNotIn("SECRET", str(caught.exception))

    def test_the_time_limit_covers_the_whole_answer(self) -> None:
        for stream in (stalled, trickling):
            self.fake.stream = stream
            began = time.monotonic()
            with self.subTest(stream.__name__), self.assertRaises(TooSlow):
                self.client.complete(MESSAGES, {}, limit=0.5)
            self.assertLess(time.monotonic() - began, 2)

    def test_an_endless_answer_is_cut(self) -> None:
        def flood() -> Iterator[bytes]:
            while True:
                yield json.dumps({"message": {"content": "x" * 9000}, "done": False}).encode() + b"\n"
        self.fake.stream = flood
        with self.assertRaises(ModelFailed):
            self.client.complete(MESSAGES, {}, limit=5)

    def test_a_prompt_that_may_not_fit_is_never_sent(self) -> None:
        # Ollama would cut it without telling. Tamil letters need three bytes each.
        with self.assertRaises(PromptTooLong):
            self.client.complete([{"role": "user", "content": "அ" * 2600}], {}, limit=5)
        self.assertEqual(self.fake.requests, [])

    def test_no_redirect_and_no_proxy(self) -> None:
        other = FakeOllama()
        self.addCleanup(other.close)
        self.fake.redirect_to = f"http://127.0.0.1:{other.port}/api/chat"
        with mock.patch.dict(os.environ, {"HTTP_PROXY": f"http://127.0.0.1:{other.port}"}), self.assertRaises(ModelFailed):
            self.client.complete(MESSAGES, {}, limit=5)
        self.assertEqual((len(self.fake.requests), other.requests), (1, []))


class RuntimeTests(ModelTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.started: list[FakeProcess] = []
        self.runtime = ModelRuntime(self.config_file, self.launch)
        self.addCleanup(self.runtime.stop)

    def launch(self) -> FakeProcess:
        self.started.append(FakeProcess(self.fake.port))
        return self.started[-1]

    def refused(self, state: State) -> None:
        with self.assertRaises(ModelUnavailable) as caught:
            self.runtime.ready(limit=5)
        self.assertEqual((caught.exception.state, self.runtime.state()), (state, state))
        self.assertEqual(self.fake.chats, [])
        self.assertFalse(any(p.alive() for p in self.started), "an unusable runtime must not keep running")

    def test_nothing_starts_before_it_is_needed(self) -> None:
        self.assertEqual((self.runtime.state(), self.started), (State.NOT_LOADED, []))

    def test_it_starts_once_and_loads_the_model(self) -> None:
        self.runtime.ready(limit=5)
        self.runtime.ready(limit=5)
        self.assertEqual((len(self.started), self.runtime.state()), (1, State.READY))
        self.assertTrue(self.fake.loaded)

    def test_a_different_model_file_is_refused(self) -> None:
        self.fake.models = [{"name": "test-model:1b", "digest": "b" * 64}]
        self.refused(State.MODEL_NOT_APPROVED)

    def test_a_model_that_runs_elsewhere_is_refused(self) -> None:
        self.fake.models = [{"name": "test-model:1b", "digest": DIGEST, "remote_host": "https://example.test"}]
        self.refused(State.MODEL_NOT_APPROVED)

    def test_the_model_is_warmed_up_once_after_loading(self) -> None:
        """Seen with a real model: the first answer after loading took longer than 20 seconds."""
        runtime = ModelRuntime(self.config_file, self.launch, warm_up=lambda client: client.complete(MESSAGES, {}, 5))
        self.addCleanup(runtime.stop)
        self.fake.replies = ["{}"]
        runtime.ready(5)
        runtime.ready(5)
        self.assertEqual((len(self.fake.chats), runtime.state()), (1, State.READY))

    def test_a_warm_up_that_answers_badly_does_not_stop_the_assistant(self) -> None:
        runtime = ModelRuntime(self.config_file, self.launch, warm_up=lambda client: client.complete(MESSAGES, {}, 5))
        self.addCleanup(runtime.stop)
        self.fake.replies, self.fake.done_reason = ["{}"], "length"
        runtime.ready(5)
        self.assertIs(runtime.state(), State.READY)

    def test_a_missing_model_is_reported(self) -> None:
        self.fake.models = [{"name": "other:1b", "digest": DIGEST}]
        self.refused(State.MODEL_MISSING)

    def test_cloud_must_be_reported_as_off(self) -> None:
        for answer in ({"cloud": {"disabled": False}}, {"cloud": {}}, {}, {"cloud": {"disabled": "yes"}}):
            self.fake.cloud = answer
            with self.subTest(answer):
                self.refused(State.CLOUD_NOT_DISABLED)

    def test_another_version_is_refused(self) -> None:
        self.fake.version = "9.9.9"
        self.refused(State.RUNTIME_NOT_APPROVED)

    def test_a_runtime_that_cannot_start(self) -> None:
        runtime = ModelRuntime(self.config_file, mock.Mock(side_effect=FileNotFoundError("C:/private/path")))
        with self.assertRaises(ModelUnavailable) as caught:
            runtime.ready(limit=5)
        self.assertEqual(caught.exception.state, State.RUNTIME_UNAVAILABLE)
        self.assertNotIn("private", str(caught.exception))

    def test_a_process_that_ends_while_starting_is_noticed_at_once(self) -> None:
        dead = FakeProcess(1)
        dead.running = False
        began = time.monotonic()
        with self.assertRaises(ModelUnavailable):
            ModelRuntime(self.config_file, lambda: dead).ready(limit=20)
        self.assertLess(time.monotonic() - began, 5)

    def test_someone_else_on_the_port_is_not_trusted(self) -> None:
        # Our process is gone, but something still answers there.
        self.runtime.ready(limit=5)
        self.started[0].running = False
        self.assertEqual(self.runtime.state(), State.NOT_LOADED)
        self.runtime.ready(limit=5)
        self.assertEqual(len(self.started), 2, "a crashed runtime is replaced at the next question")

    def test_an_unloaded_model_is_loaded_again(self) -> None:
        self.runtime.ready(limit=5)
        self.runtime.unload()
        self.assertEqual((self.fake.loaded, self.runtime.state()), (False, State.NOT_LOADED))
        self.runtime.ready(limit=5)
        self.assertEqual((self.fake.loaded, len(self.started)), (True, 1))

    def test_a_failed_load_is_tried_once_more_with_a_new_process(self) -> None:
        """Seen with a real model: Windows enlarged its page file too late, and Ollama's program crashed."""
        self.fake.failing_loads = 1
        self.runtime.ready(limit=5)
        self.assertEqual((self.runtime.state(), [p.alive() for p in self.started]), (State.READY, [False, True]))

    def test_a_load_that_fails_twice_is_given_up_with_the_free_memory_in_the_log(self) -> None:
        self.fake.load_status = 500
        with mock.patch("app.assistant.runtime.free_memory", return_value=3 * 2**30), self.assertLogs("tn.assistant") as logs:
            self.refused(State.MODEL_LOAD_FAILED)
        self.assertEqual((len(self.started), "".join(logs.output).count("3.0 GB")), (2, 2))

    def test_closing_the_program_while_it_loads_starts_nothing_again(self) -> None:
        def closed() -> int:
            self.runtime.stop()
            return 2**30
        self.fake.failing_loads = 1
        with mock.patch("app.assistant.runtime.free_memory", side_effect=closed), self.assertRaises(ModelUnavailable):
            self.runtime.ready(limit=5)
        self.assertEqual((len(self.started), self.started[0].alive()), (1, False))

    def test_every_request_has_the_same_options_and_maps_the_file(self) -> None:
        """Other options would load the model again. Without mapping, one load needs 8.8 instead of 6.0 GB."""
        self.fake.replies = ["{}"]
        self.runtime.ready(limit=5).complete(MESSAGES, {}, limit=5)
        sent = [body["options"] for _, body in self.fake.requests if body and "options" in body]
        self.assertEqual([one["use_mmap"] for one in sent], [True, True])
        self.assertEqual(sent[0], sent[1])
        self.assertTrue(all(model.options.use_mmap for model in load_registry(CONFIG_FILE).models))

    def test_an_invalid_configuration_does_not_start_anything(self) -> None:
        self.config_file.write_text("{}", encoding="utf-8")
        self.refused(State.NOT_CONFIGURED)
        self.assertEqual(self.started, [])

    def two_models(self, selected: list[str | None]) -> ModelRuntime:
        write_registry(self.folder, entry(), entry("other", model="other:1b"))
        self.fake.models = [{"name": "test-model:1b", "digest": DIGEST}, {"name": "other:1b", "digest": DIGEST}]
        runtime = ModelRuntime(self.config_file, self.launch, selection=lambda: selected[0])
        self.addCleanup(runtime.stop)
        return runtime

    def test_the_selected_model_is_used_and_a_change_restarts(self) -> None:
        selected: list[str | None] = [None]
        runtime = self.two_models(selected)
        self.assertEqual(runtime.ready(limit=5).config.model, "test-model:1b")
        selected[0] = "other"
        self.assertEqual(runtime.state(), State.NOT_LOADED)
        self.assertEqual(runtime.ready(limit=5).config.model, "other:1b")
        self.assertEqual([p.alive() for p in self.started], [False, True])

    def test_a_missing_or_unknown_selection_is_never_replaced(self) -> None:
        for selected, models, state in (("other", [{"name": "test-model:1b", "digest": DIGEST}], State.MODEL_MISSING),
                                        ("gone", None, State.NOT_CONFIGURED)):
            with self.subTest(selected):
                runtime = self.two_models([selected])
                if models is not None:
                    self.fake.models = models
                with self.assertRaises(ModelUnavailable) as caught:
                    runtime.ready(limit=5)
                self.assertEqual((caught.exception.state, self.fake.chats), (state, []))

    def test_a_model_that_cannot_be_loaded_says_so(self) -> None:
        self.fake.load_status = 500  # such as too little memory
        self.refused(State.MODEL_LOAD_FAILED)

    def test_stop_ends_the_process_for_good(self) -> None:
        self.runtime.ready(limit=5)
        self.runtime.stop()
        self.assertFalse(self.started[0].alive())
        with self.assertRaises(ModelUnavailable):
            self.runtime.ready(limit=5)
        self.assertEqual(len(self.started), 1)


class ProcessTests(unittest.TestCase):
    def test_the_environment_keeps_everything_on_this_computer(self) -> None:
        with mock.patch.dict(os.environ, {"OLLAMA_HOST": "0.0.0.0", "OLLAMA_DEBUG": "2", "OLLAMA_ORIGINS": "*", "OLLAMA_API_KEY": "x",
                                          "https_proxy": "http://example.test", "OLLAMA_MODELS": "D:/models"}):
            env = process.environment(12345)
        self.assertEqual({k: v for k, v in env.items() if k.startswith("OLLAMA")},
                         {"OLLAMA_HOST": "127.0.0.1:12345", "OLLAMA_NO_CLOUD": "1", "OLLAMA_NUM_PARALLEL": "1",
                          "OLLAMA_MAX_LOADED_MODELS": "1", "OLLAMA_NOPRUNE": "1", "OLLAMA_MODELS": "D:/models"})
        proxies = {k.upper(): v for k, v in env.items() if "PROXY" in k.upper()}
        self.assertEqual(proxies, {"HTTP_PROXY": process.NOWHERE, "HTTPS_PROXY": process.NOWHERE, "NO_PROXY": "127.0.0.1,localhost"})

    def test_a_job_ends_every_process_in_it(self) -> None:
        # The child starts a grandchild, as Ollama does for its model process.
        code = ("import subprocess, sys, time; p = subprocess.Popen([sys._base_executable, '-c', 'import time; time.sleep(60)']);"
                "print(p.pid, flush=True); time.sleep(60)")
        child = process.start([sys._base_executable, "-c", code], dict(os.environ), 0, stdout=subprocess.PIPE)  # type: ignore[attr-defined]
        self.addCleanup(child.stop)
        assert child.popen.stdout
        grandchild = int(child.popen.stdout.readline())
        self.addCleanup(child.popen.stdout.close)
        from app.db.commands import process_alive
        self.assertTrue(child.alive() and process_alive(grandchild))
        child.stop()
        deadline = time.monotonic() + 5
        while process_alive(grandchild) and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertFalse(child.alive() or process_alive(grandchild))
        child.stop()  # harmless


@unittest.skipUnless(os.environ.get("TN_MODEL_TESTS") == "1", "set TN_MODEL_TESTS=1 to start the real Ollama")
class RealRuntimeTests(unittest.TestCase):
    def test_the_real_runtime_passes_every_check_and_leaves_nothing_behind(self) -> None:
        runtime = ModelRuntime()
        self.addCleanup(runtime.stop)
        client = runtime.ready(limit=90)
        self.assertIs(runtime.state(), State.READY)
        text = client.complete([{"role": "user", "content": "Answer with the JSON {\"ok\": true}"}],
                               {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}, limit=30)
        self.assertIn("ok", json.loads(text))
        runtime.stop()
        with self.assertRaises(OSError):
            http.client.HTTPConnection("127.0.0.1", client.port, timeout=2).connect()

    def test_a_runtime_that_dies_is_noticed_and_started_again(self) -> None:
        runtime = ModelRuntime()
        self.addCleanup(runtime.stop)
        first = runtime.ready(limit=120)
        assert runtime._process is not None
        runtime._process.stop()  # as if Ollama had crashed between two questions
        self.assertIsNot(runtime.state(), State.READY)
        second = runtime.ready(limit=120)
        self.assertIsNot(first, second)
        self.assertIs(runtime.state(), State.READY)

    def test_a_model_that_is_not_installed_is_reported_and_not_replaced(self) -> None:
        content = json.loads(CONFIG_FILE.read_text("utf-8"))
        for model in content["models"]:
            model["model"] += "-missing"
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "models.json"
            file.write_text(json.dumps(content), encoding="utf-8")
            runtime = ModelRuntime(config_file=file)
            self.addCleanup(runtime.stop)
            with self.assertRaises(ModelUnavailable) as caught:
                runtime.ready(limit=60)
        self.assertIs(caught.exception.state, State.MODEL_MISSING)


if __name__ == "__main__":
    unittest.main()
