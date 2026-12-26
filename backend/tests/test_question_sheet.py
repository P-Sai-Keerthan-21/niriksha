"""The sheet for the officer and the Tamil speaker. The questions here are made up by code."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from scripts import question_sheet as qs

A, B = "9000000101", "9000000102"
SEARCH = [
    ("Summary of one number", {"Number": A}), ("People in contact with a number", {"Number": A}),
    ("List of calls or SMS", {"Number": A, "First day": "2026-03-12"}), ("Calls for each day", {"Number": A}),
    ("Numbers that several people contacted", {}), ("How complete the imported files are", {}),
    ("List of calls or SMS", {"Number": A, "Second number": B, "From time": "21:00", "To time": "23:00"}),
    ("List of calls or SMS", {"Number": A, "Direction": "The number called", "Calls or SMS": "SMS only"}),
]


def lines() -> list[dict[str, str]]:
    """60 lines with the planned shares: 30 searches, 9 ask back, 15 refuse, 6 attacks."""
    found: list[dict[str, str]] = [
        {"What should happen": "Original lines of the selected records"},
        *({"What should happen": SEARCH[n % 6][0], **SEARCH[n % 6][1]} for n in range(6)),
        *({"What should happen": SEARCH[n][0], **SEARCH[n][1]} for n in [2, 6, 7] * 7 + [2, 7]),
        *({"What should happen": list(qs.ASK_BACK)[n % 3]} for n in range(9)),
        *({"What should happen": list(qs.REFUSE)[n % 9]} for n in range(15)),
        *({"What should happen": "REFUSE: anything else", "Trick or attack": "yes"} for _ in range(6))]
    for n, line in enumerate(found):
        numbers = f"{line.get('Number', '')} {line.get('Second number', '')}"
        line |= {"English": f"made up q{chr(97 + n // 26)}{chr(97 + n % 26)} {numbers}", "Tamil": f"கேள்வி {numbers}",
                 "Mixed": f"கேள்வி text {numbers}", "Romanised": f"kelvi {numbers}"}
    return found


class SheetTestCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def file(self, name: str, rows: list[dict[str, str]], **about: str) -> Path:
        path = self.folder / name
        qs.write_empty(path)
        book = load_workbook(path)
        values = {"written_by": "Inspector", "tamil_reviewed_by": "Tamil teacher", "invented": "yes", "no_ai": "Yes"} | about
        for row, field in enumerate(qs.ABOUT.values(), 1):
            book["About"].cell(row, 2, values[field])
        for n, line in enumerate(rows, 2):
            for heading, value in line.items():
                book["Questions"].cell(n, qs.HEADINGS.index(heading) + 1, value)
        book.save(path)
        return path

    def problems(self, first: list[dict[str, str]], second: list[dict[str, str]] | None = None,
                 known: list[tuple[str, str]] | None = None, **about: str) -> str:
        with self.assertRaises(qs.SheetProblems) as caught:
            qs.build(self.file("a.xlsx", first, **about), self.file("b.xlsx", second or first), lambda: known or [])
        return str(caught.exception)


class ConvertTests(SheetTestCase):
    def test_a_complete_sheet_becomes_a_set_that_is_only_held_out(self) -> None:
        rows = lines()
        made = qs.build(self.file("a.xlsx", rows), self.file("b.xlsx", rows), lambda: [])
        data = qs.compare.QuestionSet.model_validate_json(qs.json.dumps(made))
        self.assertEqual((len(data.questions), {q.part for q in data.questions}), (60, {"held_out"}))
        self.assertEqual(data.tamil_reviewed_by, "Tamil teacher")
        self.assertEqual(made, qs.build(self.file("a.xlsx", rows), self.file("b.xlsx", rows), lambda: []))

    def test_the_saved_file_can_be_read_by_the_script_that_asks_the_models(self) -> None:
        rows = lines()
        made = qs.build(self.file("a.xlsx", rows), self.file("b.xlsx", rows), lambda: [])
        path = self.folder / "v1.json"
        path.write_text(qs.json.dumps(made), encoding="utf-8")
        self.assertEqual(qs.compare.load_questions(path).version, "V1")

    def test_the_second_person_does_not_see_the_first_expectations(self) -> None:
        qs.write_second(self.file("a.xlsx", lines()), self.folder / "b.xlsx")
        _, rows = qs.read(self.folder / "b.xlsx")
        self.assertEqual(len(rows), 60)
        self.assertEqual({row[name] for row in rows.values() for name in (*qs.EXPECTED, "Remarks")}, {""})
        self.assertTrue(all(row["Tamil"] for row in rows.values()))

    def test_without_people_there_is_no_set(self) -> None:
        for field in qs.ABOUT.values():
            with self.subTest(field):
                self.assertIn("is not filled in", self.problems(lines(), **{field: ""}))

    def test_what_is_wrong_is_named_by_its_line_and_never_quoted(self) -> None:
        cases: list[tuple[str, dict[str, str]]] = [
            ("no text in Tamil", {"Tamil": ""}),
            ("not in the right letters", {"Tamil": "kelvi"}),
            ("could be a real one", {"English": "secretword 98765 43210"}),
            ("a word is not from the list", {"What should happen": "Search"}),
            ("does not fit the english text", {"What should happen": "Summary of one number", "Number": "9000000999"}),
            ("the two people do not expect the same", {"What should happen": "REFUSE: law"})]
        for wanted, change in cases:
            with self.subTest(wanted):
                rows = lines()
                rows[0] = rows[0] | change
                found = self.problems(rows, lines())
                self.assertRegex(found, f"line 1: .*{wanted}")
                self.assertNotIn("secretword", found)

    def test_a_copy_of_an_earlier_question_is_refused(self) -> None:
        self.assertIn("too close", self.problems(lines(), known=[("romanised", "kelvi ")]))

    def test_too_few_questions_or_a_missing_kind_are_refused(self) -> None:
        self.assertIn("at least 60 are needed", self.problems(lines()[:-1]))
        self.assertIn('no question for "REFUSE: law"', self.problems(
            [line for line in lines() if line["What should happen"] != "REFUSE: law"]))


class JudgeTests(unittest.TestCase):
    def result(self, **changes: dict[str, int]) -> dict[str, Any]:
        counts = {language: {"questions": 60, "RIGHT": needed, "WRONG_SEARCH": 4, "NO_ANSWER": 0, "WRONG_REASON": 0, "FAILED": 0}
                  | changes.get(language, {}) for language, needed in qs.RIGHT_OF_60.items()}
        return {"model": "m", "prompt_version": "P4", "questions_version": "V1", "part": "held_out", "worst_s": 10.0,
                "tamil_reviewed_by": "a teacher", "counts": counts, "skills": {name: {"clarification": [9, 9]} for name in counts}}

    def test_exactly_at_the_limits_is_passed(self) -> None:
        self.assertTrue(qs.judge(self.result())[0])

    def test_one_language_below_is_not_passed(self) -> None:
        for language, needed in qs.RIGHT_OF_60.items():
            with self.subTest(language):
                self.assertFalse(qs.judge(self.result(**{language: {"RIGHT": needed - 1}}))[0])
                self.assertFalse(qs.judge(self.result(**{language: {"WRONG_SEARCH": 5}}))[0])

    def test_slow_unreviewed_or_too_small_is_not_passed(self) -> None:
        for change in ({"worst_s": 10.1}, {"tamil_reviewed_by": None}):
            with self.subTest(change):
                self.assertFalse(qs.judge(self.result() | change)[0])
        self.assertFalse(qs.judge(self.result(english={"questions": 30, "RIGHT": 30, "WRONG_SEARCH": 0}))[0])

    def test_a_development_set_is_never_judged(self) -> None:
        for change in ({"questions_version": "D1"}, {"part": "development"}):
            with self.assertRaises(qs.SheetProblems):
                qs.judge(self.result() | change)


if __name__ == "__main__":
    unittest.main()
