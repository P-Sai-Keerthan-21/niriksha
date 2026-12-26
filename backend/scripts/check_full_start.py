"""The whole program from its own start to its own end, with a database made for this check.

    .venv\\Scripts\\python.exe -m scripts.check_full_start [--offline] [folder for pictures]

Unlike tests/test_desktop_integration.py, Electron starts the real backend here, the
backend starts PostgreSQL and Ollama, and closing the window has to end all of them.
Build first: npm run build:dev in desktop/. Uses a temporary folder and invented data;
it stops before it makes anything if the port of the database is in use.

Meanwhile it looks several times a second which addresses these programs are connected
to. Very short connections can be missed, so this supports the run without a network
(docs/testing/OFFLINE_CHECK.md); it does not replace it. With --offline it refuses to
start while this computer has a way to the internet, looks again at the end, and saves
what it found in build/full-start/offline-result.txt.
"""

from __future__ import annotations

import ctypes
import ipaddress
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

from app.auth.passwords import Passwords
from app.auth.users import insert_user
from app.db import admin
from app.db.credentials import load_protected_secret
from app.db.lifecycle import PostgresLifecycle
from app.db.paths import default_paths
from app.investigation.access import Role
from scripts import make_demo_data
from scripts.test_cluster import BACKEND, MARKER, port_in_use

DESKTOP = BACKEND.parent / "desktop"
# Made up, and only for the database that is deleted at the end.
PASSWORD = "synthetic lamp river 42"


class _Entry(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
        ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
        ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
        ("name", wintypes.WCHAR * 260)]


def processes() -> dict[int, tuple[int, str]]:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = kernel32.Process32NextW.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(_Entry)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot, entry, found = kernel32.CreateToolhelp32Snapshot(2, 0), _Entry(), {}
    entry.size = ctypes.sizeof(entry)
    more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
    while more:
        found[entry.pid] = (entry.parent, entry.name)
        more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    kernel32.CloseHandle(snapshot)
    return found


class Watcher(threading.Thread):
    """Collects every address outside this computer that one of our programs uses."""

    def __init__(self, root: int) -> None:
        super().__init__(daemon=True)
        self.ours, self.names, self.outside, self.open = {root}, set(), set(), set()
        self.looks, self.done = 0, threading.Event()

    def run(self) -> None:
        while not self.done.wait(0.2):
            running = processes()
            while new := {p for p, (parent, _) in running.items() if parent in self.ours} - self.ours:
                self.ours |= new
            self.names |= {running[p][1] for p in self.ours if p in running}
            rows = subprocess.run(["netstat", "-ano"], capture_output=True, text=True).stdout.splitlines()
            for row in (line.split() for line in rows):
                if len(row) < 4 or not row[-1].isdigit() or int(row[-1]) not in self.ours:
                    continue
                program = running.get(int(row[-1]), (0, "?"))[1]
                if row[0] == "TCP" and row[3] == "LISTENING":
                    if not _local(row[1]):
                        self.open.add(f"{program} listens on {row[1]}")
                elif row[0] == "TCP" and not _local(row[2]):
                    self.outside.add(f"{program} -> {row[2]} {row[3]}")
            self.looks += 1


def _local(address: str) -> bool:
    return ipaddress.ip_address(address.rsplit(":", 1)[0].strip("[]").split("%")[0]).is_loopback


def network_is_on() -> bool:
    """Whether Windows knows a way to other computers. Choosing the way sends nothing."""
    for family, address in ((socket.AF_INET, "192.0.2.1"), (socket.AF_INET6, "2001:db8::1")):  # reserved for examples
        with socket.socket(family, socket.SOCK_DGRAM) as probe:
            try:
                probe.connect((address, 9))
                return True
            except OSError:
                pass
    return False


