# NIRIKSHA: motion and live states

23 December 2026. Movement answers one of three questions: did my click arrive, what is new, does something still run? Everything else stands still. No library was added; it is CSS in `desktop/src/renderer/styles.css`.

## 1. Movements

| Movement | Duration | Where |
|---|---|---|
| Colour changes on hover, button gives way by 1 px when pressed (`reacts`) | 120 ms, 80 ms | Buttons, tabs, menu, headings that sort |
| Fade in (`animate-appear`) | 160 ms | Notices, empty states, windows, messages |
| Slide in from the right (`animate-slide`) | 180 ms | Panel with the original line |
| Turning circle (`animate-spin`) | repeats | Only while a request, the start or loading of the model runs |
| Bar without a percentage (`animate-unknown`) | 1.4 s, repeats | Only while a task runs and its length is unknown |

**Not done, on purpose**

- Figures never count up. A number appears complete or not at all.
- No percentage without a real count. Reading a scan shows "1 of 2 pages (50%)", because the backend counts pages. Loading the model shows no percentage, because the runtime reports none.
- No "thinking" animation. The steps of an answer come from the backend.
- No movement when a screen opens. People change screens a hundred times a day.

**Less motion:** if Windows asks for it ("Animation effects" off), all durations drop to almost zero. A window test checks this, and that no other movement is longer than 200 ms.

## 2. Every live display and where it comes from

| Display | Source | Asked | If no answer comes |
|---|---|---|---|
| NIRIKSHA Backend | `GET /health`; any answer means it runs | every 6 s | "Not connected" at once; "being checked" if the last answer is older than 15 s |
| Database | `GET /health`; only 200 is "Connected" | every 6 s | Error |
| NIRIKSHA AI Engine and model | `GET /assistant/status` | every 6 s, every 2 s while loading | "Not available" |
| "Not passed yet" of the model | Same answer, from `models.json` | same | Not shown |
| Steps of an answer, seconds, Stop | `GET /cases/{id}/activity` | while a question runs | Steps disappear |
| Progress of an import or a scan | Same | while it runs | Bar without percentage |
| Finished imports | Answer of the import request | not asked again | Error on the file |
| "Checked against the evidence" | Result of the check (T10) in the answer | not asked again | Not shown |

- One place asks for the state of the services, `components/Services.tsx`. Before, three did.
- Nothing is asked while the window is hidden, while the program is locked, or after a refusal (403, 404).
- These requests do not count as activity, so they do not delay the automatic lock.

## 3. Behaviour

- **Stop** works from the first moment. If the engine has not begun yet, the wish is kept and sent as soon as it has.
- **Imports go on** when the officer opens another page. A message says when they are finished and leads back. If a file needs attention, it is a warning, and the file still shows it afterwards.
- **Messages** stay 6 seconds, 12 with a link. Errors are never only a message: they stay on the screen where they happened.
- **Selections** are dropped when the filter or the search changes. Nobody confirms a file that they cannot see.
- **The search form of leads** folds after a search and opens with "Change the search".

## 4. Keys

| Keys | Effect |
|---|---|
| Ctrl+1 to Ctrl+3 | Pages of the main menu |
| Alt+1 to Alt+8 | Pages of the open case |
| Ctrl+L | Lock |
| Enter, Shift+Enter | Send the question, new line |
| Escape | Close window or panel |

The keys only move or lock. None of them changes a case. They follow the place of the key, so they work with a Tamil keyboard, and they do nothing while a dialogue window is open. The menu shows them when the mouse rests on an entry.

## 5. Start of the program

The start screen shows only what is known: starting, ready, or what failed and what helps. Single steps such as "database is starting" would need new messages from the backend and the gateway. That is a proposal, not built.
