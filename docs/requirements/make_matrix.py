"""Writes REQUIREMENT_TRACEABILITY_MATRIX.md. The wording is read from the official PDF.

    backend\\.venv\\Scripts\\python.exe docs\\requirements\\make_matrix.py

Fails if an ID is missing, or if a named test file does not exist.
"""

from __future__ import annotations

import re
from pathlib import Path

import pypdf

ROOT = Path(__file__).resolve().parents[2]
COUNTS = {1: 4, 2: 4, 3: 5, 4: 4, 5: 6, 6: 5, 7: 5, 8: 6, 9: 3, 10: 2, 11: 3, 12: 6, 13: 3, 14: 3,
          15: 12}
T, F, P, N, B = ("IMPLEMENTED AND TESTED", "IMPLEMENTED, NOT FULLY TESTED", "PARTIALLY IMPLEMENTED",
                 "NOT IMPLEMENTED", "BLOCKED")
A, C, Q, D, AS = ("test_auth_integration", "test_cases_integration", "test_query_integration",
                  "test_documents_integration", "test_assistant_integration")
AN, IM, RI, CO, AD = ("test_analysis_integration", "test_cdr_import_integration",
                      "test_record_import_integration", "test_conversation_integration",
                      "test_administration_integration")
# id: module, API or screen, tests, status, gap
ROWS: dict[str, tuple[str, str, str, str, str]] = {
    "FR-1.1": ("app/auth", "POST /auth/login; Login", f"{A}, test_auth_units", T, ""),
    "FR-1.2": ("app/auth/users.py", "/admin/users; Administration", A, T, ""),
    "FR-1.3": ("app/routes/dependencies.py, row-level security", "every route",
               f"test_auth_units, {C}, {AD}", T, "Question: how this fits the anonymised export"),
    "FR-1.4": ("app/auth/passwords.py, sessions.py", "/auth/lock, /auth/unlock; Lock screen",
               f"{A}, test_auth_units", T, "Argon2id"),
    "FR-2.1": ("app/investigation", "POST /cases; Cases", C, T, ""),
    "FR-2.2": ("app/investigation/service.py", "POST /cases/{id}/folder; Evidence", C, T, ""),
    "FR-2.3": ("overview_service.py", "GET /cases, /cases/{id}/history; Dashboard, Cases",
               f"{C}, {CO}", T, ""),
    "FR-2.4": ("analysis_repository.py", "GET /cases/{id}/links; Links",
               f"{AN}, {CO}, test_demo_integration", T,
               "Names match only when written the same way"),
    "FR-3.1": ("file_types.py, file_probe.py", "POST /cases/{id}/scan; Evidence",
               f"test_file_types, {C}", T, ""),
    "FR-3.2": ("inventory", "GET /cases/{id}/evidence; Evidence", C, T, ""),
    "FR-3.3": ("service.py", "POST .../evidence/confirm; Evidence", f"{C}, {IM}", T, ""),
    "FR-3.4": ("file_probe.py", "POST .../category; Evidence", f"test_file_types, {RI}", T,
               "Only invented layouts tested"),
    "FR-3.5": ("file_probe.py", "Evidence", f"test_file_types, {C}", T, ""),
    "FR-4.1": ("app/evidence, service.py", "POST /cases/{id}/scan",
               f"{C}, test_investigation_units", T, ""),
    "FR-4.2": ("file reading", "POST .../verify; Evidence", f"{C}, test_demo_integration", T, ""),
    "FR-4.3": ("app/documents/report.py", "POST /cases/{id}/documents; Documents", D, T, ""),
    "FR-4.4": ("app/documents/service.py", "Documents", D, T, ""),
    "FR-5.1": ("app/parsers/cdr.py", "POST .../import; Evidence",
               f"test_cdr_parser, {IM}, {RI}, test_table_source_parser", T,
               "Real operator layouts not available"),
    "FR-5.2": ("app/parsers/ipdr.py", "POST .../import", f"test_ipdr_parser, {RI}", T,
               "Real operator layouts not available"),
    "FR-5.3": ("app/parsers/caf.py", "POST .../import", f"test_caf_parser, {RI}", T,
               "Real forms not available; Tamil forms not tested"),
    "FR-5.4": ("app/parsers/bank.py", "POST .../import",
               f"test_bank_parser, {RI}, test_table_source_parser", T,
               "Real bank layouts not available"),
    "FR-5.5": ("every record table", "POST /cases/{id}/sources; Source panel", f"{IM}, {AN}", T,
               ""),
    "FR-5.6": ("import_repository.py", "GET .../imports; Import result", IM, T, ""),
    "FR-6.1": ("file_probe.py", "Evidence (status: needs OCR)", "test_file_types", T, ""),
    "FR-6.2": ("app/ocr", "POST .../evidence/{id}/ocr; Evidence, Read the text", "test_ocr_integration", T,
               "Printed English and digits. No Tamil, no handwriting. No real scan was available"),
    "FR-6.3": ("app/ocr/store.py", "GET .../ocr; Evidence, Source panel", "test_ocr_integration", T, ""),
    "FR-6.4": ("app/ocr/service.py", "POST .../ocr/review; Evidence. Limit: Settings", "test_ocr_integration", T,
               "The lowest confidence of 95 percent is our proposal"),
    "FR-6.5": ("analysis_repository.py, app/assistant", "Investigation, Source panel", "test_ocr_integration", T, ""),
    "FR-7.1": ("app/assistant", "POST .../conversations/{id}/questions; Investigation", f"{AS}, {CO}, test_desktop_integration",
               P, "Works with Gemma 4 E4B in the real window. On unseen questions about calls the right search was "
                  "chosen for 24 of 30 in English; our own limit is 28"),
    "FR-7.2": ("reading.py, answer_text.py", "Investigation",
               "test_assistant_reading, test_answer_tamil, test_follow_up, test_desktop_integration", P,
               "Unseen questions: Tamil 25, mixed 23, romanised 23 of 30; our limit is 24. Tamil texts and questions "
               "were written by a machine and not reviewed"),
    "FR-7.3": ("answer_service.py", "Investigation, Source panel", f"test_answer_integration, {AS}",
               T, "Links to other cases are shown on their own screen"),
    "FR-7.4": ("planner.py, answer_service.py", "Investigation",
               f"test_answer_integration, {AS}, test_assistant_planning", T, ""),
    "FR-7.5": ("follow_up.py", "Investigation", f"test_follow_up, {CO}", T, ""),
    "FR-8.1": ("analysis_service.py", "POST /cases/{id}/profile; Number", AN, T, ""),
    "FR-8.2": ("query_repository.py", "/cases/{id}/queries/*; Search", Q, T, ""),
    "FR-8.3": ("analysis_repository.py", "POST .../indicators, GET .../links; Leads, Links",
               f"{AN}, test_demo_integration", T, "Payments without a clock time cannot be matched"),
    "FR-8.4": ("analysis_repository.py", "POST .../indicators; Leads",
               f"{AN}, test_demo_integration", T, "Thresholds are our proposals"),
    "FR-8.5": ("analysis_repository.py", "POST .../indicators; Leads",
               f"{AN}, test_demo_integration", T, "Thresholds are our proposals"),
    "FR-8.6": ("analysis_text.py", "Leads", AN, T, ""),
    "FR-9.1": ("analysis_service.py", "GET .../guidance; Next steps", f"{AN}, test_assistant_views",
               T, "Fixed rules; list to be confirmed by an officer"),
    "FR-9.2": ("analysis_service.py", "Next steps", AN, T, ""),
    "FR-9.3": ("analysis_service.py", "GET .../summary; Case summary", f"{AN}, {D}", T, ""),
    "FR-10.1": ("legal.py, views.py", "GET .../legal; Legal", f"{D}, test_assistant_views", F,
                "The list covers BNS/IPC, IT Act, PMLA, TRAI, BNSS and BSA. No lawyer has checked it"),
    "FR-10.2": ("legal.py", "Legal", D, T, ""),
    "FR-11.1": ("conversation_store.py", "/cases/{id}/conversations; Investigation", f"{CO}, test_records_chat_integration", T, ""),
    "FR-11.2": ("conversation_store.py, follow_up.py", "Investigation", CO, P,
                "Earlier questions can be listed in the chat; a follow-up uses only the last search"),
    "FR-11.3": ("conversation_store.py", "Investigation", CO, T, ""),
    "FR-12.1": ("views.py, app/documents", "Investigation, Documents", f"test_assistant_views, test_records_chat_integration, {D}",
                T, "The request opens the form, filled in; the officer checks and creates it"),
    "FR-12.2": ("app/documents", "POST /document-templates; Documents", D, T,
                "DOCX and text templates; format to be confirmed"),
    "FR-12.3": ("app/documents/service.py", "Documents", D, T,
                "Numbers, accounts and period are suggested; the officer checks them"),
    "FR-12.4": ("app/documents/render.py", "Documents", D, T, ""),
    "FR-12.5": ("-", "Documents", D, T, "There is no code that sends anything"),
    "FR-12.6": ("app/documents/service.py", "Documents", D, T, ""),
    "FR-13.1": ("app/investigation/audit.py", "Audit log", f"test_investigation_integration, {AD}",
                T, ""),
    "FR-13.2": ("migrations/0001", "GET /admin/audit/verify", f"test_investigation_integration, {AD}",
                T, "A Windows administrator could still change the database files"),
    "FR-13.3": ("app/auth/administration.py", "GET /admin/audit, POST /admin/audit/export; Audit log",
                AD, T, ""),
    "FR-14.1": ("app/db, desktop", "the program", "test_sidecar, test_postgres_lifecycle, test_setup",
                P, "Runs from the project folder. The unsigned package is blocked by Windows Smart App Control here, and was not tried on a second computer"),
    "FR-14.2": ("app/assistant/process.py, runtime.py", "-",
                "test_assistant_model, test_sidecar", T, "Connections were sampled during the whole demonstration: only 127.0.0.1. Not a full recording"),
    "FR-14.3": ("the program", "-", "test_desktop_integration", F,
                "The whole demonstration ran with connections to 127.0.0.1 only (236 looks at Windows' own table). "
                "It was not yet run with the network switched off"),
    "FR-15.1": ("app/assistant, models.json", "System status; Users", "test_model_comparison, test_assistant_model, test_assistant_models_integration", F,
                "Three local models tested. Gemma 4 E4B is selected provisionally; none reached our limits"),
    "FR-15.2": ("models.json, docs/model/MODEL_CARD.md", "-", "test_assistant_model", T,
                "Used as supplied; instruction P3 and checks are described in the model card"),
    "FR-15.3": ("app/assistant", "Investigation", "test_assistant_reading, test_follow_up, test_assistant_views", P,
                "Calls: see FR-7.1 and FR-7.2. Next steps, legal list and documents are done by code, not by the model. "
                "No Tamil reviewer"),
    "FR-15.4": ("answer_service.py", "Investigation", f"test_answer_integration, {AS}", T,
                "All results come from database queries, never from the model"),
    "FR-15.5": ("planner.py, answer_service.py, legal.py", "Investigation",
                f"{AS}, test_assistant_planning, test_assistant_views", T, ""),
    "FR-15.6": ("migrations/0007, administration.py", "POST /admin/anonymised-export; Export", AD, T,
                "What must be removed is to be confirmed"),
    "FR-15.7": ("synthetic-data, benchmark", "-", "test_demo_integration", T,
                "All data is invented"),
    "FR-15.8": ("scripts/compare_models.py", "-", "test_model_comparison", P,
                "Self-contained package with a model does not exist yet"),
    "FR-15.9": ("app/assistant/config.py", "Audit log", f"test_assistant_model, {AS}", P,
                "Recorded for every question; documents are written by code, so they have no model"),
    "FR-15.10": ("docs/model/MODEL_CARD.md", "-", "", F, "Written for the provisional model; nobody else has reviewed it"),
    "FR-15.11": ("scripts/compare_models.py, docs/ai/LLM_MODEL_EVALUATION.md", "-", "test_model_comparison", F,
                 "120 unseen answers for each of three models, results reported. The questions were not checked by a "
                 "Tamil speaker or an officer"),
    "FR-15.12": ("docs/model/MODEL_CARD.md", "-", "", F, "Minimum stated: the one computer that was tested. No smaller one was tried"),
    "NFR-PERF": ("backend", "-", "perf_measure", T, "100,000 calls in 4 to 14 s; chat with Gemma usually under 1 s once loaded, 12 to 25 s for the first question"),
    "NFR-REL": ("app/investigation/service.py", "Evidence", IM, P,
                "One bad file does not stop the others. An interrupted import leaves nothing and is "
                "repeated from the start, not continued"),
    "NFR-USE": ("desktop", "every screen", "", F, "All screens exist in both languages. Tamil not reviewed; not tried by an officer"),
    "NFR-SEC": ("app/server.py, app/db", "-", "test_sidecar, test_config_and_secrets", P,
                "Settings show whether Windows encrypts the drive; the program cannot switch it on"),
}


