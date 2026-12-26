# NIRIKSHA: accessibility review

23 December 2026. A technical check by the AI assistant, against the parts of WCAG 2.2 AA that a machine or a look at the screen can show. **No person with a disability and no screen reader has tested the program.** So this is not a statement of conformity.

## 1. Results

| Point | Result | How it was checked |
|---|---|---|
| Contrast of text | At least 4.5 to 1 in light, dark and frame | Unit test calculates 23 pairs per theme |
| Contrast of borders of controls | At least 3 to 1 | Same test |
| Every button, link, field, window and list of tabs has a name | No exception | New check on every one of the 36 screens in six settings (216 pictures) |
| No ID twice, no picture without a text, no skipped heading level | No exception | Same check |
| Nothing cut off, no sideways scrolling | No exception | Same run; English and Tamil, 1280×720, 1920×1080, and 150% scaling |
| Everything reachable with the Tab key, focus visible | Passed for the case overview and the menu | New window test, Tab through the page |
| Focus stays in windows, Escape closes, focus returns | Works | Window tests; the browser's own dialogue |
| Status not by colour alone | Icon, colour and word together | Components `Badge`, `Notice`, services |
| State of sorting | Announced (`aria-sort`) | Unit test |
| Less motion | All movements end at once if Windows asks for it | New window test |
| Keys | None changes a case; none works behind a window | Window and unit tests |
| Language | Page language changes with the choice; Tamil has its own font and line height | Window test |

## 2. Repaired in this phase

- The state "stopping" is announced at once, not only after the backend confirms.
- Sorting is announced and works with the keyboard.
- In the Tamil menu nothing is cut off at 1280×720.
- Finished imports are announced to a screen reader too, not only shown.
- "Loading" no longer stays for ever on the settings behind the lock.

## 3. Known gaps

| Gap | Why | What helps |
|---|---|---|
| No test with a screen reader | Needs a person | 15 minutes with the Windows Narrator: log in, open a case, ask a question, open a source |
| The timeline chart was not heard with a screen reader | It is one control; the arrow keys choose a day, which is then announced as text | Part of the test with the Narrator |
| Tamil texts not reviewed | No Tamil speaker yet | Same review as for the questions |
| Focus on every single screen | The Tab test covers one screen and the menu | Extend the test |
| High contrast mode of Windows | Not tried | One look at the main screens |

## 4. Repeat

```powershell
cd desktop; npm run e2e
```
