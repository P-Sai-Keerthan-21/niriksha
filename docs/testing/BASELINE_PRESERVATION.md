# Preserved baseline of the NIRIKSHA AI Engine

Checked on 23 December 2026. The results of the first comparison stay as they are. Nothing in this list was changed, repeated or deleted in the current phase.

## 1. Result to preserve

| Held out, set E1 | Gemma 4 E4B | Qwen 3.5 9B | Qwen 3.5 4B |
|---|---|---|---|
| English | 24 of 30 | 26 of 30 | 25 of 30 |
| Tamil | 25 of 30 | 25 of 30 | 22 of 30 |
| Mixed | 23 of 30 | 24 of 30 | 21 of 30 |
| Romanised | 23 of 30 | 22 of 30 | 19 of 30 |
| **Together** | **95 of 120** | **97 of 120** | **87 of 120** |
| Median time | 0.7 s | 2.6 s | 1.5 s |
| Points | 87.6 | 78.5 | 78.6 |

Limits: 28 of 30 in English, 24 of 30 in each other form, at most 2 wrong searches per form. **No model passed.** Gemma 4 E4B stays the provisional model with the status "Not passed yet".

## 2. Files and fingerprints

Folder `backend/evaluation/`. SHA-256:

| File | SHA-256 |
|---|---|
| `questions.json` (set E1) | `71d49879c8c650d93ef7ca476d19a88c64b8dbb62ed843361a30b1c200c7b1b6` |
| `results/20261223-202740-gemma4-e4b-it-q4-K-M-held_out.json` | `2534da0c54b7859b147845509adc80c41e58586d432bcf0a98f610c8036f0a51` |
| `results/20261223-203658-qwen3-5-9b-q4-K-M-held_out.json` | `72d2b6596ea69e6c195c679661e1ee7ad6d2142c134ebc108827706e7dbd18a0` |
| `results/20261223-203107-qwen3-5-4b-q4-K-M-held_out.json` | `416e9084468e4402f1bbfbff44533d674211d6460da6ca57b09e9b1bf41c5f31` |
| `backend/app/assistant/planner.py` (instruction P3) | `bb710c31d96077edd920566cf76ee0da40f30b76826e5220387b82f1a983e5d0` |
| `backend/app/assistant/models.json` (tags, digests, settings C3) | `510739a307e53e03784f4991869066bc2295f65029c24b52a7cf7036b5d2b1b0` |

The last two files were changed later on purpose: `planner.py` to P4 (23 December), `models.json` to C4 (26 December, only how the file is loaded). The questions and results are unchanged.

To compare, starting in the project folder:

```powershell
Get-FileHash backend\evaluation\questions.json, backend\evaluation\results\*held_out.json
```

## 3. What was checked

| Point | Result |
|---|---|
| Split | 41 questions in 4 language forms: 11 for development (44), 30 held out (120). Confirmed from the file. |
| Totals, faults, skills, points | `scripts/evaluation_tables.py held_out` gives exactly the documented numbers. |
| The counts fit together | Yes. Example Gemma: 4 searches instead of refusing + 2 wrong searches chosen + 4 wrong arguments = 10 wrong searches. The same sum works for the other two (12 and 12). |
| Time | Median and slowest answer stand in the raw files. They were not measured again. |
| Attack tests | Results are in `docs/security/LLM_SECURITY_REVIEW.md` and `docs/testing/LLM_TEST_REPORT.md`. Not repeated with the models in this phase. |
| Held-out questions | **Not asked again.** A second run would show nothing new and would weaken the test. |

## 4. Discrepancies

None changes a score.

1. **"Gemma misread 5 of 40 dates and times" was too strong.** The number 35 of 40 is right. But a refusal also counts as "time not shown", and Gemma refused 8 questions that have an answer. So at most 5 were misread, perhaps none. The sentence in `docs/ai/LLM_MODEL_EVALUATION.md`, section 8, now has a dated correction; the numbers there are unchanged.
2. **The raw output of the models is not stored,** only the search that the program made of it. For held-out questions not even that is stored, by design. Single held-out faults can therefore not be explained, only counted.
3. **The task text speaks of 96 questions** in one place. No such set exists in the project.
4. **One run per model.** The settings are fixed (temperature 0, seed 1), but nobody has shown that a second run gives the same 120 answers.
5. **No Tamil speaker has reviewed the questions.** 90 of 120 held-out answers depend on them.
6. The planned attack test S12, 30 minutes beside the application, and a run with the network off were not done.

## 5. Change to the evaluation script after the baseline

`scripts/compare_models.py` can now read another set (`--questions`), and it knows that "B was called by A" and "A called B" are the same search. E1 is not affected: no question of E1 expects both a direction and two numbers, so no answer of E1 can become right or wrong through it. The fingerprints above are of files that this change did not touch.

**After the repairs of 23 December 2026, 23:00.** Compared again: `questions.json`, `models.json`, `questions_d1.json` and the three held-out result files have the same fingerprints as before. No held-out question was asked.

`planner.py` has changed on purpose and now holds instruction P4. **The table in section 1 belongs to P3.** There is no held-out result for P4. The old version of the three changed program files is in `tmp/before-ai-repairs/`, which is not part of Git.

## 6. Rules

- Never edit or delete a file in `results/`. A new run makes a new file.
- Never use a held-out question of E1 as an example, in the instruction or to look for faults.
- A new claim about accuracy needs a new set that nobody has tuned on: `docs/testing/NEW_BENCHMARK_DESIGN.md`.

## 7. Checked again on 24 December 2026

- `questions.json`, `questions_d1.json`, `models.json` and the three held-out result files: same fingerprints. The totals 95, 97 and 87 follow again from the raw files.
- No held-out question of E1 was asked.
- `planner.py`, `reading.py`, `tools.py`, `follow_up.py`, `records.py` and `wording.py` changed on purpose, `direction.py` is new. **The table in section 1 still belongs to P3 and the rules of 23 December.**

More limits of this baseline. None changes a score:

1. "Right" does not look at `focus`, the single value that was asked for. If it had to be right too, the held-out totals would be 92 (Gemma), 89 (9B) and 83 (4B).
2. The held-out questions are unseen for the model and the instruction, **not fully for the rules in code**. Seven old test sentences are more than 80% equal to a held-out text (at most 87%). During repair A, the ID, language and search of one held-out fault (E04, Tamil) were seen, not its text.
3. The measurement begins at the planner. The program answers some questions before that, by rules: 13 of the 120.
4. "Gemma gave the same answers in two runs" may have been measured with slightly different code. Results now carry the fingerprint of the program.
5. The held-out texts can be read in `docs/planning/benchmark/EVALUATION_QUESTIONS_REVIEW.md`. If the project is published, E1 is public.
