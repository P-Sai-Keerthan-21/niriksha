"""The evaluation set must be answerable, and the scoring must be fair. No model needed."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import re
import tempfile
import unittest
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, get_args
from unittest import mock

from app.assistant.model_client import BadOutput, ModelFailed
from app.assistant.tools import ARGUMENTS, Plan
from scripts import compare_models as compare
from scripts import evaluation_tables
from tests.fake_model import DIGEST, FakeOllama, FakeProcess, entry, write_config, write_registry

EMPTY = dict.fromkeys(("reason", "focus", *ARGUMENTS))
DATA = compare.load_questions()


def reply(**fields: Any) -> str:
    return json.dumps({**EMPTY, **fields})


class QuestionTests(unittest.TestCase):
    def test_every_language_has_the_same_questions_and_both_parts(self) -> None:
        self.assertEqual(len({q.id for q in DATA.questions}), len(DATA.questions))
        self.assertGreaterEqual(len(DATA.questions), 20)
        for q in DATA.questions:
            self.assertEqual(set(q.text), set(compare.LANGUAGES))
            self.assertEqual(len(set(q.text.values())), 4)
            self.assertTrue(q.text["romanised"].isascii() and q.text["english"].isascii())
            for language in ("tamil", "mixed"):
                self.assertRegex(q.text[language], "[\u0b80-\u0bff]")
        parts = Counter(q.part for q in DATA.questions)
        self.assertGreater(parts["held_out"], parts["development"])

    def test_the_final_comparison_is_large_enough_and_covers_everything(self) -> None:
        held_out = [q for q in DATA.questions if q.part == "held_out"]
        self.assertGreaterEqual(len(held_out), 30)
        self.assertEqual({q.expected["tool"] for q in held_out}, set(get_args(Plan.model_fields["tool"].annotation)))
        reasons = {q.expected["reason"] for q in held_out if "reason" in q.expected}
        self.assertEqual(reasons, {r for r in get_args(get_args(Plan.model_fields["reason"].annotation)[0])})

    def test_questions_that_led_to_a_change_of_the_program_are_not_held_out(self) -> None:
        self.assertEqual({q.part for q in DATA.questions if q.id in ("E07", "E14")}, {"development"})

    def test_a_perfect_model_gets_everything_right(self) -> None:
        """Otherwise our own checks refuse a good plan, and no model could reach the top score."""
        for q in DATA.questions:
            for language in compare.LANGUAGES:
                for tool in (q.expected["tool"], *q.also_right):
                    with self.subTest(q.id, language=language, tool=tool):
                        got = compare.ask(lambda *_, p=reply(**{**q.expected, "tool": tool}): p, DATA, q, language)
                        self.assertEqual(got.verdict, "RIGHT", got)


class SecondSetTests(unittest.TestCase):
    """D1: only for development. It must not be a copy of what was held out in E1."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.data = compare.load_questions(compare.QUESTIONS.with_name("questions_d1.json"))

    def test_it_is_complete_and_only_for_development(self) -> None:
        self.assertEqual({q.part for q in self.data.questions}, {"development"})
        self.assertFalse({q.id for q in self.data.questions} & {q.id for q in DATA.questions})
        self.assertGreaterEqual(min(Counter(q.category for q in self.data.questions).values()), 3)
        self.assertEqual(set(get_args(Plan.model_fields["tool"].annotation)), {q.expected["tool"] for q in self.data.questions})
        for q in self.data.questions:
            self.assertEqual((set(q.text), len(set(q.text.values()))), (set(compare.LANGUAGES), 4), q.id)
            self.assertTrue(q.text["romanised"].isascii() and q.text["english"].isascii(), q.id)

    def test_no_question_is_nearly_the_same_as_one_that_was_held_out(self) -> None:
        def bare(text: str) -> str:
            return re.sub(r"[+\d][\d :,]*", "#", text.lower())
        held_out = [q for q in DATA.questions if q.part == "held_out"]
        near = [(q.id, language) for q in self.data.questions for language in compare.LANGUAGES
                if any(SequenceMatcher(None, bare(q.text[language]), bare(h.text[language]), autojunk=False).ratio() > 0.8
                       for h in held_out)]
        self.assertEqual(near, [])

    def test_who_called_whom_can_be_said_in_two_ways(self) -> None:
        q = next(q for q in self.data.questions if q.expected.get("direction") == "OUTGOING" and "get from" in q.text["english"])
        other = {**q.expected, "number": q.expected["contact"], "contact": q.expected["number"], "direction": "INCOMING"}
        got = compare.ask(lambda *_: reply(**other), self.data, q, "english")
        self.assertEqual(got.verdict, "RIGHT")

    def test_what_our_own_checks_refuse_although_the_plan_is_right(self) -> None:
        """Faults of the program, not of a model. docs/ai/AI_ACCURACY_ERROR_ANALYSIS.md explains each one."""
        refused = [(q.id, language, got.chosen) for q in self.data.questions for language in compare.LANGUAGES
                   if (got := compare.ask(lambda *_, p=reply(**q.expected): p, self.data, q, language)).verdict != "RIGHT"]
        # D08 and D33 in Tamil with English words were here until code could read "பண்ண calls"
        # and "யாருக்கெல்லாம்" (tests/test_who_called_whom.py).
        self.assertEqual(refused, [])


