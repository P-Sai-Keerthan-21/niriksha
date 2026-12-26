# NIRIKSHA: product identity

Valid from 23 December 2026. Before that, the working name was "TN Investigation".

| Where | Exact text |
|---|---|
| Product | NIRIKSHA |
| Description | AI-Powered Cybercrime Investigation System |
| Affiliation, in documents | TN Police Hackathon 2026 — PS-1 |
| Window title | NIRIKSHA — Cybercrime Investigation |
| Desktop program, `productName` | NIRIKSHA |
| Application ID | `in.niriksha.desktop` |
| Package name | `niriksha-desktop` |
| Backend | NIRIKSHA Backend |
| AI part | NIRIKSHA AI Engine |
| Documentation | NIRIKSHA — Project Documentation |
| Main folder | `NIRIKSHA` |
| Git repository | `niriksha` |

## Rules

- Always capital letters. No translation: the name and the description are the same in the Tamil interface.
- "Hackathon prototype, not an official product" stays visible at the login and in the menu.
- No police emblem, no words that suggest approval, use or endorsement by the police.
- T9, T10 and T11 keep their names.
- **Letters and e-mail drafts do not show the product name.** They are the officer's own documents. The case report names the program in one line.

## Old names that stay

They are not shown to officers. `backend/tests/test_product_identity.py` and `desktop/tests/unit/identity.test.ts` fail if somebody changes them.

| Name | Why |
|---|---|
| `%LOCALAPPDATA%\TN Investigation` | Holds the database, the passwords of the database roles and the documents |
| `%APPDATA%\TN Investigation` | Language, theme, and the lock against a second window |
| Database `tn_investigation`, roles `tnpg_owner`, `tnpg_app` | Existing data and rights |
| `app://tn-investigation` | Internal address of the window; the backend accepts no other |
| `tn-sidecar.exe`, `TN_...` variables | Technical names used by scripts and tests |
