"""Lists the network connections of the whole application while it runs.

    .venv\\Scripts\\python.exe scripts\\watch_connections.py <seconds> <result.json>

Reads Windows' own table (netstat) again and again for the window, the backend, PostgreSQL and
the Ollama process that the program starts. The user's own Ollama in the tray is left out.
Very short connections between two looks can be missed.
"""

from __future__ import annotations

import ipaddress
import json
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2].name
LIST = ("Get-CimInstance Win32_Process | Where-Object Name -match "
        "'^(electron|python|ollama|ollama app|llama-server|postgres)\\.exe$' | "
        "Select-Object ProcessId,ParentProcessId,Name,CommandLine | ConvertTo-Json -Compress")


def programs() -> dict[int, str]:
    done = subprocess.run(["powershell", "-NoProfile", "-Command", LIST],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
    found = json.loads(done.stdout or "[]")
    rows = {p["ProcessId"]: p for p in (found if isinstance(found, list) else [found])}
    tray = {pid for pid, p in rows.items() if p["Name"] == "ollama app.exe"}
    ours = {}
    for pid, p in rows.items():
        parents = {pid, p["ParentProcessId"], rows.get(p["ParentProcessId"], {}).get("ParentProcessId")}
        project = PROJECT in (p["CommandLine"] or "") or "tests" in (p["CommandLine"] or "")
        if not parents & tray and (p["Name"] != "python.exe" or project):
            ours[pid] = p["Name"]
    return ours


def main() -> int:
    until, target = time.monotonic() + float(sys.argv[1]), Path(sys.argv[2])
    seen: dict[str, set[str]] = defaultdict(set)
    listening: dict[str, set[str]] = defaultdict(set)
    looks, refreshed, known = 0, 0.0, {}
    while time.monotonic() < until:
        if time.monotonic() - refreshed > 3:
            known, refreshed = known | programs(), time.monotonic()
        table = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, errors="replace").stdout
        for line in table.splitlines():
            part = line.split()
            if len(part) < 4 or part[0] not in ("TCP", "UDP") or not part[-1].isdecimal():
                continue
            name = known.get(int(part[-1]))
            if name is None:
                continue
            if part[0] == "UDP" or part[3] == "LISTENING":
                listening[name].add(part[1].rsplit(":", 1)[0])
            else:
                seen[name].add(part[2].rsplit(":", 1)[0])
        looks += 1
        time.sleep(0.3)

    def outside(address: str) -> bool:
        plain = address.strip("[]").split("%")[0]
        return plain not in ("*", "0.0.0.0", "::") and not ipaddress.ip_address(plain).is_loopback

    result = {"looks": looks, "connected_to": {k: sorted(v) for k, v in seen.items()},
              "listening_on": {k: sorted(v) for k, v in listening.items()},
              "outside": sorted({f"{k} {a}" for k, v in seen.items() for a in v if outside(a)})}
    target.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 1 if result["outside"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
