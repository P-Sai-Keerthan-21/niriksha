# GitHub release checklist

26 December 2026. **Update: later on 26 December, at the owner's request, the project was committed and pushed to a private repository. The text below was written before that.** Publishing stays forbidden until all six milestones are PASS (`docs/testing/MILESTONE_REPORT.md`) and you agree in words.

## 1. Decisions only you can make

| No. | Question | Proposal | Why |
|---|---|---|---|
| 1 | Private or public? | **Private** | The held-out questions and the official files are inside. Public can come later; the other way round does not work, because copies remain |
| 2 | Which licence? | **None for now**, "all rights reserved" as today | A licence cannot be taken back. Ask the organisers first who owns the work after the event. If it shall be open later: Apache-2.0 fits the parts used |
| 3 | Which name and e-mail in the commits? | Your name, and the **noreply address of GitHub** | Git is set to your private Gmail address now. It would be visible in every commit |
| 4 | Publish the official PDF and the zip? | Leave both out if the repository becomes public | They belong to the organisers. The zip also holds the two other problem statements |
| 5 | Publish the held-out questions E1 and the blind set P1? | Only in a private repository | Once public, nobody can use them as unseen questions |
| 6 | The file name `QUESTIONS_FOR_KEERTHAN.md` | Keep it if private; rename it before a public release | It holds your first name, also in four references |

## 2. What was checked

| Check | Result on 26 December 2026 |
|---|---|
| Keys, tokens, private keys in the files to be added | None found |
| E-mail addresses | Only example addresses, and one of a package author in `package-lock.json` |
| Passwords | Only invented ones in tests and in the check of the full start; each is valid only for a temporary database |
| Telephone numbers | The invented range 90000 00xxx, and placeholders such as 9876543210, 9111111111, 9888877777 in tests and in the instruction of the model |
| Your name, home folder, computer name | Only the file name in decision 6 |
| Database, logs, evidence, backups, model files, installers | None. `pgsql/`, `tmp/`, `build/`, `dist/`, `node_modules/`, `.venv/` and the screenshots are ignored |
| Presentation `Tor-Unveil--ppt.pptx` in the project folder | Ignored, not part of this project |
| Case data | Only invented: `synthetic-data/`, `docs/planning/benchmark/`, `backend/evaluation/` |
| **Line endings** | **A fault was found and repaired.** Git on this computer changes line endings. In a trial copy, the SHA-256 of the question files changed. `.gitattributes` now forbids that |
| Addresses in the program | Only 127.0.0.1 |

**Not possible for us:** nobody except the author has reviewed the code. The reviews were done by AI agents.

## 3. Parts of others

| Part | Licence | What it asks for |
|---|---|---|
| psycopg, psycopg-pool, fpdf2 | LGPL-3.0 | Used unchanged, as separate packages. If you give away a finished package: add the licence text and say where the source is |
| Noto Sans, Noto Sans Tamil | OFL 1.1 | The licence text stays beside the fonts. It does |
| PyInstaller, only for building | GPL-2.0 with an exception | Nothing for the built program |
| tqdm and 12 build packages | MPL-2.0 | Used unchanged |
| All others | MIT, BSD, Apache-2.0, ISC and similar | Texts belong into a finished package |

PostgreSQL, Ollama and the models are not in the repository.

| Known faults in libraries | State |
|---|---|
| Python, 49 packages | 1 moderate: Pillow, function `ImageMath`. Neither the program nor the text recognition uses it |
| Window, delivered parts | None known |
| Window, build tools | 8 (1 high in `tar`, 7 moderate), all below `electron-builder`, which only makes the installer |

## 4. Proposed content

`git add --all` would take **473 files**. Everything else is ignored.

| Folder | Files | Content |
|---|---|---|
| (top folder) | 3 | README, Git settings |
| `backend (single files)` | 4 | Settings, lists of packages, short guides |
| `backend/app` | 116 | The program: backend |
| `backend/evaluation` | 67 | Questions and results of the AI measurements |
| `backend/migrations` | 11 | Database structure |
| `backend/packaging` | 2 | Building the package |
| `backend/scripts` | 13 | Test server, measurements, invented data |
| `backend/tests` | 56 | Tests |
| `desktop (single files)` | 9 | Settings, lists of packages, short guides |
| `desktop/scripts` | 2 | Building and starting |
| `desktop/src` | 77 | The program: window |
| `desktop/tests` | 20 | Tests of the window |
| `docs` | 84 | Documents |
| `synthetic-data` | 9 | Invented evidence with answer key |

For a **public** repository leave out: `docs/Agentic AI for Cybercrime Investigation.pdf`, `docs/PROBLEM STATEMENT-20261221T170800Z-1-001.zip`, `backend/evaluation/questions.json`, `backend/evaluation/questions_p1.json`. The test `test_missing_parts` compares our own questions with both files and would fail without them.

## 5. Order, after your approval

1. Copy the project folder to a USB drive.
2. Set name and e-mail for this project only.
3. Stage, and compare the list with section 4.
4. One commit on this computer. Nothing is online yet.
5. Create an empty **private** repository, without a README or licence from GitHub.
6. Push. Then clone it into another folder and run the tests there. `pgsql\` must be copied into it by hand.
