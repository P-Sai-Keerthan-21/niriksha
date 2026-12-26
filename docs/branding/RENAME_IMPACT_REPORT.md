# NIRIKSHA: rename impact report

23 December 2026. The search covered the whole project without installed packages and build results. It was made before the first change; the last column shows what was then decided.

## 1. State before

| Item | Finding |
|---|---|
| Project folder | `C:\PR@jE3T$\TN Hackton - 2026` |
| Git | Branch `main`, **no commit**, no remote. Every file is untracked, so Git could not have restored anything |
| Backup | `tmp/before-rename-2026-12-23.zip`: 369 source files, made before the first change. Packages, PostgreSQL and build results are not in it |
| Name shown in the window | "Investigation Assistant" |
| Name in the title, package and backend | "TN Investigation" |
| Application ID | `local.investigation-assistant.prototype` |
| Installed copy | None in Windows' list of programs. Windows blocks the unsigned package |
| Environment files | None |
| Root `README.md` | Did not exist |

## 2. Every place of the old name

| Place | Class | Decision |
|---|---|---|
| Window title, page title | 1. Visible | **Changed** |
| Name in login, start screen and menu, English and Tamil | 1. Visible | **Changed**, description added |
| "Assistant" in labels and messages, English and Tamil | 1. Visible | **Changed** to NIRIKSHA AI Engine |
| Status bar "Program" | 1. Visible | **Changed** to NIRIKSHA Backend |
| Message when a second process uses the database | 1. Visible | **Changed** |
| `productName`, `appId`, package name and description | 8. Configuration | **Changed** |
| Title of the backend interface, `openapi-current.json` | 8. Configuration | **Changed** |
| `app://tn-investigation` in Electron and backend | 2. Internal | Kept. Nobody sees it, and both sides must agree exactly |
| Session name `tn-investigation` in Electron | 2. Internal | Kept. It is only in memory |
| `TN_...` variables, `tn-sidecar.exe`, `tnpg_` prefix | 2. Internal | Kept. Scripts, tests and the package use them |
| Database `tn_investigation`, roles `tnpg_owner` and `tnpg_app` | 3. Database | Kept |
| `%LOCALAPPDATA%\TN Investigation` in `paths.py` and `command.ts` | 4. Data path | **Kept. Changing it would make the database look lost** |
| `%APPDATA%\TN Investigation` | 4. Data path | Kept, now fixed in code (section 3) |
| `docs/planning/`, `docs/research/` | 5. History | Kept, except the answer to question 6.2 |
| External identifiers | 6. External | None. Model names of Ollama do not contain the product name |
| `desktop/tests/unit/main.test.ts`, `test_app_role_integration.py` | 7. Tests | Only the changed message was adapted |

## 3. Risks that were found

| Risk | Result |
|---|---|
| **Electron takes the settings folder from `productName`.** A new name would lose language and theme, and allow an old and a new window at the same time | The folder is now fixed in `command.ts`. Checked in the running program |
| A new `appId` separates an old from a new installation | No installation exists, so nothing is lost. The database does not depend on it |
| Database and passwords | They depend on the Windows user and `%LOCALAPPDATA%\TN Investigation` only. Neither changes |
| **A case stores the full path of its evidence folder, and it can be set only once** | The real database has 0 cases, checked read-only. `scripts/check_folder_rename.py` repeats this check |
| Commands in the documents contained the old folder | They now start in the project folder, whatever its name is |
| `scripts/watch_connections.py` looked for "TN Hackton" | It now uses the present folder name |
| Python environment | `python.exe` works after a move. `activate` and the small `.exe` starters such as `pip.exe` keep the old path. Use `python -m pip` |
| **Windows Smart App Control** blocked the database driver in a copy of the project, not in the original | A rename keeps the stored approval of a file, a copy loses it. Rename only; see the migration guide |
| Claude Code links its conversations and memories to the folder | See the migration guide |

No change of the database is needed.

## 4. Result after the change

| Check | Before | After |
|---|---|---|
| Backend tests | 565, 0 failed, 4 skipped | 568, 0 failed, 4 skipped; one more added afterwards, passed |
| Desktop unit tests | 90 | 93, all passed |
| Paths through the window | 23 passed | 23 passed |
| Screens in 6 variants | 6 passed | 6 passed |
| Types, style, both builds | Passed | Passed |
| Real window with Gemma, from login to audit log | Passed | Passed |
| `npm start` with the existing database | - | Title correct, database opened, everything stopped at the end |
| Settings folder | `%APPDATA%\TN Investigation` | The same |
| Trial copy in a folder called `NIRIKSHA` | - | Desktop: unit tests, build and 3 paths passed. **Backend with database: blocked by Smart App Control** |

**Not tested:** the rename of the real folder, and a package with the new name. It was not built again, because Windows would block it anyway.