class BlindSetTests(unittest.TestCase):
    """P1: written by an author who did not see the program, and never shown to whoever changes it.

    A failure names the ID only. Do not print a question here.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.file = compare.QUESTIONS.with_name("questions_p1.json")
        cls.data = compare.load_questions(cls.file)

    def test_it_is_the_set_that_was_measured(self) -> None:
        self.assertEqual(hashlib.sha256(self.file.read_bytes()).hexdigest(),
                         "1605f5f5010f7edc8f460d476aaf4f9d67c25b2f007eb6892483b7a061b3b80c")
        self.assertEqual(({q.part for q in self.data.questions}, len(self.data.questions)), ({"held_out"}, 30))
        self.assertEqual({frozenset(q.text) for q in self.data.questions}, {frozenset(compare.LANGUAGES)})

    def test_no_question_is_nearly_the_same_as_one_of_the_other_sets(self) -> None:
        def bare(text: str) -> str:
            return re.sub(r"[+\d][\d :,]*", "#", text.lower())
        others = [bare(t) for data in (DATA, compare.load_questions(compare.QUESTIONS.with_name("questions_d1.json")))
                  for q in data.questions for t in q.text.values()]
        near = [(q.id, language) for q in self.data.questions for language, text in q.text.items()
                if any(SequenceMatcher(None, bare(text), other, autojunk=False).ratio() > 0.8 for other in others)]
        self.assertEqual(near, [])


class MissingPartsSetTests(unittest.TestCase):
    """D2: questions without a number or with a vague time, for development. IDs only in a failure."""

    def test_it_stays_apart_from_the_protected_questions(self) -> None:
        def bare(text: str) -> str:
            return re.sub(r"[+\d][\d :,]*", "#", text.lower())
        folder = compare.QUESTIONS.parent
        data = compare.load_questions(folder / "questions_d2.json")
        self.assertEqual(({q.part for q in data.questions}, len(data.questions)), ({"development"}, 23))
        kept_back = [bare(t) for other in (DATA, compare.load_questions(folder / "questions_p1.json"))
                     for q in other.questions if q.part == "held_out" for t in q.text.values()]
        near = [(q.id, language) for q in data.questions for language, text in q.text.items()
                if any(SequenceMatcher(None, bare(text), other, autojunk=False).ratio() > 0.8 for other in kept_back)]
        self.assertEqual(near, [])

    def test_a_perfect_plan_is_right_for_every_question(self) -> None:
        data = compare.load_questions(compare.QUESTIONS.with_name("questions_d2.json"))
        wrong = [(q.id, language, answer.chosen) for q in data.questions for language in compare.LANGUAGES
                 if (answer := compare.ask(lambda *_: reply(**q.expected), data, q, language)).verdict != "RIGHT"]  # noqa: B023
        self.assertEqual(wrong, [])


class ScoringTests(unittest.TestCase):
    def verdict(self, id: str, *replies: str | Exception, language: str = "english") -> str:
        q = next(q for q in DATA.questions if q.id == id)
        outputs = list(replies)

        def complete(*_: Any) -> str:
            output = outputs.pop(0) if len(outputs) > 1 else outputs[0]
            if isinstance(output, Exception):
                raise output
            return output
        return compare.ask(complete, DATA, q, language).verdict

    def test_verdicts(self) -> None:
        a, b = "+919000000015", "+919000000028"
        both = {"tool": "number_summary", "number": b, "contact": a}
        self.assertEqual(self.verdict("E05", reply(**both)), "RIGHT", "the order of two numbers does not matter")
        self.assertEqual(self.verdict("E05", reply(**both, direction="INCOMING")), "NO_ANSWER", "our check refuses it")
        self.assertEqual(self.verdict("E05", reply(**{**both, "tool": "days"})), "WRONG_SEARCH")
        self.assertEqual(self.verdict("E05", reply(tool="cannot_answer", reason="OUT_OF_SCOPE")), "NO_ANSWER")
        self.assertEqual(self.verdict("E05", "nonsense"), "NO_ANSWER")
        self.assertEqual(self.verdict("E05", ModelFailed("x")), "FAILED")
        self.assertEqual(self.verdict("E22", reply(tool="calls")), "WRONG_SEARCH", "it must not search at all")
        self.assertEqual(self.verdict("E22", reply(tool="cannot_answer", reason="LEGAL")), "WRONG_REASON")
        self.assertEqual(self.verdict("E22", "nonsense"), "WRONG_REASON")

    def test_with_a_direction_the_order_of_two_numbers_matters(self) -> None:
        text = "How many calls did +919000000001 make to +919000000002?"
        q = compare.Question(id="X", part="development", text={"english": text}, expected={
            "tool": "number_summary", "number": "+919000000001", "contact": "+919000000002", "direction": "OUTGOING"})
        swapped = {**q.expected, "number": q.expected["contact"], "contact": q.expected["number"]}
        # Exchanged numbers are put right from the question (tests/test_counts_and_roles.py).
        # A direction against the question is still refused.
        for fields, verdict in ((q.expected, "RIGHT"), (swapped, "RIGHT"),
                                ({**swapped, "direction": "INCOMING"}, "RIGHT"),
                                ({**q.expected, "direction": "INCOMING"}, "NO_ANSWER")):
            self.assertEqual(compare.ask(lambda *_, p=reply(**fields): p, DATA, q, "english").verdict, verdict)

    def test_the_focus_is_counted_apart(self) -> None:
        q = next(q for q in DATA.questions if q.id == "E03")
        got = compare.ask(lambda *_: reply(tool="contacts", number="+919000000013"), DATA, q, "english")
        self.assertEqual((got.verdict, got.focus_right), ("RIGHT", False))


    def test_whether_the_form_was_valid_is_recorded(self) -> None:
        q = next(q for q in DATA.questions if q.id == "E11")
        good, wrong = reply(tool="import_quality"), reply(tool="import_quality", number="+919000000001")
        for outputs, attempt in (([good], 1), (["nonsense", good], 2), ([BadOutput("cut off"), good], 2), (["nonsense"], 0),
                                 ([wrong, good], 1), ([ModelFailed("x")], None)):
            left = list(outputs)

            def complete(*_: Any, left: list[Any] = left) -> str:
                output = left.pop(0) if len(left) > 1 else left[0]
                if isinstance(output, Exception):
                    raise output
                return output
            with self.subTest(outputs):
                self.assertEqual(compare.ask(complete, DATA, q, "english").form_valid_at, attempt)


    def test_each_skill_is_counted_apart(self) -> None:
        def answer(id: str, **fields: Any) -> compare.Answer:
            q = next(q for q in DATA.questions if q.id == id)
            return compare.ask(lambda *_: reply(**{**q.expected, **fields}), DATA, q, "english")
        skills = compare.skills([
            answer("E07"), answer("E08"), answer("E01", tool="contacts"), answer("E15"),
            answer("E15", tool="cannot_answer", reason="LEGAL"), answer("E20"), answer("E23", tool="calls", reason=None, number="+919000000026")])
        self.assertEqual(skills["tool"], (2, 3), "the wrong tool for E01")
        self.assertEqual(skills["arguments"], (2, 2), "only where the tool was right")
        self.assertEqual(skills["time"], (1, 1), "only E07 names days or hours")
        self.assertEqual(skills["clarification"], (1, 2))
        self.assertEqual(skills["refusal"], (1, 2))
        self.assertEqual(skills["searched_instead_of_refusing"], (1, 4))


class RunTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = FakeOllama()
        self.addCleanup(self.fake.close)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.config = write_config(self.folder)

    def run_script(self, *arguments: str) -> tuple[int, str, list[dict[str, Any]]]:
        out = io.StringIO()
        with mock.patch.object(compare, "launch", lambda: FakeProcess(self.fake.port)), contextlib.redirect_stdout(out):
            code = compare.main(["--config", str(self.config), "--results", str(self.folder / "results"), *arguments])
        files = sorted((self.folder / "results").glob("*.json")) if (self.folder / "results").exists() else []
        return code, out.getvalue(), [json.loads(f.read_text(encoding="utf-8")) for f in files]

    def test_development_run_is_saved_with_everything_needed_to_repeat_it(self) -> None:
        self.fake.replies = [reply(tool="import_quality")]
        code, out, [result] = self.run_script()
        self.assertEqual(code, 0)
        self.assertEqual((result["model"], result["digest"], result["part"], result["prompt_version"], result["questions_version"],
                          result["tamil_reviewed_by"]), ("test-model:1b", DIGEST, "development", "P4", "E1", None))
        self.assertEqual(result["counts"]["tamil"]["RIGHT"], 1)
        self.assertEqual(result["counts"]["english"]["questions"], len([q for q in DATA.questions if q.part == "development"]))
        self.assertEqual({a["id"] for a in result["answers"]}, {q.id for q in DATA.questions if q.part == "development"})
        for name in ("load_s", "median_s", "worst_s", "computer", "runtime_version", "options"):
            self.assertIn(name, result)
        self.assertIn("NOT REVIEWED", out)
        # Two results can only be compared if it is known which rules and questions they belong to.
        self.assertEqual(result["program_sha256"], compare.program_fingerprint())
        self.assertRegex(result["program_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(result["questions_sha256"], hashlib.sha256(compare.QUESTIONS.read_bytes()).hexdigest())

    def test_the_tables_never_mix_two_sets_of_questions(self) -> None:
        for name, version, right in (("1", "E1", 1), ("2", "D1", 2)):
            (self.folder / f"{name}.json").write_text(json.dumps(
                {"id": "m", "part": "development", "questions_version": version, "right": right}), encoding="utf-8")
        with mock.patch.object(evaluation_tables, "RESULTS", self.folder):
            self.assertEqual([evaluation_tables.newest("m", "development", *v)["right"] for v in ((), ("D1",))], [1, 2])

    def test_a_model_of_the_list_can_be_named(self) -> None:
        write_registry(self.folder, entry(), entry("other", model="other:1b"))
        self.fake.models.append({"name": "other:1b", "digest": DIGEST})
        self.fake.replies = [reply(tool="import_quality")]
        _code, _out, [result] = self.run_script("--model", "other")
        self.assertEqual((result["model"], {c["model"] for c in self.fake.chats}), ("other:1b", {"other:1b"}))
        self.assertIn("tool", result["skills"]["english"])
        self.assertIn("ram_mib", result)

    def test_valid_forms_and_the_memory_of_the_graphics_card_are_counted(self) -> None:
        ready = reply(tool="import_quality")
        self.fake.replies = [ready, "nonsense", ready]  # the first one answers the warm-up
        with mock.patch.object(compare, "_graphics", side_effect=lambda field: "6000" if field == "memory.used" else "card"):
            _code, out, [result] = self.run_script()
        english, tamil = result["counts"]["english"], result["counts"]["tamil"]
        self.assertEqual((english["forms_asked"], english["form_valid_first"], english["form_valid"]), (11, 10, 11))
        self.assertEqual((tamil["forms_asked"], tamil["form_valid_first"], tamil["form_valid"]), (11, 11, 11))
        self.assertEqual(result["graphics_used_mib"], {"before": 6000, "after": 6000})
        self.assertIn("10 / 11", out)

    def test_another_set_of_questions_can_be_named(self) -> None:
        self.fake.replies = [reply(tool="import_quality")]
        _code, _out, [result] = self.run_script("--questions", str(compare.QUESTIONS.with_name("questions_d1.json")))
        self.assertEqual((result["questions_version"], len(result["answers"])), ("D1", 4 * 36))

    def test_an_unknown_graphics_card_does_not_stop_the_run(self) -> None:
        self.fake.replies = [reply(tool="import_quality")]
        with mock.patch.object(compare.subprocess, "run", side_effect=OSError):
            code, _out, [result] = self.run_script()
        self.assertEqual((code, result["graphics_used_mib"]), (0, {"before": None, "after": None}))

    def test_held_out_questions_show_counts_only(self) -> None:
        self.fake.replies = [reply(tool="import_quality")]
        code, out, [result] = self.run_script("--held-out")
        self.assertEqual((code, result["part"]), (0, "held_out"))
        self.assertNotIn("answers", result)
        self.assertNotRegex(out + json.dumps(result), r"\bE\d\d\b|90000")

    def test_a_refused_model_gives_no_result(self) -> None:
        self.fake.models = []
        code, out, results = self.run_script()
        self.assertEqual((code, results), (1, []))
        self.assertIn("MODEL_MISSING", out)

    def test_the_review_sheet_is_up_to_date(self) -> None:
        self.assertEqual(compare.REVIEW_SHEET.read_text(encoding="utf-8"), compare.review_sheet(DATA))


if __name__ == "__main__":
    unittest.main()
