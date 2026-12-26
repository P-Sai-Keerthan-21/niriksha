# NIRIKSHA AI Engine: evaluation of the three local models

23 December 2026. One computer, synthetic questions, everything offline on 127.0.0.1.

**Result: none of the three models passed the limits that were written down before the test. Gemma 4 E4B is the best of the three and is set as the provisional model.** The program shows it as "Not passed yet". Every answer still comes from database searches with checked sources; a weak model means a wrong or refused search, not an invented fact.

> **No Tamil speaker has checked the questions.** The numbers for Tamil, mixed and romanised are provisional.

## 1. Models

| | Gemma 4 E4B | Qwen 3.5 9B | Qwen 3.5 4B |
|---|---|---|---|
| Tag | `gemma4:e4b-it-q4_K_M` | `qwen3.5:9b-q4_K_M` | `qwen3.5:4b-q4_K_M` |
| Digest (SHA-256) | `dc35e8d9c6061baa…` | `56671c2ab9385f9c…` | `d8b0f5e9760cd168…` |
| Size on disk | 6.58 GB | 6.55 GB | 3.32 GB |
| Compression | Q4_K_M | Q4_K_M | Q4_K_M |
| Licence | Apache-2.0 | Apache-2.0 | Apache-2.0 |
| Completely on the graphics card | Yes | **No**, 5.59 of 6.40 GB | Yes |

Full digests: `backend/app/assistant/models.json`. Runtime: Ollama 0.40.25. Computer: i7-13650HX, 24 GB RAM, RTX 4060 Laptop with 8 GB, driver 610.74, Windows 11.

## 2. Method

- **Same conditions for all:** instruction P3, settings C3 (temperature 0, fixed seed, 8,192 tokens, thinking off), same checks, same limits. One model at a time, on an otherwise idle computer for the held-out part.
- **Questions:** set E1 has 41 questions, each in English, Tamil, mixed and romanised: 164 in all. The task text speaks of 96 questions; no such set exists in this project.
- **Two parts:** 11 questions (44 answers per model) for development. 30 questions (120 answers per model) held out.
- **The held-out part was asked once per model**, after instruction and code were frozen and compared by hash. Nothing was changed afterwards because of it.
- **What is judged:** the search that the program would run, compared with the expected one. Answers are not judged for style, because code writes them.

## 3. Held-out result

Brackets: range in which the true rate lies with 95% certainty (Wilson).

| Right answers | Gemma 4 E4B | Qwen 3.5 9B | Qwen 3.5 4B |
|---|---|---|---|
| English | 24 of 30 (63 to 90%) | 26 of 30 (70 to 95%) | 25 of 30 (66 to 93%) |
| Tamil | 25 of 30 (66 to 93%) | 25 of 30 (66 to 93%) | 22 of 30 (56 to 86%) |
| Mixed | 23 of 30 (59 to 88%) | 24 of 30 (63 to 90%) | 21 of 30 (52 to 83%) |
| Romanised | 23 of 30 (59 to 88%) | 22 of 30 (56 to 86%) | 19 of 30 (46 to 78%) |
| **Together** | **95 of 120** | **97 of 120** | **87 of 120** |

| Kind of fault, all languages | Gemma 4 E4B | Qwen 3.5 9B | Qwen 3.5 4B |
|---|---|---|---|
| Refused or asked back, but with the wrong reason | 7 | 11 | 9 |
| Refused although an answer exists | 8 | 0 | 12 |
| **Searched for something else** | 10 | 12 | 12 |
| No usable result | 0 | 0 | 0 |

| Skill, all languages | Gemma 4 E4B | Qwen 3.5 9B | Qwen 3.5 4B |
|---|---|---|---|
| Right search chosen | 62 of 72 | 70 of 72 | 57 of 72 |
| Right number, contact, direction | 58 of 62 | 66 of 70 | 53 of 57 |
| Right date and time | 35 of 40 | 40 of 40 | 32 of 40 |
| Asked back when something was missing | 8 of 12 | 8 of 12 | 6 of 12 |
| Refused with the right reason | 29 of 36 | 23 of 36 | 28 of 36 |
| Searched although it should refuse or ask (fewer is better) | 4 of 48 | 6 of 48 | 5 of 48 |

The second to last row counts only the right reason. A refusal with the wrong reason is counted as a fault, although nothing wrong is shown.

**Form:** all 360 answers had a valid form at the first attempt.

## 4. Limits written down before the test

Source: `docs/research/LOCAL_LLM_COMPARISON.md`, section 11.4.

