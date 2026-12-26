# Check with the network switched off

**Status: BLOCKED. Waiting for you, about 5 minutes for part A.** The assistant cannot do it: without a network it stops working itself. Everything that can be checked with the network on was checked (section 4).

Part A decides milestone 4. Part B is an extra look with your own login.

## 1. Before

1. Close NIRIKSHA. Close large programs such as the browser: the model needs about 6 GB of memory.
2. With the network still on, build the window once:

```powershell
cd 'C:\PR@jE3T$\TN Hackton - 2026\desktop'; npm run build:dev
```

3. **Switch on flight mode. If a network cable is connected, pull it out. End any VPN.**

## 2. Part A: automatic check

It uses its own database in a temporary folder and invented data. Your real database is not opened. A window opens and works by itself for about a minute. Do not click into it.

```powershell
cd 'C:\PR@jE3T$\TN Hackton - 2026\backend'; .venv\Scripts\python.exe -m scripts.check_full_start --offline
```

If it says "the network is still on", nothing was started: look at step 3 again.

At the end there are six lines. **All six must begin with PASS:**

| Line | What it covers |
|---|---|
| every step in the window passed | Login, a new case, reading a folder, SHA-256 of all six files calculated a second time by another program, import of five files, questions in English, Tamil and Tamil in English letters, asking back for a missing number, a second officer sees nothing |
| the programs were seen | Backend, PostgreSQL and Ollama really ran on this computer |
| no connection to another computer was seen | Looked at several times a second |
| nothing listened for other computers | Only 127.0.0.1 |
| every program ended with the window | Nothing stays behind |
| the network was off at the start and at the end | Checked by the program, not only by you |

The result is saved in `backend/build/full-start/offline-result.txt`. **Switch the network on again and tell the assistant that it is done.** It reads the file, and only then milestone 4 can become PASS or FAIL.

## 3. Part B: with your own login (optional, 5 minutes)

This uses your normal database. Use invented data only. The numbers need the files of `synthetic-data/CASE_A`.

```powershell
cd 'C:\PR@jE3T$\TN Hackton - 2026\desktop'; npm start
```

| Step | Expected | Result |
|---|---|---|
| Log in | Overview opens, no warning about a connection | |
| Open a case and import files from `synthetic-data/CASE_A` | Import finishes, SHA-256 is shown | |
| Ask: How many calls did 9000000201 have? | 108, with sources | |
| Ask: 9000000201 யாரை அதிகம் அழைத்தார்? | +919000000202 | |
| Open a source of an answer | The original line is shown | |
| Make a report | The PDF opens | |
| Close and start again, still without a network | Everything is still there | |

## 4. What was checked with the network on

| Check | Result |
|---|---|
| Complete start to end, 26 December 2026 | Several looks a second at every program of NIRIKSHA: no connection to another computer, nothing listening for other computers. Very short connections could be missed |
| Addresses in the program | Backend, database and Ollama use 127.0.0.1 only |
| Ollama | Started by the program with online functions off; the program refuses to go on if Ollama says they are on |

| Needed from outside | When |
|---|---|
| Python and Node packages, PostgreSQL, Ollama, the model | Only for the installation |
| During use | Nothing known |
