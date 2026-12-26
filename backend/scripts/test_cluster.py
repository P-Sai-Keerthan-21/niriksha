"""A PostgreSQL server only for tests, with its own data folder and its own passwords.

    .venv\\Scripts\\python.exe -m scripts.test_cluster -m tests.perf_measure result.json

Creates a new server in a temporary folder, starts it, runs the Python command, stops
the server and removes the folder. LOCALAPPDATA points to that folder for every program
of the test, so none of them finds the real data folder or the real passwords.

It uses the port of the real server, because the program accepts no other one. If that
port is in use, it stops before it makes anything.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.db.lifecycle import PostgresLifecycle
from app.db.paths import PG_HOST, PG_PORT, default_paths

BACKEND = Path(__file__).resolve().parents[1]
MARKER = "NIRIKSHA-TESTS-ONLY"


def require_test_cluster() -> None:
    """Called when a database test is loaded, before it can connect to anything."""
    if not (Path(os.environ.get("LOCALAPPDATA", "")) / MARKER).is_file():
        raise RuntimeError(
            "database tests never use the real data folder; run them with "
            "'python -m scripts.run_tests' or 'python -m scripts.test_cluster'")


def port_in_use() -> bool:
    with socket.socket() as probe:
        probe.settimeout(2)
        return probe.connect_ex((PG_HOST, PG_PORT)) == 0


@contextmanager
def cluster() -> Iterator[dict[str, str]]:
    """Yields the environment in which the tests have to run."""
    if port_in_use():
        raise SystemExit(f"port {PG_PORT} is in use. Close NIRIKSHA first. Nothing was started")
    with tempfile.TemporaryDirectory(prefix="niriksha-tests-", ignore_cleanup_errors=True) as raw:
        (Path(raw) / MARKER).touch()
        env = os.environ | {
            "LOCALAPPDATA": raw, "TN_PROGRAMS": os.environ["LOCALAPPDATA"],  # Ollama is there
            "TN_PG_INTEGRATION": "1", "PYTHONUTF8": "1"}
        made = subprocess.run([sys.executable, "-m", "app.db.admin", "first-run"], cwd=BACKEND, env=env)
        if made.returncode:
            raise SystemExit("the test server could not be created")
        # Held open here: a test module would stop the server as soon as it is done with it.
        lifecycle = PostgresLifecycle(default_paths(local_app_data=Path(raw)))
        try:
            if not lifecycle.start().owned:
                raise SystemExit(f"another server took port {PG_PORT}; no test was run")
            yield env
        finally:
            lifecycle.shutdown()


def main() -> int:
    if len(sys.argv) < 2:
        raise SystemExit("usage: python -m scripts.test_cluster <arguments for python>")
    with cluster() as env:
        return subprocess.run([sys.executable, *sys.argv[1:]], cwd=BACKEND, env=env).returncode


if __name__ == "__main__":
    raise SystemExit(main())
