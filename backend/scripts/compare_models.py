"""Ask a local model the evaluation questions and count its right choices per language.

Run from backend/:  .venv\\Scripts\\python.exe scripts\\compare_models.py --model <id of models.json>

It uses the same checks, prompt and time limit as the application, but neither the
database nor any evidence. It never downloads a model.

--held-out asks the questions kept back for the final comparison and shows counts only.
Do not change the prompt after looking at them; if you must, write new questions.
--review-sheet writes the sheet for the Tamil reviewer and asks no model.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import platform
import statistics
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from pydantic import BaseModel, ConfigDict, ValidationError  # noqa: E402

from app.assistant.config import CONFIG_FILE  # noqa: E402
from app.assistant.model_client import BadOutput, ModelFailed, OllamaClient  # noqa: E402
from app.assistant.planner import PROMPT_VERSION, Planner, warm_up  # noqa: E402
from app.assistant.process import launch  # noqa: E402
from app.assistant.runtime import ModelRuntime, ModelUnavailable  # noqa: E402
from app.assistant.service import LOAD_LIMIT, PLAN_LIMIT  # noqa: E402
from app.assistant.tools import Plan, Search, Stop, interpret  # noqa: E402
from app.investigation.query_models import CallFilter, Direction  # noqa: E402

QUESTIONS = BACKEND / "evaluation" / "questions.json"
RESULTS = BACKEND / "evaluation" / "results"
REVIEW_SHEET = BACKEND.parent / "docs/planning/benchmark/EVALUATION_QUESTIONS_REVIEW.md"
LANGUAGES = ("english", "tamil", "mixed", "romanised")

# WRONG_SEARCH is the worst: true facts that answer a different question.
VERDICTS = {
    "RIGHT": "right search, or right reason for refusing",
    "WRONG_REASON": "rightly did not search, but gave another reason",
    "NO_ANSWER": "should have searched, but did not",
    "WRONG_SEARCH": "searched for something else, or should not have searched",
    "FAILED": "too slow, or the runtime failed",
}
Part = Literal["development", "held_out"]


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Question(_Strict):
    id: str
    part: Part
    text: dict[str, str]
    expected: dict[str, str]  # the fields of a plan that are not null
    also_right: tuple[str, ...] = ()  # other tools that answer it too, with the same arguments
    selected: int = 0
    category: str = ""  # what the question is there for; only newer sets have it


class QuestionSet(_Strict):
    version: str
    tamil_reviewed_by: str | None
    written_by: str | None = None  # only V1 has people as authors
    today: date
    covered: tuple[datetime, datetime]
    questions: tuple[Question, ...]


@dataclass(frozen=True)
class Answer:
    id: str
    language: str
    verdict: str
    focus_right: bool | None  # None if no single value was asked for, or nothing was searched
    chosen: str
    seconds: float
    skills: dict[str, bool]  # each skill that the question tests, and whether it was shown
    form_valid_at: int | None  # 1 or 2: the attempt; 0: never; None: no complete answer to judge


def program_fingerprint() -> str:
    """Of the code that reads the question and checks the plan, whatever model is asked."""
    folder = Path(__file__).resolve().parents[1] / "app" / "assistant"
    return hashlib.sha256("".join(
        f"{file.name} {hashlib.sha256(file.read_bytes()).hexdigest()}\n"
        for file in sorted(folder.glob("*.py"))).encode()).hexdigest()


def load_questions(path: Path = QUESTIONS) -> QuestionSet:
    return QuestionSet.model_validate_json(path.read_bytes())


# ----- scoring -----------------------------------------------------------------


def ask(complete: Callable[..., str], data: QuestionSet, q: Question, language: str) -> Answer:
    text = q.text[language]
    forms: list[bool] = []  # of each attempt; whether the content was right is another matter

    def watched(messages: list[dict[str, str]], schema: dict[str, Any]) -> str:
        try:
            output = complete(messages, schema)
            forms.append(_is_form(output))
        except BadOutput:
            forms.append(False)
            raise
        return output

    began = time.monotonic()
    try:
        got: Search | Stop | None = Planner(watched).decide(
            text, data.today, data.covered, q.selected)
    except ModelFailed:
        got = None
    seconds = time.monotonic() - began
    right = [_expected(q, text, tool) for tool in (q.expected["tool"], *q.also_right)]
    focus = None
    if got is None:
        verdict = "FAILED"
    elif _key(got) in map(_key, right):
        verdict = "RIGHT"
        if isinstance(got, Search) and "focus" in q.expected:
            focus = got.focus == q.expected["focus"]
    elif isinstance(got, Search):
        verdict = "WRONG_SEARCH"
    else:
        verdict = "NO_ANSWER" if isinstance(right[0], Search) else "WRONG_REASON"
    return Answer(q.id, language, verdict, focus, _describe(got), round(seconds, 2),
                  _skills(got, right, q.expected),
                  (forms.index(True) + 1 if True in forms else 0) if forms else None)


def _skills(
    got: Search | Stop | None, right: list[Search | Stop], expected: dict[str, str]
) -> dict[str, bool]:
    matched = got is not None and _key(got) in map(_key, right)
    searched = isinstance(got, Search)
    if not isinstance(right[0], Search):
        kind = "clarification" if expected["tool"] == "ask_user" else "refusal"
        return {kind: matched, "searched_instead_of_refusing": searched}
    tool = isinstance(got, Search) and got.tool in {r.tool for r in right if isinstance(r, Search)}
    shown = {"tool": tool}
    if tool:
        shown["arguments"] = matched
    names = ("first_day", "last_day", "daily_from", "daily_to")
    if any(name in expected for name in names):
        shown["time"] = isinstance(got, Search) and any(
            _times(got) == _times(r) for r in right if isinstance(r, Search))
    return shown


def _times(search: Search) -> tuple[Any, ...]:
    return tuple(getattr(search.wanted, name, None)
                 for name in ("start", "end", "daily_from", "daily_to"))


def skills(answers: list[Answer]) -> dict[str, tuple[int, int]]:
    """How often each skill was shown, of how many questions that test it."""
    names = ("tool", "arguments", "time", "clarification", "refusal",
             "searched_instead_of_refusing")
    table = {}
    for name in names:
        rows = [a.skills[name] for a in answers if name in a.skills]
        table[name] = (sum(rows), len(rows))
    return table


def _is_form(output: str) -> bool:
    try:
        Plan.model_validate_json(output)
    except ValidationError:
        return False
    return True


def _expected(q: Question, text: str, tool: str) -> Search | Stop:
    """Through the application's own rules, so both sides are written in the same way."""
    fields = {**dict.fromkeys(Plan.model_fields), **q.expected, "tool": tool}
    return interpret(Plan.model_validate_json(json.dumps(fields)), text, q.selected)


