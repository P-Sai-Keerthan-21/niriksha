# NIRIKSHA AI Engine: model documentation (FR-15.10)

23 December 2026. **Release: NIRIKSHA AI Engine, version C4-P4, provisional** (C3 until 26 December 2026) (until 23 December 2026: "TN-Assistant-Plan"). It did not reach the limits set before the test.

| Item | Value |
|---|---|
| Base model | Gemma 4 E4B, instruction-tuned, by Google, used as supplied |
| Ollama name | `gemma4:e4b-it-q4_K_M`, 6.58 GB |
| SHA-256 (Ollama digest) | `dc35e8d9c6061baa6f0fa870975ab6932e2542b579b13ea0f199fa4bb7300c9c` |
| Licence | Apache-2.0 |
| Runtime | Ollama 0.40.25, started by the program on 127.0.0.1, online functions off |
| Configuration | C4 in `backend/app/assistant/models.json`: temperature 0, fixed seed, 8,192 tokens, thinking off, model file mapped (`docs/ai/LLM_SETUP.md`, section 7). C3 was the same without the last point |
| Instruction | P4 in `backend/app/assistant/planner.py` (P3 until 23 December 2026, 22:00) |
| Adaptation | None. No training, no fine-tuning, no case data used |
| Added by us | The instruction, a form with seven allowed searches, checks of every field, and code that searches, calculates and writes the answer |

Two alternatives are set up: `qwen3.5:9b-q4_K_M` and `qwen3.5:4b-q4_K_M`. The audit log records digest, instruction and configuration for every question.

## Intended use

The model turns one question about **call records** into one of seven searches. It sees no evidence, does not calculate, does not write the answer and cannot reach the database. Everything else (payments, sessions, subscribers, leads, links, next steps, legal list, documents) is done by code.

**Not intended for:** conclusions about guilt, legal advice, use without comparing the sources, or real cases before acceptance.

## Languages and accuracy

30 unseen questions for each language, asked once, **with instruction P3**. After the repairs with P4, another 120 new questions, written by an AI assistant and checked by nobody, gave 101 right and 12 wrong searches (English 25, Tamil 26, mixed 26, Tamil in English letters 24 of 30): `docs/testing/NEW_BENCHMARK_DESIGN.md`, section 5. **The limits were missed both times.** On 26 December rules for missing numbers and dates were added; they were measured only on known questions (`docs/ai/AI_ACCURACY_IMPROVEMENT_PLAN.md`, section 9).

| | Right search or right refusal | Our limit |
|---|---|---|
| English | 24 | 28 |
| Tamil | 25 | 24 |
| Mixed | 23 | 24 |
| Tamil in English letters | 23 | 24 |

Wrong searches: 10 of 120. Invented facts shown: none, because the model writes no facts. **No Tamil speaker has checked the questions or the Tamil answer texts.** Details: `docs/ai/LLM_MODEL_EVALUATION.md`.

## Hardware

| | Minimum stated by us |
|---|---|
| Graphics card | NVIDIA with 8 GB |
| RAM | 24 GB |
| Disk | 10 GB free for the model and the database |
| System | Windows 11, 64 bit |

This is the one computer that was tested, not a proven lower limit. The model added 4.5 GB on the graphics card and used 4.1 GB of RAM. A computer without a graphics card was not tried.

## Known limitations

- It refuses some questions that the records can answer (8 of 120), and searches some that they cannot (4 of 48).
- It did not show the right date or time in 5 of 40 questions; refused questions are included in the 5. Code catches many of these, not all.
- It finds SMS (who, to whom, when), never their text. In everyday Tamil it often misses who called or wrote to whom and then searches both directions.
- It understands one question at a time and has no memory of the whole conversation.
- The screen always shows what was searched. **Read that line before using an answer.**
- It is not delivered as one package with the program yet (FR-15.8).

## Text recognition

A separate, small set of models that only reads scanned pages.

| Item | Value |
|---|---|
| Program | rapidocr-onnxruntime 1.4.4, Apache-2.0, models included in the package |
| Finding text | `d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9` |
| Reading text | `48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b` |
| Direction of text | `e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c` |
| Reads | Printed English and digits |
| Does not read | Tamil, handwriting |
| Accuracy | NOT MEASURED. Tried only with invented scans |
