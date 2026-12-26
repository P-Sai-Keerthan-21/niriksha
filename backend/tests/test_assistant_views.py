"""Which requests open a screen instead of a search. No database, no model."""

from __future__ import annotations

import unittest

from app.assistant.views import View, view_for


class ViewTests(unittest.TestCase):
    def test_requests_that_open_a_screen(self) -> None:
        for question, view in (
                ("What should I do next?", View.NEXT_STEPS), ("Suggest next steps", View.NEXT_STEPS), ("அடுத்த படி என்ன?", View.NEXT_STEPS),
                ("Summarise this case", View.SUMMARY), ("Give me the case summary", View.SUMMARY), ("வழக்கின் சுருக்கம்", View.SUMMARY),
                ("Which sections apply here?", View.LEGAL), ("சட்டப் பிரிவுகள் என்ன", View.LEGAL),
                ("Draft a letter to the bank", View.DOCUMENTS), ("Generate a report", View.DOCUMENTS), ("Draft a letter about 9000000001", View.DOCUMENTS),
                ("Show suspicious activity", View.LEADS), ("Is this seen in other cases?", View.LINKS), ("Show the timeline", View.TIMELINE)):
            with self.subTest(question):
                self.assertIs(view_for(question), view)

    def test_searches_stay_searches(self) -> None:
        for question in ("How many calls did 9000000001 have?", "Who called 9000000001 last week?", "Only incoming calls", "Show the supporting records",
                         "summary of 9000000001", "9000000001 suspicious calls at 10 pm to 5 am", "Explain the result in Tamil", "Which numbers are shared?",
                         "எத்தனை அழைப்புகள்", "Who contacted him most in March 2026?"):
            with self.subTest(question):
                self.assertIsNone(view_for(question))

    def test_no_benchmark_question_changes_its_path_silently(self) -> None:
        """A request for a screen was refused by the assistant before; no search may be lost."""
        import json
        from pathlib import Path
        found = []
        for path in (Path(__file__).resolve().parents[1]).rglob("*questions*.json*"):
            if ".venv" in path.parts:
                continue
            text = path.read_text(encoding="utf-8")
            rows = [json.loads(line) for line in text.splitlines() if line.strip()] if path.suffix == ".jsonl" else json.loads(text)
            rows = rows if isinstance(rows, list) else next((v for v in rows.values() if isinstance(v, list)), [])
            for row in rows:
                if isinstance(row, dict) and isinstance(row.get("question"), str) and (view := view_for(row["question"])):
                    found.append((row["question"], view, row.get("expected")))
        self.assertEqual([f for f in found if isinstance(f[2], dict) and f[2].get("outcome", "").startswith("ANSWER")], [])


if __name__ == "__main__":
    unittest.main()