def _key(decision: Search | Stop) -> tuple[Any, ...]:
    if isinstance(decision, Stop):
        return decision.kind, decision.code
    values = decision.wanted.model_dump() if decision.wanted else {}
    if isinstance(decision.wanted, CallFilter) and not decision.wanted.direction:
        # "A and B" and "B and A" are the same calls, unless a direction is given.
        pair = {str(values.pop("number")), str(values.pop("contact"))}
        values["numbers"] = sorted(pair)
    elif isinstance(decision.wanted, CallFilter) and values.get("contact") and (
            decision.wanted.direction is Direction.INCOMING):
        # "A was called by B" is "B called A".
        values |= {"number": values["contact"], "contact": values["number"], "direction": Direction.OUTGOING}
    return decision.tool, sorted((k, str(v)) for k, v in values.items() if v is not None)


def _describe(decision: Search | Stop | None) -> str:
    if decision is None:
        return "no answer"
    if isinstance(decision, Stop):
        return f"{decision.kind} {decision.code}"
    wanted = decision.wanted.model_dump(mode="json", exclude_none=True) if decision.wanted else {}
    return " ".join([decision.tool, *(f"{k}={v}" for k, v in wanted.items())])


def count(answers: list[Answer]) -> dict[str, dict[str, int]]:
    table = {}
    for language in LANGUAGES:
        rows = [a for a in answers if a.language == language]
        table[language] = {
            "questions": len(rows), **{v: sum(a.verdict == v for a in rows) for v in VERDICTS},
            "focus_asked": sum(a.focus_right is not None for a in rows),
            "focus_right": sum(a.focus_right is True for a in rows),
            "forms_asked": sum(a.form_valid_at is not None for a in rows),
            "form_valid_first": sum(a.form_valid_at == 1 for a in rows),
            "form_valid": sum(bool(a.form_valid_at) for a in rows)}
    return table


