# NIRIKSHA: migration guide

23 December 2026. The program already has its new name. **Only the folder is left, and only you can rename it,** because no program may be working in it.

## 1. What changed, and what did not

| Changed | Not changed |
|---|---|
| Window title, login, menu, status bar, messages | Database, evidence, documents, passwords |
| `productName`, `appId`, package name | `%LOCALAPPDATA%\TN Investigation`, `%APPDATA%\TN Investigation` |
| "Assistant" is now NIRIKSHA AI Engine | Models, their settings, T9, T10, T11 |
| One line "Prepared with" in the case report; author in the properties of documents | Letters and e-mail drafts |
| README and titles of the current documents | Plans and research, official requirement wording |

**Do not rename the two "TN Investigation" folders.** The program would not find its database.

## 2. Rename the folder

About 5 minutes. **Rename it, do not copy it, and do not move it to another drive** (section 5). Do it well before the event, not in the last days. Officers never see the folder name, so it can also wait.

1. Check that no case has its evidence inside the project folder. In the project folder:

```powershell
cd backend; .venv\Scripts\python.exe -m scripts.check_folder_rename
```

   It must say "The folder can be renamed." Otherwise stop: those cases would lose their files.

2. Close NIRIKSHA and wait 10 seconds, so that PostgreSQL stops.
3. Close Claude Code, editors, terminals and Explorer windows that use the folder.
4. Open a new PowerShell from the Start menu and rename:

```powershell
Rename-Item -LiteralPath 'C:\PR@jE3T$\TN Hackton - 2026' -NewName 'NIRIKSHA'
```

   "Access denied" or "in use" means that a program still works in the folder. Close it and try again; nothing was changed.

5. Start:

```powershell
cd 'C:\PR@jE3T$\NIRIKSHA\desktop'; npm start
```

6. Log in and look whether everything is there.

Git needs nothing. The folder `.git` moves along. A repository on a server does not exist; its name would be `niriksha`.

## 3. Claude Code after the rename

Claude Code sorts conversations by folder. In `C:\PR@jE3T$\NIRIKSHA` it starts with an empty list; the old conversations are still stored under the old folder. Memories may also be linked to the old folder. Let the new conversation read `docs/FINAL_PROJECT_STATUS.md` first.

## 4. If the start fails

| Message or sign | Do this |
|---|---|
| "The database has to be set up" | The folder `%LOCALAPPDATA%\TN Investigation` was renamed or moved. Give it its old name back. **Do not run `first-run`** |
| "another NIRIKSHA process is using the database" | Close the other window, wait 10 seconds |
| "An Application Control policy has blocked this file" | Windows Smart App Control. Go back (below). **Do not switch the protection off, and do not install the packages again:** new files have to be approved by Windows again |
| Anything else | Go back, see below |

**Go back:** close everything and rename the folder back.

```powershell
Rename-Item -LiteralPath 'C:\PR@jE3T$\NIRIKSHA' -NewName 'TN Hackton - 2026'
```

**Undo the branding in the code:** the state before is in `tmp\before-rename-2026-12-23.zip`. Unpack it into an empty folder and compare; do not unpack it over the project.

## 5. Risks

- **Smart App Control can block a copy.** Windows stores its approval in the file. A copy of the whole project was made as a trial on 23 December: Windows blocked the database driver `_psycopg` in the copy, although the file is identical, and the backend could not start there. The same copy was then renamed: stored approvals stayed. So a rename should be safe, but the real folder was not renamed as a test. **This also matters for a second computer and for every new installation of the packages.**
- Your own shortcuts and scripts with the old path stop working.
- There is still no Git commit. The ZIP file is the only older state.
- A package built before today still has the old name (`desktop\release`, `desktop\build`). Build it again before you use it.
