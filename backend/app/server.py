"""Sidecar process entry point: ``python -m app.server``.

Contract with the parent process (Electron main, later):
* stdout is a private pipe. Once ready, the sidecar writes one JSON line with
  the port and token, and nothing else. Logs go to stderr.
* stdin is a pipe the parent keeps open. Closing it, or the parent dying, asks
  for a graceful shutdown. Windows has no SIGTERM, and Node's child.kill()
  terminates the process without any cleanup.
* Exit codes: 0 clean, 1 PostgreSQL did not stop, 2 stdout is not a private
  pipe, 3 startup failed or interrupted from a console, 4 another process of
  this application is already using the database, 5 the database has to be set
  up or updated first (app.db.admin first-run).
"""

from __future__ import annotations

import json
import logging
import os
import socket
import sys
import threading
from collections.abc import Callable
from typing import TextIO

import uvicorn

from app import network_guard
from app.api import API_HOST, create_app
from app.db.credentials import SecretValue
from app.db.errors import InstanceLocked
from app.db.instance_lock import instance_lock
from app.db.lifecycle import PostgresLifecycle
from app.db.paths import PostgresPaths, default_paths
from app.log_safety import ExceptionTextFilter
from app.runtime import SidecarRuntime
from app.security import new_launch_token

logger = logging.getLogger("tn.server")

DRAIN_SECONDS = 10


def open_listener() -> socket.socket:
    """Bind a free loopback port that no other process can share."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if sys.platform == "win32":
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind((API_HOST, 0))
    except OSError:
        listener.close()
        raise
    return listener


def announce(stream: TextIO, port: int, token: SecretValue) -> None:
    """Hand the port and token to the parent. The only place the token is written."""
    message = {"event": "ready", "host": API_HOST, "port": port, "token": token.reveal()}
    stream.write(json.dumps(message) + "\n")
    stream.flush()


def on_stdin_closed(callback: Callable[[], None]) -> None:
    """Run ``callback`` when the parent closes our stdin or exits."""

    def watch() -> None:
        try:
            while os.read(0, 4096):
                pass
        except OSError:
            pass
        logger.info("parent closed the control pipe; shutting down")
        callback()

    threading.Thread(target=watch, name="parent-watch", daemon=True).start()


class _Server(uvicorn.Server):
    """uvicorn server that reports when it is listening and startup is complete."""

    def __init__(self, config: uvicorn.Config, on_ready: Callable[[], None]) -> None:
        super().__init__(config)
        self._on_ready = on_ready

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets=sockets)
        if self.started:
            self._on_ready()


def main(stdout: TextIO | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stderr,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    for handler in logging.getLogger().handlers:
        handler.addFilter(ExceptionTextFilter())
    stdout = stdout if stdout is not None else sys.stdout
    if stdout is None or stdout.isatty():
        logger.error("stdout must be a private pipe; refusing to print the launch token")
        return 2

    network_guard.install()
    paths = default_paths()
    try:
        with instance_lock(paths.lock_file):
            return _serve(paths, stdout)
    except InstanceLocked as exc:
        logger.error("%s", exc)
        return 4


def _serve(paths: PostgresPaths, stdout: TextIO) -> int:
    token = new_launch_token()
    runtime = SidecarRuntime(PostgresLifecycle(paths), paths.app_secret_file)
    listener = open_listener()

    def ready() -> None:
        announce(stdout, listener.getsockname()[1], token)
        on_stdin_closed(lambda: setattr(server, "should_exit", True))

    server = _Server(
        uvicorn.Config(
            create_app(runtime, token),
            log_config=None,
            access_log=False,
            server_header=False,
            timeout_graceful_shutdown=DRAIN_SECONDS,
        ),
        on_ready=ready,
    )
    try:
        server.run(sockets=[listener])
    except KeyboardInterrupt:
        pass
    except SystemExit:  # uvicorn, when the startup failed
        if not runtime.needs_setup:
            raise
    finally:
        # Normally already done by the lifespan; this covers every other way out.
        clean = runtime.stop()
        listener.close()
    if runtime.needs_setup and clean:
        return 5
    return 0 if clean else 1


if __name__ == "__main__":
    sys.exit(main())
