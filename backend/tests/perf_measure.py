"""Measures import and search times over HTTP on a throwaway database.

Not part of the test suite. Run: python -m scripts.test_cluster -m tests.perf_measure <result.json>
Synthetic data only: 100,000 calls, as the official performance requirement names.
"""

from __future__ import annotations

import json
import os
import platform
import statistics
import sys
import time
import unittest
from collections.abc import Callable
from pathlib import Path

from app.investigation.analysis_models import LeadType

from tests import test_auth_integration as base
from tests.test_cdr_import_integration import ImportTests, cdr
from tests.test_query_integration import call

setUpModule = base.setUpModule
ROWS = 100_000
BANK_ROWS = 10_000
REPEAT = 3
RESULT = Path(sys.argv[1]) if len(sys.argv) > 1 else None


class Measure(ImportTests):
    def test_measure(self) -> None:
        def number(n: int) -> str:
            return f"+9190{n % 100_000_000:08}"
        rows = []
        for n in range(ROWS):
            stamp = f"2026-{1 + n // 28 % 3:02}-{1 + n % 28:02} {n * 7 % 24:02}:{n * 13 % 60:02}:{n % 60:02}"
            rows.append(call(number(n % 500), number(1_000 + n * 31 % 9_000), stamp))
        self.put("big.csv", cdr(*rows))
        evidence = self.confirm("big.csv")
        began = time.perf_counter()
        run = self.run_import(evidence)
        seconds = {"import_100000_rows": round(time.perf_counter() - began, 2)}
        self.assertEqual((run["status"], run["rows_read"]), ("SUCCEEDED", ROWS))

        bank = ["Account Number,Transaction Date,Narration,Reference No,Debit,Credit,Balance"]
        for n in range(BANK_ROWS):
            money = f"{1_000 + n % 50 * 100}.00"
            bank.append(f"00011122{n % 5:04},2026-{1 + n // 28 % 3:02}-{1 + n % 28:02} {n * 7 % 24:02}:{n * 13 % 60:02}:{n % 60:02},"
                        f"TRANSFER,SYN{n:07},{money if n % 2 else ''},{'' if n % 2 else money},{n}.00")
        self.put("bank.csv", "\n".join(bank) + "\n")
        second = self.confirm("bank.csv")
        began = time.perf_counter()
        paid = self.run_import(second)
        seconds["import_10000_payments"] = round(time.perf_counter() - began, 2)
        self.assertEqual((paid["status"], paid["rows_imported"]), ("SUCCEEDED", BANK_ROWS), paid)

        def timed(name: str, work: Callable[[], object]) -> None:
            laps = []
            for _ in range(REPEAT):
                start = time.perf_counter()
                work()
                laps.append(time.perf_counter() - start)
            seconds[name] = round(statistics.median(laps), 3)
            seconds[f"{name}_slowest"] = round(max(laps), 3)
        base_url = f"/cases/{self.case}"
        one = number(7)
        for name, method, path, body in (  # each stops at the limit of 60 seconds
                ("number_summary", "POST", "/queries/number-summary", {"number": one}), ("contacts", "POST", "/queries/contacts", {"number": one}),
                ("shared_numbers", "POST", "/queries/shared-numbers", {"start": "2026-01-01T00:00"}), ("profile", "POST", "/profile", {"number": one}),
                *((f"lead_{kind.lower()}", "POST", "/indicators", {"types": [kind.value], "rules": {}}) for kind in LeadType),
                ("all_leads", "POST", "/indicators", {"rules": {}}), ("timeline_page", "POST", "/timeline", {"limit": 100}),
                ("case_summary", "GET", "/summary", {}), ("next_steps", "GET", "/guidance", {})):
            try:
                timed(name, lambda: self.expect(200, self.io, method, base_url + path, **body))  # noqa: B023
            except AssertionError:
                seconds[name] = 60.0
            print(name, seconds[name], flush=True)
        timed("report_docx_and_pdf", lambda: self.expect(201, self.io, "POST", base_url + "/documents", template="CASE_REPORT"))
        result = {"rows": ROWS, "bank_rows": BANK_ROWS, "file_bytes": (self.folder / "big.csv").stat().st_size, "repeats": REPEAT, "median_seconds": seconds,
                  "rows_rejected": run["rows_rejected"],
                  "computer": {"system": platform.platform(), "processor": platform.processor(), "logical_cores": os.cpu_count(), "python": platform.python_version()}}
        assert RESULT is not None
        RESULT.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if RESULT is None:
        sys.exit("usage: python -m scripts.test_cluster -m tests.perf_measure <result.json>")
    unittest.main(argv=sys.argv[:1])
