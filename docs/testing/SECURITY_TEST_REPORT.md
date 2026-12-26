# NIRIKSHA: security test report

> The AI part was reviewed again with three real models: `docs/security/LLM_SECURITY_REVIEW.md`.

23 December 2026. Synthetic data only. Two reviews were done by AI agents that had not written the code, not by a human expert.

## 1. Second review (evening): text recognition, record questions, window

15 findings. 13 are corrected, most with a test. Two remain as limits.

| Finding | State |
|---|---|
| A stored answer showed links to other cases to a colleague who may not open those cases | Fixed. Lines are filtered for each reader |
| Text read with low confidence was dropped without a word | Fixed. The place is shown as doubtful |
| A correction replaced what the machine had read | Fixed. Both are kept, with name and time; the database refuses changes |
| A page could be compared twice, and a run could end without a record in the audit log | Fixed. Start and every kind of end are recorded |
| A page that nobody can read could block a file, or vanish from it | Fixed. An officer leaves it out on purpose; the import says so |
| Reading went on after logout | Fixed |
| Looking at a scanned page was not recorded | Fixed |
| The window kept asking after the backend had refused | Fixed |
| **The process that opens scans and PDFs is not a full sandbox.** It has limits for memory, time and further processes, and Python code in it cannot use the network. A fault inside a C library could get around the last point | **Known limit** |
| **Very large, dense scans** can exceed the 64 MB limit of one answer, and then cannot be shown | **Known limit** |

For real use, add a Windows firewall rule that forbids the program any connection to other computers.

## 2. First review (earlier the same day)

| No. | Severity | Finding | State |
|---|---|---|---|
| 1 | High | A supplied Word template could carry hidden links, fields, embedded objects or HTML into a finished letter. Word might then contact another computer | Fixed. Only listed parts, relations and fields are allowed. Eight attack files are tests |
| 2 | High | A saved case report named the author's other cases. An officer assigned to one case could read them there | Fixed. Reports leave out matches with other cases |
| 3 | Medium | A tiny template with a huge table could block the program | Fixed. Limits are checked when the template is added |
| 4 | Medium | Documents are normal files. Officers who share one Windows account can open each other's documents in Explorer | **Open, needs a decision** (question 9.6) |
| 5 | Medium | The anonymised export could be traced back by someone who knows one real call or payment | Reduced. Each case has its own codes and date shift; times, durations and amounts are rounded. **It cannot be excluded** |
| 6 | Low | A very long sheet name in an Excel file stopped the import without a record | Fixed |
| 7 | Low | An interrupted first start could block later attempts | Fixed |

## 3. Protection that tests cover

| Area | Tested |
|---|---|
| Login | Wrong password, lock after 5 attempts, session needed on every route, tokens in no log |
| Case isolation | Every case route refuses another officer; the database refuses it as well |
| Administrator | No case route, no case data in the audit log or export |
| Database role | Cannot change tables, delete the audit log or act as owner |
| Audit log | Chained hashes; a change is found |
| Evidence | Opened for reading only, hash checked at import, paths outside the case folder refused |
| Files from outside | Excel, PDF and pictures run in a process with limits on memory, time and further processes. This limits damage; it is not a full sandbox |
| CSV export | Cells that start like a formula are made harmless |
| AI model | Text in a question cannot start other actions; a plan with unknown fields or foreign numbers is refused; the model gets no evidence text |
| Network | Program and database listen on 127.0.0.1 only |

## 4. Known faults in libraries

Compared with public lists on 23 December 2026.

| Part | Result |
|---|---|
| Window, delivered libraries | 0 known faults |
| Window, build tools only | 10 (5 high, 5 moderate), all below `electron-builder`. No compatible correction exists. They are not part of the program |
| Backend, 57 packages | 1 moderate: Pillow 13.0.0, function `ImageMath`. The program does not use it. No corrected version is listed |
| `pip` 25.0.1 | Several. Only used to install; not in the package |

**Compared again on 26 December 2026:** delivered parts of the window 0; build tools 8 (1 high in `tar`, 7 moderate); Python, now 49 packages, 1 moderate (Pillow, `ImageMath`). Neither the program nor the text recognition package uses `ImageMath`.

## 5. What the anonymised export contains

| Removed | Replaced by codes | Made coarse |
|---|---|---|
| Names, addresses, birth dates, identity documents, email, descriptions, references, file names, original lines | Numbers, accounts, devices, IP addresses, cells, cases | Dates are moved; times to 15 minutes, durations to minutes, data volume to MB, amounts to two digits |

The file must be handled as confidential. It is not used to train anything.

## 6. Not tested

- Word and LibreOffice with the attack files
- The complete program with the network switched off
- A port scan from a second computer
- Files made to attack the PDF and Excel libraries themselves
- Disk encryption: the settings show whether Windows encrypts the drive, but the program cannot switch it on
