# Questions for Keerthan

Work continued without waiting. Where an answer was missing, the recommendation below is what the program does now. **Blocking** means that something cannot be finished before the answer.

## 1. Hackathon and problem statement

| No. | Question | Why it matters | Options | Recommendation | Depends on it | Blocking |
|---|---|---|---|---|---|---|
| 1.1 | In what form and length must the abstract be handed in? | It is due on Sunday 27 December | Portal form; PDF; slides | Ask the organisers today | `ABSTRACT_OUTLINE.md` | **Yes, for the abstract** |
| 1.2 | What do the judges score, and with what weight? | Decides what to polish | - | Until known: live demo, accuracy, security, Tamil | Demo order | No |
| 1.3 | Is an installer expected, or a demo on your own computer? | Effort in January | Both; demo only | Demo on your computer, installer as a bonus | Packaging | No |

## 2. Product functionality

| No. | Question | Why it matters | Options | Recommendation | Depends on it | Blocking |
|---|---|---|---|---|---|---|
| 2.1 | Must crime numbers be unique? | Two stations may use the same number | Unique; warning; allowed | Allowed, because the official text says nothing | Case form | No |
| 2.2 | May several officers share one computer? | Decides who sees which case | Yes, separate cases; no | Yes. Each officer sees only own and assigned cases | Isolation | No |
| 2.3 | OCR was built, as your last brief asked. Is a lowest confidence of 95 percent sensible? | Below it, an officer must compare the page | 80 to 99 percent | 95; an administrator can change it | Scanned files | No |
| 2.4 | Must Tamil scans and handwriting be read? | The present reader cannot do it; a Tamil model would be another download | Yes; no | No, for the hackathon | Scanned files | No |

## 3. Investigation workflows

| No. | Question | Why it matters | Options | Recommendation | Depends on it | Blocking |
|---|---|---|---|---|---|---|
| 3.1 | Are the limits for leads sensible? | They decide what is reported | See the list below | Keep them; the officer can change them in every search | Leads | No |
| 3.2 | Are the suggested next steps those an officer would take? | Fixed rules, written without an officer | - | Ask one investigating officer | Next steps | No |
| 3.3 | What does "last 7 days" mean? | Changes counts | Today and the 6 days before; the last 7 full days | Today and the 6 days before | Questions | No |
| 3.4 | What does "last week" mean? | Changes counts | The Monday to Sunday before; the last 7 days | Monday to Sunday | Questions | No |
| 3.5 | Which hours are "at night"? | Changes counts | Fixed hours; ask | In a question: ask. For leads: 23:00 to 05:00 | Questions, leads | No |
| 3.6 | "Calls from 5 March": only that day or since then? | Changes counts | Day; since; ask | Ask | Questions | No |

Limits for leads: at least 3 calls at night; a day with at least 10 calls and 3 times the average of the other days; an outgoing call within 10 seconds of an incoming one, at least twice; at least 80 percent of a credit of Rs 1,000 or more leaving within 60 minutes; round amounts from Rs 10,000 in steps of Rs 1,000; a call within 15 minutes of a payment.

## 4. Languages and Tamil terminology

| No. | Question | Why it matters | Options | Recommendation | Depends on it | Blocking |
|---|---|---|---|---|---|---|
| 4.1 | Who can review the Tamil texts? | All Tamil was written by a machine | You; a friend; a police contact | A Tamil speaker who knows police wording | Screens, answers, letters, legal list | **Yes, for FR-7.2 and FR-15.3** |
| 4.2 | Which Tamil words does the police use for CDR, IPDR, CAF, lead, evidence? | Officers must recognise them | Tamil; English in Tamil letters; English | Keep the abbreviations in English | Dictionary | No |
| 4.3 | Should typed Tamil in English letters ("netru calls") be supported? | Common in daily use | Yes; no | Yes, in part. The word list needs review | Questions | No |

## 5. AI model

| No. | Question | Why it matters | Options | Recommendation | Depends on it | Blocking |
|---|---|---|---|---|---|---|
| 5.1 | May the three candidate models be downloaded (16 GB)? | You stopped this. Without it there is no chosen model and no measured accuracy | All three; only Gemma 4 E4B (6.1 GB); none | Gemma 4 E4B first | FR-15.1, 15.3, 15.11, 15.12 | **Yes** |
| 5.2 | Are model licences with special terms allowed? | "Openly licensed" is not defined | OSI licences only; also others | Prefer Apache 2.0 | Model choice | No |
| 5.3 | May the unfinished Gemma download be deleted? | It takes up space | Keep; delete | Keep it if 5.1 is likely | Disk space | No |

## 6. UI and UX

