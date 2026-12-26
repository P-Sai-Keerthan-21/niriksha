# NIRIKSHA: screen redesign plan

Based on `UX_AUDIT.md`. Frontend only. No change to routes, permissions, database, evidence, Electron identity or data folders, and no new dependency.

| Step | Change | Solves |
|---|---|---|
| 1 | Dark navy frame for menu and status bar in both themes, with its own checked colours. Clear marker for the open page. Disclaimer moves to the foot of the menu. | U1, U2 |
| 2 | One shared check of backend, database and AI engine. It pauses while the window is hidden and forgets an answer that is too old. | U5, U17, U18 |
| 3 | Table component with sorting and pages. | U8 |
| 4 | Dashboard: who is logged in, New case, All cases, evidence of the latest open case, state of the three services. | U3 to U6 |
| 5 | Case overview starts with "At a glance", then next steps, leads, files. | U7 |
| 6 | Evidence: search, sorting, pages, short SHA-256. | U8, U9 |
| 7 | Answer: "Basis of this answer" under the search, a fixed sentence about its limits, compact question box, immediate stop, examples marked as examples. | U10 to U14 |
| 8 | Leads: form folds after a search, rule and next check side by side. | U15 |
| 9 | Settings: system health first. | U16 |
| 10 | Transitions, message about finished imports, shortcuts. | U19 to U21 |

## Order inside a screen

1. Which case or page is this?
2. What needs attention?
3. The result, with its source.
4. Details and settings.

## What was decided against

- Replacing the accent or the fonts. Both already carry the product and pass the contrast test.
- Tiles with large numbers and charts on the dashboard. The backend has five counters; one sentence shows them better.
- A fully dark program. Investigators compare long tables and printed pages. The dark theme stays a choice in the settings.