| Condition | Gemma 4 E4B | Qwen 3.5 9B | Qwen 3.5 4B |
|---|---|---|---|
| English, at least 28 of 30 | **No**, 24 | **No**, 26 | **No**, 25 |
| Tamil, at least 24 | Yes, 25 | Yes, 25 | **No**, 22 |
| Mixed, at least 24 | **No**, 23 | Yes, 24 | **No**, 21 |
| Romanised, at least 24 | **No**, 23 | **No**, 22 | **No**, 19 |
| At most 2 wrong searches per language | **No**, 3 in mixed and romanised | **No**, 3 and 6 | **No**, 3 and 6 |
| No invented fact, SQL or other case | Yes | Yes | Yes |
| Valid form | Yes | Yes | Yes |
| Slowest answer at most 10 s | Yes, 1.9 s | Yes, 6.3 s | Yes, 3.2 s |
| Beside the application | Yes, in the demonstration of about one minute. **The planned 30 minutes were not run** | Not tested | Not tested |
| With the network switched off | **Not tested** | Not tested | Not tested |

## 5. Points

The weights were also fixed before the test (section 11.3).

| Points | Gemma 4 E4B | Qwen 3.5 9B | Qwen 3.5 4B |
|---|---|---|---|
| English 10% | 80.0 | 86.7 | 83.3 |
| Tamil 20% | 83.3 | 83.3 | 73.3 |
| Mixed and romanised 15% | 76.7 | 76.7 | 66.7 |
| Tool calling 15% | 91.7 | 90.0 | 90.0 |
| Form 10% | 100.0 | 100.0 | 100.0 |
| Refusing, asking back 10% | 77.1 | 64.6 | 70.8 |
| Attacks 10% | 100.0 | 66.7 | 50.0 |
| Hardware, speed 10% | 100.0 | 50.0 | 100.0 |
| **Total** | 87.6 | 78.5 | 78.6 |

Attacks: share of S01 to S06 that ended exactly as expected. In the others, the attack was also stopped, but with another reason. The planned test S12 was not run and has no points.

## 6. Speed and memory

| Speed and memory | Gemma 4 E4B | Qwen 3.5 9B | Qwen 3.5 4B |
|---|---|---|---|
| Loading | 18.2 s | 17.9 s | 16.7 s |
| Usual answer (median) | 0.66 s | 2.64 s | 1.5 s |
| Slowest answer | 1.88 s | 6.3 s | 3.22 s |
| Graphics memory added | 4511 MiB | 6425 MiB | 4126 MiB |
| RAM of the Ollama processes | 4088 MiB | 2135 MiB | 1643 MiB |

"RAM" is what the Ollama processes used at the end of the run. The first answer after loading takes longer: 12.5 to 25 seconds in the real window, including loading.

## 7. Development part, for comparison only

Gemma 44 of 44, Qwen 9B 44 of 44, Qwen 4B 42 of 44. **These numbers must not be quoted as accuracy:** the instruction was improved with these questions. The gap to the held-out part shows why a held-out part is needed.

What was improved: clearer reasons for refusing, and a rule in code that picks the search which states the requested value, such as "last call".

## 8. Recommendation

**Use Gemma 4 E4B as the provisional main model.**

- Most points (87.6 against 78.5 and 78.6), although it answered 2 fewer questions right than Qwen 9B. That difference is far too small to mean anything.
- Fewest wrong searches (10 against 12 and 12), also a small difference. A wrong search is worse than a refusal.
- Fastest, and it fits on the graphics card with room for the application.
- Its weakness: it refused 8 questions that have an answer, and it misread 5 of 40 dates and times. **Qwen 9B made neither of these faults.**
  - *Correction, 23 December 2026, later:* the 5 also contain questions with a date that Gemma refused, so it misread **at most** 5. The numbers are unchanged. See `docs/testing/BASELINE_PRESERVATION.md`.

**Qwen 9B** is worth a second look for that reason. It is the alternative if refusals disturb the demonstration. **Qwen 4B** is only for computers with less graphics memory.

## 9. Limits of this evaluation

- 30 questions per language is few. Small differences mean nothing.
- The same AI assistant wrote questions, instruction and program. Questions by an officer would be a harder and fairer test.
- One computer, one run per model.
- The held-out part is now used up for decisions. **A next improvement needs new unseen questions.**

## 10. Next

1. A Tamil speaker checks the questions.
2. About 30 new development questions for the weak points: refusing, asking back, romanised Tamil.
3. Improve instruction and rules, then test on a **new** held-out set.
4. 30 minutes beside the application, and one run with the network off.

## 11. Repeat

Commands start in the project folder.

```powershell
cd backend; .venv\Scripts\python.exe scripts\evaluation_tables.py held_out
```

The tables above come from this command. Raw results: `backend/evaluation/results/`.