# ----- running -----------------------------------------------------------------


def run(config: Path, part: Part, data: QuestionSet, model: str | None = None) -> dict[str, Any]:
    runtime = ModelRuntime(config, lambda: launch(), lambda: model, warm_up=warm_up)
    before = _graphics_used()
    try:
        began = time.monotonic()
        client = runtime.ready(LOAD_LIMIT)
        load_s = time.monotonic() - began
        assert runtime.config is not None

        def complete(messages: list[dict[str, str]], schema: dict[str, Any]) -> str:
            return client.complete(messages, schema, PLAN_LIMIT)

        answers = [ask(complete, data, q, language)
                   for language in LANGUAGES for q in data.questions if q.part == part]
        times = [a.seconds for a in answers]
        result = {
            **runtime.config.model_dump(mode="json", exclude={"evaluated", "keep_alive"}),
            "prompt_version": PROMPT_VERSION, "questions_version": data.version,
            "tamil_reviewed_by": data.tamil_reviewed_by, "part": part,
            "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "computer": _computer(), "memory_bytes": _memory(client),
            # The whole card, with other programs: Ollama's own figure can leave something out.
            "graphics_used_mib": {"before": before, "after": _graphics_used()},
            "load_s": round(load_s, 1), "median_s": round(statistics.median(times), 2),
            "worst_s": max(times), "counts": count(answers), "ram_mib": _ram_used(),
            "skills": {language: skills([a for a in answers if a.language == language])
                       for language in LANGUAGES},
            "median_s_by_language": {language: round(statistics.median(
                a.seconds for a in answers if a.language == language), 2) for language in LANGUAGES},
        }
        if part == "development":
            result["answers"] = [vars(a) for a in answers]
        return result
    finally:
        runtime.stop()


def _memory(client: OllamaClient) -> dict[str, Any]:
    loaded = client.loaded_model(5) or {}
    return {"total": loaded.get("size"), "graphics": loaded.get("size_vram")}


