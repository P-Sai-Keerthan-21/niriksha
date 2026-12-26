"""Manual end-to-end check: launch the real sidecar the way Electron will.

Run from backend/:  .venv\\Scripts\\python.exe scripts\\check_sidecar.py

It starts and stops the real local cluster and runs only SELECT 1. It refuses
to run if PostgreSQL is already up. The token is compared but never printed.
"""

from __future__ import annotations

import http.client
import json
import queue
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.db.commands import SubprocessRunner  # noqa: E402
from app.db.paths import default_paths  # noqa: E402

failures: list[str] = []


def check(label: str, passed: bool) -> None:
    print(f"{'PASS' if passed else 'FAIL'}  {label}", flush=True)
    if not passed:
        failures.append(label)


def postgres_ready() -> bool:
    exe = str(default_paths().pg_isready)
    args = [exe, "-h", "127.0.0.1", "-p", "55432", "-t", "2"]
    return SubprocessRunner().run(args, timeout=5).returncode == 0


def listening_addresses(port: int) -> set[str]:
    """Every address the process that owns ``port`` listens on, on any port.

    Looked up by port because a venv python.exe is a launcher on Windows, so the
    PID from Popen is not the process that listens.
    """
    out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, check=True).stdout
    rows = [line.split() for line in out.splitlines() if "LISTENING" in line]
    owners = {row[-1] for row in rows if row[1].endswith(f":{port}")}
    return {row[1].rsplit(":", 1)[0] for row in rows if row[-1] in owners}


class Sidecar:
    def __init__(self) -> None:
        self.log = tempfile.TemporaryFile(mode="w+", encoding="utf-8")
        self.process = subprocess.Popen(
            [sys.executable, "-m", "app.server"],
            cwd=BACKEND,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self.log,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
        lines: queue.Queue[str] = queue.Queue()
        threading.Thread(
            target=lambda: lines.put(self.process.stdout.readline()), daemon=True
        ).start()
        try:
            self.ready = json.loads(lines.get(timeout=45))
        except (queue.Empty, ValueError):
            self.process.kill()
            raise SystemExit(f"sidecar did not become ready:\n{self.stderr()}") from None

    def get(self, headers: dict[str, str], path: str = "/health") -> int:
        connection = http.client.HTTPConnection("127.0.0.1", self.ready["port"], timeout=10)
        try:
            connection.request("GET", path, headers=headers)
            return connection.getresponse().status
        finally:
            connection.close()

    def close(self) -> int:
        self.process.stdin.close()
        return self.process.wait(timeout=60)

    def stderr(self) -> str:
        self.log.seek(0)
        return self.log.read()


def main() -> int:
    if postgres_ready():
        print("PostgreSQL is already running; stop it first so ownership can be checked.")
        return 2
    tokens = []
    for launch in (1, 2):
        print(f"--- launch {launch}")
        sidecar = Sidecar()
        token = sidecar.ready["token"]
        tokens.append(token)
        check("correct token accepted", sidecar.get({"X-Sidecar-Token": token}) == 200)
        check("missing token rejected", sidecar.get({}) == 401)
        check("invalid token rejected", sidecar.get({"X-Sidecar-Token": "x" * 43}) == 401)
        unauthenticated = sidecar.get({"X-Sidecar-Token": token}, "/admin/users")
        check("user routes need a login", unauthenticated == 401)
        addresses = listening_addresses(sidecar.ready["port"])
        check(f"listens on 127.0.0.1 only (found {sorted(addresses)})", addresses == {"127.0.0.1"})
        check("closing stdin gives a clean exit", sidecar.close() == 0)
        check("nothing else was written to stdout", sidecar.process.stdout.read() == "")
        check("token absent from logs", token not in sidecar.stderr())
        check("owned PostgreSQL stopped", not postgres_ready())
    check("token changed between launches", tokens[0] != tokens[1])
    print(f"{len(failures)} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