def official() -> dict[str, tuple[str, str]]:
    pdf = ROOT / "docs" / "Agentic AI for Cybercrime Investigation.pdf"
    text = "\n".join(page.extract_text() for page in pypdf.PdfReader(pdf).pages)
    text = re.sub(r"Page \d of \d|ID Requirement Priority", " ", text)
    found = {}
    for match in re.finditer(r"(FR-\d+\.\d+) (?=The|Each|Every|When|Passwords|Role|An |A |All|"
                             r"Chat|Unsup|After|OCR|Where|Any|Answers|If|Susp|Freq|Cross|Pattern|"
                             r"Fin|On|Conv|Doc|Reports|Gen|Training|Before)(.*?)"
                             r"\b(Mandatory|Optional)\s*(?=\n)", text, re.S):
        words = re.sub(r"(?<=\w)-\s*\n\s*", "-", match[2])
        found[match[1]] = (" ".join(words.split()), match[3])
    summary = " ".join(text[text.index("Category Requirement"):].split())
    for key, word, following in (("PERF", "Performance", "Reliability"),
                                 ("REL", "Reliability", "Usability"),
                                 ("USE", "Usability", "Security"), ("SEC", "Security", None)):
        part = summary.split(f"{word} ", 1)[1]
        found[f"NFR-{key}"] = (part.split(f" {following} ", 1)[0] if following else part.strip(),
                               "Non-functional")
    return found


