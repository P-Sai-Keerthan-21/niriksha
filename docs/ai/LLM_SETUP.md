# NIRIKSHA AI Engine: setup and use of the local models

23 December 2026. Everything here runs on this computer. No question, number or record goes to an online service.

## 1. What must be installed

| Part | Needed | How to check |
|---|---|---|
| Ollama | **Exactly 0.40.25** | `ollama --version` |
| Model 1 | `gemma4:e4b-it-q4_K_M`, 6.58 GB | `ollama list` |
| Model 2 | `qwen3.5:9b-q4_K_M`, 6.55 GB | `ollama list` |
| Model 3 | `qwen3.5:4b-q4_K_M`, 3.32 GB | `ollama list` |

All three are installed here. The program needs only the one that is selected. It never downloads a model.

**Ollama updates itself, and that switches the NIRIKSHA AI Engine off.** The program accepts only the version it was tested with. On 23 December the tray program went from 0.40.19 to 0.40.25 by itself. After an update the status says "not the approved version"; everything except questions about calls still works. **Before the event: switch off automatic updates in Ollama's settings, or keep the network off, and check the version the day before.**

If a newer version has to be used, change `runtime_version` in `backend/app/assistant/models.json` for all models and repeat the tests in section 6.

## 2. How the program uses Ollama

```text
Window  ->  FastAPI backend  ->  the program's own Ollama process  ->  selected model
                  |
                  +--> checks, PostgreSQL searches, citation check, written answer
```

- The window cannot reach Ollama. It only speaks to the backend, with a login.
- **The backend does not use the usual address `127.0.0.1:11434`.** It starts its own Ollama process on a free port of 127.0.0.1, with online functions off, and stops it at the end. It reads the same folder of models, so nothing is stored twice. Your own Ollama in the tray is not touched.
- Reason: the program can then check version, model fingerprint and "online functions off" each time. This is decision D1 of the approved design, and it was kept.
- One model is in memory at a time. After 10 minutes without a question it is unloaded.

## 3. Select a model

1. Log in as administrator.
2. Open "Users" and scroll to "NIRIKSHA AI Engine".
3. Press "Use this model" beside a downloaded model.

The choice applies to all officers from the next question, is stored in the database, survives a restart and is written to the audit log. If the selected model disappears, the program says so. **It never uses another one instead.**

Officers see the list, the model in use and its state under "Settings and system", and can load it there before the first question.

## 4. States

| State | Meaning | What to do |
|---|---|---|
| `NOT_LOADED` | Ready to start | Ask, or press "Load the model now" |
| `LOADING` | Being loaded, 20 to 60 seconds | Wait |
| `READY` | Loaded | - |
| `MODEL_MISSING` | The selected model is not on this computer | Select another one |
| `MODEL_NOT_APPROVED` | A file with another fingerprint has this name | Do not use it; install the right one |
| `MODEL_LOAD_FAILED` | Loading failed twice in a row: not enough memory, or a damaged file | Close programs (section 7), or select the smallest model |
| `RUNTIME_UNAVAILABLE` | Ollama is not installed or does not start | Install the version named above |
| `RUNTIME_NOT_APPROVED` | Another version of Ollama | Section 1 |
| `CLOUD_NOT_DISABLED` | Online functions could not be switched off | The program refuses to go on |

## 5. Settings

All model names stand in one file, `backend/app/assistant/models.json`: name, fingerprint, licence, Ollama version and settings. A test fails if a model name appears in any other program module.

| Setting | Value | Reason |
|---|---|---|
| Temperature, seed | 0 and 1 | The same question gives the same search, as far as possible |
| Context, answer | 8,192 and 400 tokens | Enough for the longest question and one form |
| Penalties | 0, 0 and 1 | Qwen packages bring a penalty of 1.5, which would disturb the form |
| Thinking | off | Speed |
| `use_mmap` (since C4, 26 December) | on | Less memory while loading: section 7 |
| Time limits | 120 s to load, 20 s for each attempt, 90 s for a question without loading | |

## 6. Test commands

Run them in `backend/`. They use no database and download nothing.

```powershell
.venv\Scripts\python.exe scripts\compare_models.py --model gemma4-e4b
```

```powershell
.venv\Scripts\python.exe scripts\attack_models.py --model gemma4-e4b
```

Do not use `--held-out` again to improve anything: those questions have been used once for the decision.

## 7. Memory while loading

Until 26 December 2026 the model sometimes did not load. The cause is now known.

| Point | Finding |
|---|---|
| Message of Ollama | `CUDA error: shared object initialization failed`, then its program `llama-server` crashes with `0xc0000409`. Windows recorded the same crash for the earlier failures |
| Cause | **Too little memory that Windows can promise** (RAM and page file together). One load of Gemma needed up to 8.8 GB. Windows enlarges its page file only during the load, and sometimes too late |
| Not the cause | The memory of the graphics card (about 4.7 of 6.5 GB used), and old processes left behind (none found) |
| Repair 1 | `use_mmap`: the part of the model outside the graphics card is read from the file instead of copied. Gemma then needs at most 6.0 GB. Same answers, same speed |
| Repair 2 | If a load still fails, the program starts Ollama anew, once, and writes the free memory into its log |
| Tried and dropped | Asking Windows for a large page file before the load. It takes the memory back within a second, and a load failed all the same |

Measured with the real Gemma, old and new in turn, from the same free memory:

| Free memory before | Setting | First load worked | Ready in the end |
|---|---|---|---|
| 5 GB | old | 8 of 8 | 8 of 8 |
| 5 GB | new | 8 of 8 | 8 of 8 |
| 4 GB | old | **4 of 8** | 8 of 8, four times by repair 2 |
| 4 GB | new | **8 of 8** | 8 of 8 |

**Limits:** measured on one computer with 24 GB of RAM and an 8 GB graphics card. With even less free memory, or a full drive C, a load can still fail. So close the browser and other large programs before a demonstration.