def _graphics(field: str) -> str | None:
    try:
        return subprocess.run(
            ["nvidia-smi", f"--query-gpu={field}", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def _graphics_used() -> int | None:
    used = _graphics("memory.used")
    return int(used) if used and used.isdecimal() else None


def _ram_used() -> int | None:
    """Of all Ollama programs together, also one that the user runs, which holds no model."""
    try:
        listed = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-Process ollama*,llama* -ErrorAction SilentlyContinue |"
             " Measure-Object WorkingSet64 -Sum).Sum"],
            capture_output=True, text=True, timeout=30, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return int(listed) // 2**20 if listed.isdecimal() else None


def _computer() -> dict[str, str]:
    return {"system": platform.platform(), "processor": platform.processor(),
            "graphics": _graphics("name,memory.total") or "unknown"}


def show(result: dict[str, Any]) -> None:
    print(f"\n{result['model']}, prompt {result['prompt_version']}, questions "
          f"{result['questions_version']} ({result['part']})")
    if not result["tamil_reviewed_by"]:
        print("NOT REVIEWED: no Tamil speaker has checked the questions yet. "
              "Tamil, mixed and romanised counts are provisional.")
    print(f"{'':11}" + "".join(f"{v:>14}" for v in (*VERDICTS, "focus", "valid form")))
    for language, row in result["counts"].items():
        print(f"{language:11}" + "".join(f"{row[v]:>14}" for v in VERDICTS)
              + f"{row['focus_right']:>9} / {row['focus_asked']:<2}"
              + f"{row['form_valid_first']:>9} / {row['forms_asked']:<2}")
    for a in result.get("answers", []):
        if a["verdict"] != "RIGHT":
            print(f"  {a['id']} {a['language']:10} {a['verdict']:13} {a['chosen']}")
    for language, row in result["skills"].items():
        print(f"{language:11}" + "  ".join(f"{k} {a}/{b}" for k, (a, b) in row.items()))
    print("valid form: at the first attempt")
    print(f"load {result['load_s']} s, median {result['median_s']} s, worst {result['worst_s']} s")


# ----- the reviewer's sheet ----------------------------------------------------


def review_sheet(data: QuestionSet, file: str = QUESTIONS.name) -> str:
    """Held-out questions are included: a reviewer must see them all."""
    lines = [
        "# Tamil review of the evaluation questions", "",
        f"Question set {data.version}. Reviewed by: {data.tamil_reviewed_by or '**nobody yet**'}. "
        "Written by an AI assistant; synthetic numbers only.", "",
        "**For the reviewer, a Tamil speaker.** Check each line: Does it mean the same as the "
        "English? Would an officer say or type it like this? Tick the box, or write a better "
        "sentence below it. Keep the telephone numbers and dates.", "",
        "- **Tamil:** correct written Tamil",
        "- **Mixed:** spoken Tamil with English words, Tamil letters for the Tamil part",
        "- **Romanised:** the same, typed in English letters", "",
        f"This file is made from `backend/evaluation/{file}` by "
        "`compare_models.py --review-sheet`. Corrections go into that file, not only here.", ""]
    for q in data.questions:
        lines += [f"## {q.id}. {q.text['english']}", "",
                  *(f"- [ ] {name.capitalize()}: {q.text[name]}" for name in LANGUAGES[1:]), ""]
    return "\n".join(lines)


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare local models on the evaluation set.")
    parser.add_argument("--config", type=Path, default=CONFIG_FILE)
    parser.add_argument("--model", help="an id of the configuration; without it, the default")
    parser.add_argument("--questions", type=Path, default=QUESTIONS, help="another set of questions")
    parser.add_argument("--held-out", action="store_true")
    parser.add_argument("--results", type=Path, default=RESULTS)
    parser.add_argument("--review-sheet", action="store_true")
    options = parser.parse_args(arguments)
    data = load_questions(options.questions)
    if options.review_sheet:
        sheet = REVIEW_SHEET if data.version == "E1" else REVIEW_SHEET.with_stem(
            f"{REVIEW_SHEET.stem}_{data.version}")
        sheet.write_text(review_sheet(data, options.questions.name), encoding="utf-8", newline="\n")
        print(f"written: {sheet}")
        return 0
    program = program_fingerprint()  # before the run: the files may change while it lasts
    try:
        result = run(options.config, "held_out" if options.held_out else "development",
                     data, options.model)
    except (ModelUnavailable, ModelFailed) as exc:
        print(f"no result: {exc}")
        return 1
    result |= {"program_sha256": program,
               "questions_sha256": hashlib.sha256(options.questions.read_bytes()).hexdigest()}
    options.results.mkdir(parents=True, exist_ok=True)
    name = "".join(c if c.isalnum() else "-" for c in result["model"])
    if data.version != "E1":
        name += f"-{data.version}"
    file = options.results / f"{datetime.now():%Y%m%d-%H%M%S}-{name}-{result['part']}.json"
    file.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8", newline="\n")
    show(result)
    print(f"saved: {file}")
    return 0


if __name__ == "__main__":
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
