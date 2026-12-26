"""Every backend test, in several processes, with one result at the end.

    .venv\\Scripts\\python.exe -m scripts.run_tests            all tests
    .venv\\Scripts\\python.exe -m scripts.run_tests ocr chat    only modules with these words

Tests with a database get a new server in a temporary folder (scripts/test_cluster.py),
where every module makes and drops its own database. The real one is never used.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from scripts.test_cluster import cluster

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "build" / "test-logs"
WORKERS = 4
# It checks the server's own settings, which the other modules change while they run.
ALONE = {"test_app_role_integration"}


def run(module: str, env: dict[str, str]) -> tuple[str, int, str, float]:
    started = time.monotonic()
    done = subprocess.run(
        [sys.executable, "-m", "unittest", f"tests.{module}"], cwd=ROOT, text=True,
        env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    (LOGS / f"{module}.log").write_text(done.stdout, encoding="utf-8")
    return module, done.returncode, done.stdout, time.monotonic() - started


def main() -> int:
    modules = [p.stem for p in sorted((ROOT / "tests").glob("test_*.py"))]
    if words := sys.argv[1:]:
        modules = [m for m in modules if any(word in m for word in words)]
    plain = {k: v for k, v in os.environ.items() if k != "TN_PG_INTEGRATION"} | {"PYTHONUTF8": "1"}
    if not any(needs_database(m) for m in modules):
        return run_all(modules, plain, plain)
    with cluster() as env:
        return run_all(modules, plain, env)


def needs_database(module: str) -> bool:
    return module.endswith("_integration")


def run_all(modules: list[str], plain: dict[str, str], database: dict[str, str]) -> int:
    LOGS.mkdir(parents=True, exist_ok=True)

    def one(module: str) -> tuple[str, int, str, float]:
        return run(module, database if needs_database(module) else plain)
    # The long ones first, so that no process waits for one at the end.
    modules.sort(key=lambda m: not needs_database(m))
    started = time.monotonic()
    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(one, [m for m in modules if m not in ALONE]))
    results += [one(m) for m in modules if m in ALONE]
    total = skipped = 0
    broken = []
    for module, code, output, seconds in sorted(results, key=lambda r: -r[3]):
        count = int(found[1]) if (found := re.search(r"^Ran (\d+) tests?", output, re.M)) else 0
        total += count
        skipped += int(found[1]) if (found := re.search(r"skipped=(\d+)", output)) else 0
        if code or not count:
            broken.append(module)
        print(f"{'FAILED' if code else 'ok':7}{count:4} tests {seconds:6.1f} s  {module}")
        for line in re.findall(r"^(?:FAIL|ERROR): .*$", output, re.M):
            print(f"         {line}")
    print(f"\nTOTAL {total} tests, {skipped} skipped, {len(broken)} modules with failures, "
          f"{time.monotonic() - started:.0f} s")
    return 1 if broken else 0


if __name__ == "__main__":
    raise SystemExit(main())
