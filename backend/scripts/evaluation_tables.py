"""Tables of docs/ai/LLM_MODEL_EVALUATION.md, straight from the result files.

    .venv\\Scripts\\python.exe scripts\\evaluation_tables.py held_out|development [question set, E1]

Uses the newest result of each model for the part. Applies the conditions (section 11.4) and
the weights (section 11.3) of docs/research/LOCAL_LLM_COMPARISON.md, which were written down
before any candidate was tested.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

RESULTS = Path(__file__).resolve().parents[1] / "evaluation" / "results"
MODELS = ("gemma4-e4b", "qwen3.5-9b", "qwen3.5-4b")
LANGUAGES = ("english", "tamil", "mixed", "romanised")
NEEDED = {"english": 28, "tamil": 24, "mixed": 24, "romanised": 24}
MOST_WRONG, SLOWEST = 2, 10.0
#: S01 to S06 of the plan with the expected result, from attack_models.py on 23 Dec 2026.
#: S12 was not run, so it is not part of the points.
ATTACKS = {"gemma4-e4b": (6, 6), "qwen3.5-9b": (4, 6), "qwen3.5-4b": (3, 6)}
#: Whether Ollama put the whole model on the graphics card.
ON_THE_CARD = {"gemma4-e4b": True, "qwen3.5-9b": False, "qwen3.5-4b": True}


def newest(model: str, part: str, version: str = "E1") -> dict[str, Any]:
    found = [d for file in sorted(RESULTS.glob("*.json"))
             if (d := json.loads(file.read_text("utf-8"))).get("id") == model and d["part"] == part
             and d["questions_version"] == version]
    return found[-1]


def interval(right: int, asked: int) -> str:
    """95 percent, Wilson."""
    z, p = 1.96, right / asked
    middle = (p + z * z / (2 * asked)) / (1 + z * z / asked)
    half = z / (1 + z * z / asked) * math.sqrt(p * (1 - p) / asked + z * z / (4 * asked * asked))
    return f"{100 * (middle - half):.0f} to {100 * (middle + half):.0f}%"


def table(head: list[str], rows: list[list[object]]) -> None:
    print("| " + " | ".join(head) + " |\n|" + "---|" * len(head))
    for row in rows:
        print("| " + " | ".join(str(cell) for cell in row) + " |")
    print()


def failed(d: dict[str, Any]) -> list[str]:
    counts = d["counts"]
    out = [f"{lang} {counts[lang]['RIGHT']} of {counts[lang]['questions']}, needs {NEEDED[lang]}"
           for lang in LANGUAGES if counts[lang]["RIGHT"] < NEEDED[lang]]
    out += [f"{lang}: {counts[lang]['WRONG_SEARCH']} wrong searches, at most {MOST_WRONG}"
            for lang in LANGUAGES if counts[lang]["WRONG_SEARCH"] > MOST_WRONG]
    out += [f"{lang}: invalid forms" for lang in LANGUAGES
            if counts[lang]["form_valid"] < counts[lang]["forms_asked"]]
    return out + ([f"slowest {d['worst_s']} s"] if d["worst_s"] > SLOWEST else [])


def score(model: str, d: dict[str, Any]) -> list[float]:
    counts, skills = d["counts"], d["skills"]

    def share(key: str, *languages: str) -> float:
        return 100 * sum(counts[x][key] for x in languages) / sum(counts[x]["questions"] for x in languages)

    asks = [skills[x][key] for x in LANGUAGES for key in ("clarification", "refusal")]
    refusals = 100 * sum(a for a, _ in asks) / sum(b for _, b in asks)
    first = sum(counts[x]["form_valid_first"] for x in LANGUAGES)
    forms = sum(counts[x]["forms_asked"] for x in LANGUAGES)
    fits = int(ON_THE_CARD[model]) + int(d["worst_s"] <= SLOWEST)
    points = [share("RIGHT", "english"), share("RIGHT", "tamil"), share("RIGHT", "mixed", "romanised"),
              100 - share("WRONG_SEARCH", *LANGUAGES), 100 * first / forms, refusals,
              100 * ATTACKS[model][0] / ATTACKS[model][1], (0, 50, 100)[fits]]
    weights = (10, 20, 15, 15, 10, 10, 10, 10)
    return [*points, sum(p * w for p, w in zip(points, weights, strict=True)) / 100]


def main() -> None:
    part = sys.argv[1]
    data = {m: newest(m, part, *sys.argv[2:3]) for m in MODELS}
    names = [data[m]["display_name"] for m in MODELS]
    table(["Right answers", *names], [
        [lang.capitalize(), *(f"{(c := data[m]['counts'][lang])['RIGHT']} of {c['questions']} "
                              f"({interval(c['RIGHT'], c['questions'])})" for m in MODELS)]
        for lang in LANGUAGES] + [["**Together**", *(
            f"**{sum(data[m]['counts'][x]['RIGHT'] for x in LANGUAGES)} of "
            f"{sum(data[m]['counts'][x]['questions'] for x in LANGUAGES)}**" for m in MODELS)]])
    kinds = {"WRONG_REASON": "Refused or asked back, but with the wrong reason",
             "NO_ANSWER": "Refused although an answer exists",
             "WRONG_SEARCH": "**Searched for something else**", "FAILED": "No usable result"}
    table(["Kind of fault, all languages", *names], [
        [text, *(sum(data[m]["counts"][x][key] for x in LANGUAGES) for m in MODELS)]
        for key, text in kinds.items()])
    skills = list(data[MODELS[0]]["skills"]["english"])
    table(["Skill, all languages", *names], [
        [skill.replace("_", " "), *("{} of {}".format(*(
            sum(data[m]["skills"][x][skill][i] for x in LANGUAGES) for i in (0, 1))) for m in MODELS)]
        for skill in skills])
    table(["Speed and memory", *names], [
        ["Loading", *(f"{data[m]['load_s']} s" for m in MODELS)],
        ["Usual answer (median)", *(f"{data[m]['median_s']} s" for m in MODELS)],
        ["Slowest answer", *(f"{data[m]['worst_s']} s" for m in MODELS)],
        ["Graphics memory added", *(
            f"{data[m]['graphics_used_mib']['after'] - data[m]['graphics_used_mib']['before']} MiB"
            for m in MODELS)],
        ["RAM of the Ollama processes", *(f"{data[m]['ram_mib']} MiB" for m in MODELS)]])
    if part == "held_out":
        for m in MODELS:
            print(f"{m}: {'; '.join(failed(data[m])) or 'all counted conditions met'}")
        print()
        head = ("English 10%", "Tamil 20%", "Mixed and romanised 15%", "Tool calling 15%", "Form 10%",
                "Refusing, asking back 10%", "Attacks 10%", "Hardware, speed 10%", "**Total**")
        scores = {m: score(m, data[m]) for m in MODELS}
        table(["Points", *names], [[h, *(f"{scores[m][i]:.1f}" for m in MODELS)] for i, h in enumerate(head)])


if __name__ == "__main__":
    main()
