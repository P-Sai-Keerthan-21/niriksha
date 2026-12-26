"""A stand-in for Ollama: real HTTP on 127.0.0.1, scripted answers, every request kept."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

DIGEST = "a" * 64
CONFIG = {
    "config_version": "C1", "model": "test-model:1b", "digest": DIGEST, "licence": "none",
    "runtime_version": "1.2.3", "think": False,
    "options": {"temperature": 0, "seed": 1, "num_ctx": 8192, "num_predict": 400,
                "presence_penalty": 0, "frequency_penalty": 0, "repeat_penalty": 1, "use_mmap": True},
    "keep_alive": "10m", "evaluated": False,
}


def entry(model_id: str = "test", **changes: object) -> dict[str, object]:
    return {**CONFIG, "id": model_id, "display_name": "Test model", "provider": "ollama", "timeout_s": 60, **changes}


def write_config(folder: Path, **changes: object) -> Path:
    """A registry with one model, which is the default."""
    return write_registry(folder, entry(**changes))


def write_registry(folder: Path, *models: dict[str, object], default: str = "test") -> Path:
    path = folder / "models.json"
    path.write_text(json.dumps({"default": default, "models": models}), encoding="utf-8")
    return path


class FakeOllama:
    """Attributes describe how it behaves; ``replies`` are the model's outputs, in order."""

    def __init__(self) -> None:
        self.version = "1.2.3"
        self.cloud: object = {"cloud": {"disabled": True, "source": "env"}}
        self.models: list[dict[str, Any]] = [{"name": "test-model:1b", "digest": DIGEST}]
        self.loaded = False
        self.replies: list[str | dict[str, Any]] = []
        self.done_reason = "stop"
        self.chat_status = 200
        self.load_status = 200
        self.failing_loads = 0  # so many loads fail before one works
        self.redirect_to: str | None = None
        self.stream: Callable[[], Iterator[bytes]] | None = None  # replaces a normal answer
        self.on_chat: Callable[[], None] = lambda: None
        self.requests: list[tuple[str, Any]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args: object) -> None:
                pass

            def do_GET(self) -> None:
                outer.answer(self, None)

            def do_POST(self) -> None:
                outer.answer(self, json.loads(self.rfile.read(int(self.headers["Content-Length"]))))

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    @property
    def port(self) -> int:
        return self.server.server_address[1]

    @property
    def chats(self) -> list[dict[str, Any]]:
        return [body for path, body in self.requests if path == "/api/chat"]

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def answer(self, http: BaseHTTPRequestHandler, body: Any) -> None:
        self.requests.append((http.path, body))
        if self.redirect_to:
            http.send_response(307)
            http.send_header("Location", self.redirect_to)
            http.send_header("Content-Length", "0")
            http.end_headers()
            return
        if http.path != "/api/chat":
            if http.path == "/api/generate" and self.failing_loads and body["keep_alive"] != 0:
                self.failing_loads -= 1
                self._send(http, 500, {"error": "SECRET-ERROR-TEXT"})
                return
            if http.path == "/api/generate" and self.load_status != 200 and body["keep_alive"] != 0:
                self._send(http, self.load_status, {"error": "SECRET-ERROR-TEXT"})
                return
            if http.path == "/api/generate":
                self.loaded = body["keep_alive"] != 0
            self._send(http, 200, {
                "/api/version": {"version": self.version}, "/api/status": self.cloud,
                "/api/tags": {"models": self.models},
                "/api/ps": {"models": self.models if self.loaded else []},
                "/api/generate": {"done": True},
            }[http.path])
            return
        self.on_chat()
        if self.chat_status != 200:
            self._send(http, self.chat_status, {"error": "SECRET-ERROR-TEXT"})
            return
        http.send_response(200)
        http.end_headers()
        try:
            for part in (self.stream or self._reply)():
                http.wfile.write(part)
                http.wfile.flush()
        except OSError:
            pass  # the client went away, as it does after a timeout

    def _reply(self) -> Iterator[bytes]:
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        text = reply if isinstance(reply, str) else json.dumps(reply)
        for piece in (text[:10], text[10:]):
            yield json.dumps({"message": {"content": piece}, "done": False}).encode() + b"\n"
        yield json.dumps({"message": {"content": ""}, "done": True, "done_reason": self.done_reason}).encode() + b"\n"

    @staticmethod
    def _send(http: BaseHTTPRequestHandler, status: int, body: object) -> None:
        data = json.dumps(body).encode()
        http.send_response(status)
        http.send_header("Content-Length", str(len(data)))
        http.end_headers()
        http.wfile.write(data)


class FakeProcess:
    """Stands for the Ollama process that the launcher starts."""

    def __init__(self, port: int) -> None:
        self.port = port
        self.running = True

    def alive(self) -> bool:
        return self.running

    def stop(self) -> None:
        self.running = False


def stalled() -> Iterator[bytes]:
    yield b""
    time.sleep(3)


def trickling() -> Iterator[bytes]:
    while True:  # never silent, never finished
        yield json.dumps({"message": {"content": " "}, "done": False}).encode() + b"\n"
        time.sleep(0.05)
