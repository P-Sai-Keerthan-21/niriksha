# NIRIKSHA: demonstration guide

About 7 minutes. Use `synthetic-data/` only and say that all data is invented.

## Before

1. Copy `CASE_A` and `CASE_B` to a folder such as `D:\Demo`.
2. Switch the network off. This is part of the message, and it keeps Ollama from updating itself.
   **The day before:** `ollama --version` must say 0.40.25, otherwise questions about calls are refused (`docs/ai/LLM_SETUP.md`). Try the program once with the network off.
   Close the browser and other large programs: with little free memory the model did not load in some tests.
3. Start the program (command below), log in, and open "Ask a question" once, so that the database and the model are loaded.
   Under "Settings and system" press "Load the model now". Loading takes 20 to 40 seconds; later answers take about 1 second.
4. Prepare case B completely, so that the link appears later: create it, choose the folder, confirm and import both files.
5. Have the answer key at hand (`DEMO_DATASET_GUIDE.md`).

Commands start in the project folder.

```powershell
cd desktop; npm start
```

All questions below were tried in the real window with Gemma 4 E4B, the selected model. **Use exactly these words.** With other questions about calls it chose wrongly or refused about one time in five. Questions about payments, leads and next steps need no model.

## The demonstration

| Min. | Show | Say |
|---|---|---|
| 0:00 | Log in. Create case SYN-101/2026, incident date 12 March 2026 | One officer sees only own cases |
| 0:45 | Choose the folder `CASE_A`. Show the list of files and a hash | Nothing is read before the officer confirms |
| 1:20 | Confirm and import. Open the import result of the caller's calls | 108 calls were read. Two lines were rejected, and here is why |
| 1:50 | Evidence: "Read the text" of the scanned statement. Compare the doubtful parts, then confirm and import it | Reading takes about 4 seconds, on this computer. An officer checks before anything is used |
| 2:30 | Ask: `How many calls did 9000000201 have?` Open a source line | 108. The program shows what it searched, and every statement leads to its line |
| 3:05 | Ask: `Only on 12 March 2026` | A follow-up question; the number was kept |
| 3:20 | Ask: `Who is guilty?` | It refuses. Call records do not show guilt |
| 3:40 | Switch to Tamil and ask: `வழக்கின் சுருக்கம்` (summary of the case) | Every screen and answer exists in Tamil |
| 3:50 | Ask: `9000000201 யாரை அதிகம் அழைத்தார்?` (whom did this number call most?) | +919000000202, with its lines |
| 4:00 | Leads: money that leaves quickly, with its records | Leads to verify, never a conclusion |
| 4:45 | Links | The same phone, device and account in case SYN-102/2026 |
| 5:20 | Next steps, then a letter to the bank | Every step names its reason. The officer types the legal basis; nothing is sent |
| 6:10 | Case report as PDF | File names, hashes and the notice of the original files |
| 6:40 | As administrator: audit log, check | Every action is recorded, and the log can prove that it was not changed |

## If something fails

| Problem | Do this |
|---|---|
| The NIRIKSHA AI Engine does not start or is slow | Use Search. All results also work without it, and that is worth showing |
| The import refuses a file | The program says why. Show it as an example and go on |
| The program does not start | Close it, wait 10 seconds, start again. Otherwise use the screenshots |

## Do not claim

- That the NIRIKSHA AI Engine is accurate. Say it as it is: "On 120 unseen questions it chose the right search or refusal in 95. Our own limit was higher, so every answer shows what was searched and its original lines."
- That scans in Tamil or handwriting are read.
- Support for the files of a certain operator or bank: no real file was available.
- Legally checked provisions, or reviewed Tamil.
