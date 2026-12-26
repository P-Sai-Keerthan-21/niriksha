# NIRIKSHA: UX audit

23 December 2026, before any change of this phase. Read: every screen and component in `desktop/src/renderer`, and 72 pictures of the old state (`tmp/ui-before/`, English at 1280×720 and Tamil at 853×480, which is 1280×720 at 150% scaling). All pictures use the synthetic test service.

## What is already good and stays

- One teal accent, neutral surfaces, status colours that always come with an icon and a word. Colours stand in one place, `styles.css`, and a unit test checks their contrast in both themes.
- Every answer shows the search it became, a status per statement, and the original lines behind it.
- No invented progress. Steps and percentages come from the engine.
- English and Tamil have the same keys, checked by a test. Tamil uses its own font and line height.
- Dialogs keep typed text, destructive actions ask first, the lock screen hides the case.
- Page requests go through a fixed list in the main process. Evidence is only ever shown as text; ESLint refuses HTML insertion.

The design system is coherent, so it is refined and not replaced. No UI or animation library is needed.

## Problems

Severity: H = slows or misleads an investigator, M = costs time, L = polish.

| No. | Screen | Problem | Severity |
|---|---|---|---|
| U1 | Shell | White menu, white header and near-white page have the same weight. The active item is a pale tint and easy to miss. | M |
| U2 | Shell | Name, description and disclaimer take five lines above the menu. | L |
| U3 | Dashboard | Does not say who is logged in or in which role. | M |
| U4 | Dashboard | The only action is "All cases". Creating a case or continuing with evidence takes extra screens. | H |
| U5 | Dashboard | Backend, database and AI engine are only visible in the thin bar at the bottom. | M |
| U6 | Dashboard, cases | A yellow "Synthetic demo data" label on every row is louder than the status of the case. Station names wrap over three lines. | L |
| U7 | Case overview | A list of all files fills the first screen. What needs attention, leads and reports are below it. | H |
| U8 | Evidence | No text search, no sorting, no pages. With hundreds of files the list cannot be handled. | H |
| U9 | Evidence | The SHA-256 is only in the details window. The list does not say that a file is registered with one. | M |
| U10 | Ask | How many results, how many files and how many checked statements stand behind an answer has to be counted by hand. | H |
| U11 | Ask | At 150% scaling the question box and its hint cover half of the window. | H |
| U12 | Ask | "Stopping" only appears after the engine confirmed it. | M |
| U13 | Ask | Example questions look like suggestions from the case. | M |
| U14 | Ask | An answer does not itself say that it is an aid and not a legal conclusion. The hint stands under the question box only. | M |
| U15 | Leads | After a search the form still fills the first screen. Rule and next check run together with the text. | M |
| U16 | Settings | The state of the AI engine is at the bottom of the left column, the password form is beside the system facts. | M |
| U17 | Everywhere | Four places ask for the state of the AI engine on their own, every 3 to 6 seconds, also while the window is minimised. | M |
| U18 | Everywhere | If the engine hangs, the last "Connected" stays until the request gives up after 70 seconds. | H |
| U19 | Everywhere | A finished or failed import is not announced on another screen. | M |
| U20 | Everywhere | Buttons do not react visibly when pressed. Colours change without a transition. | L |
| U21 | Everywhere | No keyboard shortcut for the pages of a case. | L |

## Accessibility before the change

Good: landmarks, skip link, focus ring, labelled icon buttons, one tab stop per tab list, `aria-current`, reduced motion, contrast test. Missing: U12 (state not announced at once), sort state (there was no sorting), U21.

## Needs work in the backend, so it is only proposed

| Idea | Why it is not built in the frontend |
|---|---|
| Mark a lead as checked, open or not relevant | Needs a table, a route and audit entries. A mark that only lives in the window would be lost and not audited. |
| "Verified" integrity mark per file in the list | The check reads the whole file. It runs on request per file and is audited. A list may not show a result that nobody asked for. |
| Load of the graphics card, memory of the model | Not reported by the backend. |
| Progress of loading the model in percent | The local runtime does not report it. |
| Copy a whole answer | Windows can keep a history of the clipboard and synchronise it with other devices. Case content would leave the program unnoticed. Reports are the audited way out. |
