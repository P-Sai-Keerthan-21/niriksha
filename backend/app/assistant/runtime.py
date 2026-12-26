"""Keeps the selected model ready, and refuses everything else.

Nothing starts until the assistant is first used. Before the first question, the
runtime must have the expected version, report its cloud features as off, and hold
exactly the selected model with its recorded digest. There is no fallback to another model or address.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from collections.abc import Callable
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from app.assistant.config import CONFIG_FILE, ConfigInvalid, ModelConfig, Registry, load_registry
from app.assistant.model_client import BadOutput, ModelFailed, OllamaClient, TooSlow
from app.assistant.process import free_memory, launch

logger = logging.getLogger("tn.assistant")


class State(StrEnum):
    READY = "READY"
    NOT_LOADED = "NOT_LOADED"
    LOADING = "LOADING"
    NOT_CONFIGURED = "NOT_CONFIGURED"
    RUNTIME_UNAVAILABLE = "RUNTIME_UNAVAILABLE"
    RUNTIME_NOT_APPROVED = "RUNTIME_NOT_APPROVED"
    CLOUD_NOT_DISABLED = "CLOUD_NOT_DISABLED"
    MODEL_MISSING = "MODEL_MISSING"
    MODEL_NOT_APPROVED = "MODEL_NOT_APPROVED"
    MODEL_LOAD_FAILED = "MODEL_LOAD_FAILED"  # for example not enough memory


class ModelUnavailable(Exception):
    def __init__(self, state: State) -> None:
        super().__init__(f"the assistant is not available: {state}")
        self.state = state


class RunningProcess(Protocol):
    port: int

    def alive(self) -> bool: ...
    def stop(self) -> None: ...


class ModelRuntime:
    def __init__(
        self, config_file: Path = CONFIG_FILE, launcher: Callable[[], RunningProcess] = launch,
        selection: Callable[[], str | None] = lambda: None, models_folder: Path | None = None,
        warm_up: Callable[[OllamaClient], object] = lambda _client: None,
    ) -> None:
        #: One made-up question after loading. The first answer is much slower than the others.
        self._warm_up = warm_up
        self._launcher = launcher
        self._process: RunningProcess | None = None
        self._client: OllamaClient | None = None  # only set after every check has passed
        self._lock = threading.Lock()
        self._closed = False
        self._state = State.NOT_LOADED
        self._config_file = config_file
        #: Which model the administrator chose; None is the default of the registry.
        self.selection = selection
        self._models = models_folder or Path(os.environ.get("OLLAMA_MODELS") or Path.home() / ".ollama" / "models")

    @property
    def config(self) -> ModelConfig | None:
        """The selected model, or None if the configuration or the selection is not valid."""
        try:
            return load_registry(self._config_file).get(self.selection())
        except ConfigInvalid:
            return None

    def registry(self) -> Registry | None:
        try:
            return load_registry(self._config_file)
        except ConfigInvalid:
            return None

    def installed(self, tag: str) -> bool:
        """Whether the model was downloaded, without starting anything. The digest is checked at loading."""
        name, _, version = tag.partition(":")
        return (self._models / "manifests" / "registry.ollama.ai" / "library" / name / (version or "latest")).is_file()

    def state(self) -> State:
        """What the screen shows. Asks the runtime, but never starts anything."""
        if self._state is State.READY and self._loaded_is_not_selected():
            return State.NOT_LOADED
        if self._state is State.READY and not self._usable():
            return State.NOT_LOADED
        return self._state

    def ready(self, limit: float) -> OllamaClient:
        """Start, check and load whatever is needed. Raises if any check fails."""
        deadline = time.monotonic() + limit
        if not self._lock.acquire(timeout=limit):
            raise TooSlow("the model took too long to load")
        try:
            if self._closed:
                raise ModelUnavailable(State.RUNTIME_UNAVAILABLE)
            if self._client is None or not self._alive() or self._loaded_is_not_selected():
                self._state = State.LOADING
                self._start(deadline)
            assert self._client is not None
            if not self._client.is_loaded(_left(deadline)):
                self._state = State.LOADING
                if not self._load(deadline):
                    # Seen with too little free memory: Windows enlarges its page file while
                    # the model loads, sometimes too late. Ollama is started anew, once.
                    self._start(deadline)
                    self._state = State.LOADING
                    if not self._load(deadline):
                        raise ModelUnavailable(State.MODEL_LOAD_FAILED)
                try:
                    self._warm_up(self._client)
                except (ModelFailed, BadOutput):
                    pass  # only the speed of the first answer depends on it
            self._state = State.READY
            return self._client
        except ModelUnavailable as exc:
            self._fail(exc.state)
            raise
        except TooSlow:
            self._fail(State.RUNTIME_UNAVAILABLE)
            raise
        except ModelFailed:
            self._fail(State.RUNTIME_UNAVAILABLE)
            raise ModelUnavailable(State.RUNTIME_UNAVAILABLE) from None
        finally:
            self._lock.release()

    def unload(self) -> None:
        """Free the memory, and with it the model's copy of the last question."""
        with self._lock:
            if self._client is not None and self._alive():
                try:
                    self._client.unload(5)
                except ModelFailed:
                    self._stop_process()

    def stop(self) -> None:
        self._closed = True
        # Not under the lock: this must also end a runtime that is still loading.
        self._stop_process()

    # ----- helpers --------------------------------------------------------

    def _start(self, deadline: float) -> None:
        self._stop_process()
        if self._closed:
            raise ModelUnavailable(State.RUNTIME_UNAVAILABLE)
        config = self.config
        if config is None:
            raise ModelUnavailable(State.NOT_CONFIGURED)
        try:
            self._process = self._launcher()
        except OSError as exc:
            logger.error("the model runtime could not be started: %s", type(exc).__name__)
            raise ModelUnavailable(State.RUNTIME_UNAVAILABLE) from None
        client = OllamaClient(self._process.port, config)
        while True:
            if self._closed or not self._alive():
                raise ModelUnavailable(State.RUNTIME_UNAVAILABLE)
            try:
                version = client.version(_left(deadline))
                break
            except TooSlow:
                raise
            except ModelFailed:
                time.sleep(0.1)
        if version != config.runtime_version:
            raise ModelUnavailable(State.RUNTIME_NOT_APPROVED)
        if not client.cloud_is_off(_left(deadline)):
            raise ModelUnavailable(State.CLOUD_NOT_DISABLED)
        model = client.installed_model(_left(deadline))
        if model is None:
            raise ModelUnavailable(State.MODEL_MISSING)
        if model.get("digest") != config.digest or model.get("remote_host") or model.get(
                "remote_model"):
            raise ModelUnavailable(State.MODEL_NOT_APPROVED)
        self._client = client

    def _load(self, deadline: float) -> bool:
        client, free = self._client, free_memory()
        assert client is not None
        try:
            client.load(_left(deadline))
        except TooSlow:
            raise
        except ModelFailed:
            logger.warning("the model could not be loaded; before that, %.1f GB of memory were free", free / 2**30)
            return False
        return True

    def _loaded_is_not_selected(self) -> bool:
        return self._client is not None and self._client.config != self.config

    def _usable(self) -> bool:
        client = self._client
        if client is None or not self._alive():
            return False
        try:
            return client.is_loaded(2)
        except ModelFailed:
            return False

    def _alive(self) -> bool:
        return self._process is not None and self._process.alive()

    def _fail(self, state: State) -> None:
        logger.error("the assistant is not available: %s", state)
        self._stop_process()
        self._state = state

    def _stop_process(self) -> None:
        self._client = None
        process, self._process = self._process, None
        if process is not None:
            process.stop()
        self._state = State.NOT_LOADED


def _left(deadline: float) -> float:
    left = deadline - time.monotonic()
    if left <= 0:
        raise TooSlow("the model took too long to load")
    return left