def result(tests: str) -> str:
    """What the last full run of these test modules said. Never typed by hand."""
    names = [name for name in tests.split(", ") if name and name not in ("test_desktop_integration", "perf_measure")]
    texts = [(ROOT / "backend" / "build" / "test-logs" / f"{name}.log").read_text("utf-8") for name in names]
    if not texts:
        return "run separately" if tests else "no automated test"
    ran = sum(int(re.findall(r"^Ran (\d+) tests?", text, re.M)[-1]) for text in texts)
    good = all(re.search(r"^OK", text, re.M) for text in texts)
    return f"{ran} tests, all passed" if good else f"{ran} tests, FAILED"


def main() -> None:
    wording = official()
    wanted = [f"FR-{s}.{n}" for s, count in COUNTS.items() for n in range(1, count + 1)]
    wanted += ["NFR-PERF", "NFR-REL", "NFR-USE", "NFR-SEC"]
    assert list(ROWS) == wanted, "an ID is missing or in the wrong place"
    assert set(wording) == set(wanted), set(wanted) ^ set(wording)
    kinds = [wording[i][1] for i in wanted]
    assert [kinds.count(k) for k in ("Mandatory", "Optional", "Non-functional")] == [66, 5, 4]
    for _, _, tests, _, _ in ROWS.values():
        for test in filter(None, tests.split(", ")):
            assert (ROOT / "backend" / "tests" / f"{test}.py").is_file(), test
    status = {s: [i for i in wanted if ROWS[i][3] == s] for s in (T, F, P, B, N)}
    lines = [
        "# NIRIKSHA: requirement traceability matrix", "",
        "Written by `make_matrix.py`. The wording and the IDs come from the official PDF. Its section "
        "16 has no IDs, so `NFR-PERF`, `NFR-REL`, `NFR-USE` and `NFR-SEC` are our own labels. How each "
        "requirement was planned is in `docs/planning/REQUIREMENT_TRACEABILITY_MATRIX.md`.", "",
        "| Status | Meaning | Count |", "|---|---|---|",
        f"| {T} | Built, and covered by automated tests on synthetic data | {len(status[T])} |",
        f"| {F} | Built; a check named under Remaining issues is missing | {len(status[F])} |",
        f"| {P} | Something named under Remaining issues is missing, or does not reach its limit | {len(status[P])} |",
        f"| {B} | Cannot go on without a decision or a person outside the project | {len(status[B])} |",
        f"| {N} | - | {len(status[N])} |", "",
        "Total: 66 mandatory, 5 optional, 4 non-functional. Tested does not mean accepted: no "
        "officer has tried the program, and no real file was available.", "",
        "Tests are in `backend/tests/`. **Result** is read from the logs of the last full run of `scripts/run_tests.py`; "
        "`test_desktop_integration` and `perf_measure` are run separately, see `docs/testing/LLM_TEST_REPORT.md`.", "",
        "| ID | Priority | Official requirement | Module | API or screen | Tests | Result | Status | Remaining issues |",
        "|---|---|---|---|---|---|---|---|---|"]
    for key in wanted:
        module, screen, tests, state, gap = ROWS[key]
        cells = (key, wording[key][1], wording[key][0], module, screen, tests or "none", result(tests), state,
                 gap or "-")
        lines.append("| " + " | ".join(cell.replace("|", "\\|") for cell in cells) + " |")
    target = Path(__file__).with_name("REQUIREMENT_TRACEABILITY_MATRIX.md")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print({state: len(ids) for state, ids in status.items()})


if __name__ == "__main__":
    main()
