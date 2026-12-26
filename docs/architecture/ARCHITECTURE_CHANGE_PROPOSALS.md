# Architecture change proposals

Earlier proposals, with their approval, are in `docs/planning/ARCHITECTURE_CHANGE_PROPOSAL.md`. The architecture itself did not change. These are decisions taken while building.

| No. | Change | Reason | Effect | State |
|---|---|---|---|---|
| 1 | The assistant uses its own Ollama process | The one in the taskbar may use cloud functions | Offline is certain; the model needs memory only while in use | Built |
| 2 | The model writes no text for the officer | Its sentences cannot be checked as strictly as numbers | Answers are plain, but always checkable | Built |
| 3 | Requests such as "what next?" open a screen | These answers are calculated by code, with sources | Works without a model | Built |
| 4 | One table for each record type instead of a general one | Clear columns, database checks, simple queries | Four similar tables | Built |
| 5 | The planned stores for entities and analysis runs are not used by the analysis | Links are found directly in the records, so they can never be out of date | A large case takes some seconds | Built |
| 6 | The database anonymises data by itself | FR-1.3 and FR-15.6 pull in different directions | The administrator never sees raw data | Built, see question 9.2 |
| 7 | Excel and PDF are read in a process with limits | Files come from outside | A bad file cannot stop the program | Built |
| 8 | New libraries: fpdf2, uharfbuzz, fontTools, python-docx, xlrd | PDF with correct Tamil, DOCX, old Excel files | All run offline; fpdf2 is LGPL | Built, see question 10.3 |

Not added: more services, a graph database, a message queue, more agents, Docker.
