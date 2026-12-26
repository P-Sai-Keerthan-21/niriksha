"""The only module that speaks to the model runtime. Replace it to use another runtime.

Requests go straight to 127.0.0.1: http.client knows neither proxies nor redirects.
Errors carry no text from the runtime, because that text can repeat a question.
"""

from __future__ import annotations

import http.client
import io
import json
import select
import socket
import threading
import time
from collections.abc import Buffer, Callable, Iterator
from contextlib import contextmanager
from typing import Any

from app.assistant.config import ModelConfig
from app.assistant.process import HOST

Message = dict[str, str]
MAX_RESPONSE = 1_000_000
_PER_MESSAGE = 16  # tokens that the chat format adds around a message


class ModelFailed(Exception):
    """The runtime did not answer as expected."""


class TooSlow(ModelFailed):
    """The time limit passed."""


class Cancelled(ModelFailed):
    """The officer stopped the question."""


class BadOutput(Exception):
    """The model answered, but the answer cannot be used."""


class PromptTooLong(Exception):
    """The runtime would silently drop a part of this prompt."""


class OllamaClient:
    def __init__(self, port: int, config: ModelConfig) -> None:
        self.port = port
        self.config = config
        self._cancelled = threading.Event()

    def cancel(self) -> None:
        """Ends the answer that is being read, from another thread."""
        self._cancelled.set()

    def reset(self) -> None:
        self._cancelled.clear()

    # ----- checks ---------------------------------------------------------

    def version(self, limit: float) -> object:
        return self._call("GET", "/api/version", None, limit).get("version")

    def cloud_is_off(self, limit: float) -> bool:
        cloud = self._call("GET", "/api/status", None, limit).get("cloud")
        return isinstance(cloud, dict) and cloud.get("disabled") is True

    def installed_model(self, limit: float) -> dict[str, Any] | None:
        return self._find("/api/tags", limit)

    def is_loaded(self, limit: float) -> bool:
        return self.loaded_model(limit) is not None

    def loaded_model(self, limit: float) -> dict[str, Any] | None:
        """With the memory it uses, in ``size`` and ``size_vram``."""
        return self._find("/api/ps", limit)

    # ----- work -----------------------------------------------------------

    def load(self, limit: float) -> None:
        self._generate(self.config.keep_alive, limit)

    def unload(self, limit: float) -> None:
        self._generate(0, limit)

    def complete(self, messages: list[Message], schema: dict[str, Any], limit: float) -> str:
        """The model's whole answer, or an exception; never a part of it."""
        options = self.config.options
        # A token covers at least one byte, so this never underestimates.
        needed = options.num_predict + sum(
            len(m["content"].encode()) + _PER_MESSAGE for m in messages)
        if needed > options.num_ctx:
            raise PromptTooLong("the prompt may not fit into the model's context")
        body = {
            "model": self.config.model, "messages": messages, "format": schema, "stream": True,
            "think": self.config.think, "options": options.model_dump(),
            "keep_alive": self.config.keep_alive,
        }
        text = []
        with self._open("POST", "/api/chat", body, limit) as response:
            size = 0
            while line := response.readline(MAX_RESPONSE):
                size += len(line)
                if size > MAX_RESPONSE:
                    raise ModelFailed("the runtime sent too much")
                part = _json(line)
                if "error" in part:
                    raise ModelFailed("the runtime reported an error")
                text.append(str(part.get("message", {}).get("content", "")))
                if part.get("done") is True:
                    if part.get("done_reason") != "stop":
                        raise BadOutput("the answer was cut off")
                    return "".join(text)
        raise ModelFailed("the answer ended early")

    # ----- helpers --------------------------------------------------------

    def _generate(self, keep_alive: str | int, limit: float) -> None:
        # Without a prompt this only loads or unloads.
        self._call("POST", "/api/generate", {
            "model": self.config.model, "keep_alive": keep_alive, "stream": False,
            "options": self.config.options.model_dump()}, limit)

    def _find(self, path: str, limit: float) -> dict[str, Any] | None:
        models = self._call("GET", path, None, limit).get("models")
        return next((m for m in models or [] if m.get("name") == self.config.model), None)

    def _call(self, method: str, path: str, body: object, limit: float) -> dict[str, Any]:
        with self._open(method, path, body, limit) as response:
            return _json(response.read(MAX_RESPONSE))

    @contextmanager
    def _open(
        self, method: str, path: str, body: object, limit: float
    ) -> Iterator[http.client.HTTPResponse]:
        limit = max(limit, 0.01)
        deadline = time.monotonic() + limit

        def check() -> None:
            if self._cancelled.is_set():
                raise Cancelled("the question was stopped")
            if time.monotonic() >= deadline:
                raise TooSlow("the model took too long")

        connection = http.client.HTTPConnection(HOST, self.port, timeout=limit)
        sock: socket.socket | None = None
        try:
            check()
            connection.connect()
            sock = connection.sock
            connection.sock = _Watched(sock, check)
            connection.request(
                method, path, None if body is None else json.dumps(body).encode(),
                {"Content-Type": "application/json"})
            response = connection.getresponse()
            if response.status != 200:
                raise ModelFailed(f"the runtime answered with status {response.status}")
            yield response
        except TimeoutError:
            raise TooSlow("the model took too long") from None
        except (OSError, http.client.HTTPException, ValueError):
            raise ModelFailed("the runtime could not be reached") from None
        finally:
            # Also stops the work of the runtime if it is still answering.
            connection.close()
            if sock is not None:
                sock.close()


class _Watched:
    """A connection whose every wait can be ended. Closing or shutting a socket down in
    another thread does not wake a waiting read on Windows, so the read looks up itself."""

    def __init__(self, sock: socket.socket, check: Callable[[], None]) -> None:
        self._sock = sock
        self._check = check

    def sendall(self, data: Buffer) -> None:
        self._sock.sendall(data)

    def makefile(self, _mode: str) -> io.BufferedReader:
        return io.BufferedReader(_Reader(self._sock, self._check))

    def close(self) -> None:
        """The response may still be read; ``_open`` closes the socket."""


class _Reader(io.RawIOBase):
    def __init__(self, sock: socket.socket, check: Callable[[], None]) -> None:
        self._sock = sock
        self._check = check

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Buffer) -> int:
        while True:
            self._check()
            if select.select([self._sock], [], [], 0.1)[0]:
                return self._sock.recv_into(buffer)


def _json(data: bytes) -> dict[str, Any]:
    try:
        value = json.loads(data)
    except ValueError:
        raise ModelFailed("the runtime sent something unexpected") from None
    if not isinstance(value, dict):
        raise ModelFailed("the runtime sent something unexpected")
    return value
