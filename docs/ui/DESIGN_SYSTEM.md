# NIRIKSHA: design system

23 December 2026. All colours, sizes and movements live in one file: `desktop/src/renderer/styles.css`. A component never names a colour of its own.

## 1. Idea

A tool for reading evidence, not a control room from a film. **A navy frame around quiet, light paper.** The menu, the status bar and short messages are navy in both themes. The case itself stays on a light page (or a dark one, by choice), because officers read long tables and Tamil text there and compare them with paper.

What was there before stays: teal accent, Noto Sans with Noto Sans Tamil, status colours, both themes. The brief asked for a dark foundation of the shell and warned against replacing a coherent system. The frame does the first without the second.

Not used: gradients, glow, blur, shadows as decoration, number tiles, charts without a question behind them.

## 2. Colours

| Role | Light | Dark | Frame (both) | Use |
|---|---|---|---|---|
| `page` | `#f3f5f6` | `#11171b` | `#0d1922` | Background |
| `surface` | `#ffffff` | `#1a2227` | `#12212c` | Panels, tables, menu |
| `sunken` | `#eaeef0` | `#242e34` | `#1c303d` | Heads of tables, question of the officer |
| `ink` / `muted` | `#18222a` / `#51606a` | `#e6ecef` / `#a9b7be` | `#e8eef1` / `#a7b8c1` | Text, secondary text |
| `accent` | `#0f5b70` | `#74c4d8` | `#5cc3d6` | Links, main button, focus, current page |
| `accent-soft` | `#e2eff2` | `#1d3a44` | `#1d3a48` | "This was searched", chosen page |
| `ok` | `#1c6439` | `#86d3a2` | `#86d3a2` | Only a confirmed result of the backend |
| `warn` | `#714b00` | `#ecc471` | `#ecc471` | Needs a person, draft, not passed |
| `bad` | `#9c2720` | `#f3a59d` | `#f3a59d` | Failed, refused |

Four more colours name kinds of records in charts and nothing else.

**Rules**

1. One accent. There is no second one: amber already means "a person must look".
2. A status is always icon, colour and word together.
3. Green needs an answer of the backend that says so. Without an answer the state is "being checked", and an answer older than 15 seconds is dropped.
4. `desktop/tests/unit/contrast.test.ts` calculates the contrast of 23 pairs in light, dark and frame: text at least 4.5 to 1, borders of controls at least 3 to 1.

## 3. Type

| Step | Size | Use |
|---|---|---|
| `xl` | 22 px | Title of the screen, once |
| `lg` | 17 px | Title of a panel, name of the program |
| `base` | 15 px | Text, tables, controls |
| `sm` | 14 px | Explanations, source, time. **Nothing is smaller** |

- Figures have equal widths everywhere (`tabular-nums`), so times and amounts stand below each other.
- Tamil gets a line height of 1.65. Its words are longer; buttons grow with them and never cut them off.
- Telephone numbers, accounts, file names and SHA-256 values are never shortened silently. The only short form is the SHA-256 in the list of evidence: 12 characters, three dots, the complete value on hover and on the page of the file.
- Sentence case. No capitals for labels.

## 4. Space and shape

- Steps of 4 px. 16 px inside a panel, 16 px between panels.
- One radius (6 px) for panels and controls. Lines instead of shadows. The only shadow belongs to the panel with the original line, where it covers the page in a narrow window.
- Controls are at least 36 px high.
- A screen has at most two columns; below about 770 px of room it has one. The room of the content counts, not the size of the window.

## 5. Components

| Component | File | States |
|---|---|---|
| Button: main, normal, quiet, danger, link | `components/basics.tsx` | normal, hover, pressed, focus, busy, disabled |
| Badge, notice, empty state, loading, error with "try again" | `components/basics.tsx` | ok, warning, failed, neutral |
| Table with sorting and pages | `components/table.tsx` | sorted up, down, original order; loading, empty, nothing matches |
| Dialogue window | `components/Dialog.tsx` | keeps the focus inside, Escape closes it |
| Source chip and source panel | `components/evidence.tsx`, `app/SourcePanel.tsx` | opens the original line |
| State of the services | `components/Services.tsx` | being checked, connected, starting, off, error |
| Message | `app/Shell.tsx` | done, warning; can lead to the place |

One main button per screen. Its text says what happens: "Import 1 ready file", not "Continue".

## 6. Order inside a screen

1. Case bar: crime number, open or closed, synthetic data, station, date.
2. Title, one sentence, actions.
3. What needs a person.
4. The content, with its sources.
5. Limits: what the data cannot say.

Evidence and documents that the program wrote are on different pages, with different actions. A document says "Draft until reviewed" until a person has reviewed it.

## 7. Words

- "Lead to verify", never "suspect" or "proof". A unit test rejects "proves" in the English texts.
- English and Tamil have exactly the same entries; a unit test compares them.
- **A Tamil speaker still has to review the Tamil texts**, including the new ones of this phase.
