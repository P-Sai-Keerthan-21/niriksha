# NIRIKSHA: demonstration data

Everything is invented. The files are in `synthetic-data/` and can be written again at any time with the same content:

Commands start in the project folder.

```powershell
cd backend; .venv\Scripts\python.exe -m scripts.make_demo_data ..\synthetic-data
```

## The story

On 12 March 2026 a caller (`+919000000201`) rings many people. One of them (`+919000000101`) pays Rs 50,000 into the account `000111222333`. Within 25 minutes Rs 48,000 leave it again. The same caller, phone and account appear in a second case.

## Case A, crime number SYN-101/2026, incident date 12 March 2026

| File | Content |
|---|---|
| `SYN_A_CDR_caller.csv` | 108 calls of the caller, three lines above the header, and 2 lines that must be rejected |
| `SYN_A_CDR_account_holder.xlsx` | 28 calls of the account holder, as Excel |
| `SYN_A_BANK_statement.csv` | 5 payments |
| `SYN_A_IPDR_sessions.csv` | 3 internet sessions |
| `SYN_A_CAF_caller.pdf` | Subscriber form of the caller, as PDF |
| `SYN_A_BANK_receiver_scan.pdf` | A bank statement as a slightly turned picture: must be shown as "needs OCR". After reading: account `555444333222`, 3 rows, Rs 30,000 in and Rs 30,000 out |

## Case B, crime number SYN-102/2026, incident date 17 March 2026

| File | Content |
|---|---|
| `SYN_B_CDR_victim.csv` | 4 calls of a second victim, two with the same caller |
| `SYN_B_BANK_statement.csv` | A payment of Rs 25,000 to the same account |

## What the program must find

| Question | Expected |
|---|---|
| Calls of the caller in case A | 108, of them 84 outgoing, with 35 contacts |
| Most frequent contact | `+919000000202`, 23 calls |
| Calls with the victim | 3 |
| Leads | night calls, a busy day, forwarding by `+919000000301`, money that leaves quickly, round amounts, a shared IP address, calls near payments |
| Links with case B | the caller, the second victim, the device, the account |

`EXPECTED.json` holds the full answer key. The generator counts it while writing the story; the test `test_demo_integration.py` compares the program with it. Do not put it in a case folder.