| No. | Question | Why it matters | Options | Recommendation | Depends on it | Blocking |
|---|---|---|---|---|---|---|
| 6.1 | May a police emblem be used? | Needs permission; could look official | Yes, with permission; no | No emblem | Start screen, reports | No |
| 6.2 | Is there a final product name? | Window, installer, abstract | - | **Decided on 23 December 2026: NIRIKSHA** (before: working name "TN Investigation") | Packaging | No |

## 7. Report formats

| No. | Question | Why it matters | Options | Recommendation | Depends on it | Blocking |
|---|---|---|---|---|---|---|
| 7.1 | Can you get a real letter to an operator and to a bank, with names removed? | Our wording is invented | - | Ask a police contact | Letters | No |
| 7.2 | In which format will officers supply templates? | FR-12.2 does not say | DOCX with `{{field}}`; other | DOCX, and text for emails | Templates | No |
| 7.3 | Should the legal basis stay a field that the officer types? | FR-10.1 forbids naming laws unasked | Typed; suggested on request | Typed | Letters | No |

## 8. Evidence formats

| No. | Question | Why it matters | Options | Recommendation | Depends on it | Blocking |
|---|---|---|---|---|---|---|
| 8.1 | Can you get real column headers of CDR, IPDR, CAF and bank files? Headers are enough, no data | All layouts are invented | - | Ask for headers only | Import | No, but the largest risk in practice |
| 8.2 | How do real records show call forwarding? | We only infer it from times | A call type; two calls | Keep the rule, add the call type when known | Leads | No |

## 9. Security and privacy

| No. | Question | Why it matters | Options | Recommendation | Depends on it | Blocking |
|---|---|---|---|---|---|---|
| 9.1 | What must the anonymised export remove? | FR-15.6 does not list it | See `SECURITY_TEST_REPORT.md` | Keep amounts and clock times; replace or drop the rest | Export | No |
| 9.2 | An administrator may not work with case data, but shall anonymise it. Is our solution acceptable? | The two rules pull in different directions | The database anonymises; the administrator sees raw data | The database anonymises before anyone sees it | Export | No |
| 9.3 | What does "encrypted at rest where supported" require? | NFR-SEC | BitLocker; own encryption | BitLocker as a condition for installation | Installation | No |
| 9.4 | Conversations can be archived but not deleted. Is that right? | They show what an officer was told | Archive; delete | Archive | Conversations | No |
| 9.5 | Who in the Legal Cell can check the list of provisions? | It was written from general knowledge | - | Show it in the demo only with the notice | Legal screen | **Yes, before real use** |
| 9.6 | Will several officers share one Windows account? | Reports are normal files, so anyone with that account can open them | One Windows account per officer; encrypted documents | One Windows account per officer, as a condition for installation | Documents | No, but before real use |

## 10. Deployment and packaging

| No. | Question | Why it matters | Options | Recommendation | Depends on it | Blocking |
|---|---|---|---|---|---|---|
| 10.1 | May a second, temporary database folder be created to test the first start? | You ruled out another cluster, so this part is tested only with a stand-in | Yes, in a temporary folder; test on a second computer | A second computer | First start | **Yes, for the installer** |
| 10.4 | Windows Smart App Control on this computer blocks the packaged program, because it is not signed. How should it be delivered? | Without a signature it will also be blocked on other computers with this setting | Buy a code-signing certificate; run from the project folder; a test computer without this setting | Run from the project folder for the demo. Do not switch the protection off | Installer | **Yes, for the installer** |
| 10.2 | What computers do officers have? | Decides the model size | - | Plan for 16 GB RAM and a graphics card with 8 GB | FR-15.12 | No |
| 10.3 | fpdf2 and psycopg have the LGPL licence. Is that acceptable? | All other parts are more permissive | Keep; replace | Keep; they are used unchanged | PDF files, database access | No |

## 11. Demo

| No. | Question | Why it matters | Options | Recommendation | Depends on it | Blocking |
|---|---|---|---|---|---|---|
| 11.1 | Which computer is used on 29 January? | The assistant needs a graphics card | Yours; theirs | Yours | Demo | No |
| 11.2 | How long is the presentation? | Order of the demo | - | The guide fits in 7 minutes | `DEMO_GUIDE.md` | No |

## 12. Future features

| No. | Question | Why it matters | Options | Recommendation | Depends on it | Blocking |
|---|---|---|---|---|---|---|
| 12.1 | What should follow first: a picture of the relationships, or a comparison of repeated searches? | Time after the prototype | - | The picture of the relationships | - | No |

## 13. Other

| No. | Question | Why it matters | Options | Recommendation | Depends on it | Blocking |
|---|---|---|---|---|---|---|
| 13.1 | May I make a first commit? | **Nothing can be restored today.** One mistake could destroy the work | Local commit; not yet | A local commit now, nothing published | Backup | No, but urgent |