def main() -> int:
    arguments = sys.argv[1:]
    offline = "--offline" in arguments
    arguments = [one for one in arguments if one != "--offline"]
    if port_in_use():
        raise SystemExit("the port of the database is in use. Close NIRIKSHA first. Nothing was started")
    if offline and network_is_on():
        raise SystemExit("the network is still on. Switch on flight mode and pull out the cable. Nothing was started")
    results = BACKEND / "build" / "full-start"
    shots = Path(arguments[0]).resolve() if arguments else results
    with tempfile.TemporaryDirectory(prefix="niriksha-tests-", ignore_cleanup_errors=True) as raw:
        folder = Path(raw)
        (folder / MARKER).touch()
        env = {k: v for k, v in os.environ.items() if k != "TN_PG_INTEGRATION"} | {
            "LOCALAPPDATA": raw, "TN_PROGRAMS": os.environ["LOCALAPPDATA"], "PYTHONUTF8": "1"}
        subprocess.run([sys.executable, "-m", "app.db.admin", "first-run"], cwd=BACKEND, env=env, check=True)
        _add_users(folder)
        make_demo_data.main(folder / "data")
        started = time.monotonic()
        run = subprocess.Popen(
            ["node", str(DESKTOP / "node_modules" / "@playwright" / "test" / "cli.js"), "test", "--project=full"],
            cwd=DESKTOP, env=env | {
                "TN_TEST_FULL": "1", "TN_DEV_NODE": sys.executable, "TN_SHOTS": str(shots),
                "TN_DEV_SIDECAR": str(BACKEND / "tests" / "desktop_sidecar.py"),
                "TN_TEST_DATA": str(folder / "data"), "TN_TEST_PASSWORD": PASSWORD})
        watcher = Watcher(run.pid)
        watcher.start()
        code = run.wait(600)
        time.sleep(1)
        left = {f"{name} ({pid})" for pid, (_, name) in processes().items()
                if pid in watcher.ours and name.lower() in ("postgres.exe", "ollama.exe", "python.exe", "electron.exe")}
        watcher.done.set()
        watcher.join(10)
        checks = {
            "every step in the window passed": code == 0,
            "the programs were seen": {"postgres.exe", "ollama.exe", "electron.exe", "python.exe"} <= watcher.names,
            "no connection to another computer was seen": not watcher.outside,
            "nothing listened for other computers": not watcher.open,
            "every program ended with the window": not left and not port_in_use(),
        }
        if offline:
            checks["the network was off at the start and at the end"] = not network_is_on()
        report = [f"{datetime.now():%Y-%m-%d %H:%M}, {'without' if offline else 'with'} a network"]
        report += [f"{'PASS' if good else 'FAIL'}  {text}" for text, good in checks.items()]
        report += [f"{watcher.looks} looks in {time.monotonic() - started:.0f} s; programs: {sorted(watcher.names)}"]
        report += [f"      {line}" for line in sorted(watcher.outside | watcher.open | left)]
        print("\n".join(report))
        if offline:
            results.mkdir(parents=True, exist_ok=True)
            with (results / "offline-result.txt").open("a", encoding="utf-8") as file:
                file.write("\n".join(report) + "\n\n")
        if port_in_use():  # never leave our server behind; the folder is ours
            PostgresLifecycle(default_paths(local_app_data=folder)).shutdown()
    return 0 if all(checks.values()) else 1


def _add_users(folder: Path) -> None:
    """An administrator and two officers, as the administrator would add them."""
    paths = default_paths(local_app_data=folder)
    owner, access = load_protected_secret(paths.owner_secret_file), admin.AppAccess(paths.app_secret_file)
    lifecycle = PostgresLifecycle(paths)
    if not lifecycle.start().owned:
        raise SystemExit("another server took the port of the database")
    try:
        admin.create_admin(owner, access, "admin.test", "Synthetic Admin", PASSWORD)
        with admin.owner_connection(owner, access.database) as db, db.transaction():
            for name in ("officer.one", "officer.two"):
                insert_user(db, name, "Synthetic Officer", Role.INVESTIGATOR, Passwords().hash(PASSWORD), must_change=False)
    finally:
        lifecycle.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
