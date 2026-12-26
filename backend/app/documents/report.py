"""The case report (FR-9.3, FR-4.3) as blocks, from the case summary.

Matches with other cases are left out: an officer who is assigned to this case only may
read its documents, but not know of the author's other cases. The program shows them.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.documents import render
from app.documents.templates import DISCLAIMER, Block, Heading, Language, Table, Text
from app.investigation.analysis_models import CaseSummary, Reference
from app.investigation.analysis_text import moment
from app.investigation.models import Case

_SHOWN = 3  # lines named per finding; the program shows all of them
_WORDS = {
    "en": {
        "title": "Case report", "case": "Case", "number": "Crime number",
        "incident": "Date of incident", "station": "Station", "district": "District",
        "about": "Description", "coverage": "Imported records",
        "CDR": "Call records", "IPDR": "Internet sessions", "BANK_STATEMENT": "Bank transactions",
        "from": "First record", "to": "Last record", "leads": "Leads to verify",
        "leads_note": "These leads follow from fixed rules. They do not show an offence and must be "
                      "verified by the investigating officer.",
        "steps": "Suggested next steps", "none": "None found.",
        "source": "Source", "line": "line", "more": "and {n} more", "files": "Source files",
        "file": "File", "type": "Type", "rows": "Records", "rejected": "Rejected lines",
        "by": "Prepared by", "at": "Prepared at", "with": "Prepared with",
    },
    "ta": {
        "title": "வழக்கு அறிக்கை", "case": "வழக்கு", "number": "குற்ற எண்",
        "incident": "சம்பவ தேதி", "station": "காவல் நிலையம்", "district": "மாவட்டம்",
        "about": "விவரம்", "coverage": "இறக்குமதி செய்யப்பட்ட பதிவுகள்",
        "CDR": "அழைப்புப் பதிவுகள்", "IPDR": "இணைய அமர்வுகள்",
        "BANK_STATEMENT": "வங்கிப் பரிவர்த்தனைகள்", "from": "முதல் பதிவு", "to": "கடைசிப் பதிவு",
        "leads": "சரிபார்க்க வேண்டிய தகவல்கள்",
        "leads_note": "இவை நிலையான விதிகளின்படி கண்டறியப்பட்டவை. இவை குற்றத்தைக் காட்டவில்லை; "
                      "புலனாய்வு அதிகாரி சரிபார்க்க வேண்டும்.",
        "steps": "பரிந்துரைக்கப்படும் அடுத்த படிகள்",
        "none": "எதுவும் இல்லை.", "source": "ஆதாரம்", "line": "வரி", "more": "மேலும் {n}",
        "files": "மூலக் கோப்புகள்", "file": "கோப்பு", "type": "வகை", "rows": "பதிவுகள்",
        "rejected": "நிராகரிக்கப்பட்ட வரிகள்", "by": "தயாரித்தவர்", "at": "தயாரித்த நேரம்",
        "with": "பயன்படுத்திய மென்பொருள்",
    },
}


def _place(source: Reference, words: dict[str, str]) -> str:
    sheet = f", {source.source_place}" if source.source_place else ""
    return f"{source.original_filename}{sheet}, {words['line']} {source.source_row}"


def _sources(records: Sequence[Reference], count: int, words: dict[str, str]) -> str:
    shown = "; ".join(_place(record, words) for record in records[:_SHOWN])
    more = count - min(len(records), _SHOWN)
    return shown + (f" ({words['more'].format(n=more)})" if more > 0 else "")


def body(case: Case, summary: CaseSummary, language: Language) -> list[Block]:
    words = _WORDS[language]
    blocks: list[Block] = [
        Heading(words["title"]),
        Table(((words["number"], case.crime_number),
               (words["incident"], case.incident_date.isoformat()),
               (words["station"], case.station), (words["district"], case.district),
               (words["about"], case.description or "-")), (1, 3)),
        Heading(words["coverage"], 2),
        Table((*((words[kind], str(count)) for kind, count in summary.counts.items()),
               (words["from"], moment(summary.first_at) if summary.first_at else "-"),
               (words["to"], moment(summary.last_at) if summary.last_at else "-")), (1, 3)),
        Heading(words["leads"], 2), Text(words["leads_note"]),
    ]
    for lead in summary.leads:
        text = lead.text_ta if language == "ta" else lead.text_en
        sources = _sources(lead.records, lead.record_count, words)
        blocks.append(Text(f"{text}\n{words['source']}: {sources}"))
    if not summary.leads:
        blocks.append(Text(words["none"]))
    blocks.append(Heading(words["steps"], 2))
    steps = [step for step in summary.next_steps if step.code != "COMPARE_WITH_CASE"]
    for step in steps:
        text = step.text_ta if language == "ta" else step.text_en
        source = f"\n{words['source']}: {_sources(step.records, len(step.records), words)}"
        blocks.append(Text(text + (source if step.records else "")))
    if not steps:
        blocks.append(Text(words["none"]))
    return blocks


def closing(
    case: Case, summary: CaseSummary, officer: str, created_at: str, language: Language
) -> list[Block]:
    """What FR-4.3 demands of every report, so it is added to supplied templates as well."""
    words = _WORDS[language]
    rows = [(words["file"], words["type"], "SHA-256", words["rows"], words["rejected"])]
    rows += [(file.original_filename, file.category or "-", file.sha256, str(file.rows_imported),
              str(file.rows_rejected)) for file in summary.files]
    return [Heading(words["files"], 2), Table(tuple(rows), (5, 3, 9, 2, 3)),
            Text(signature(case, officer, created_at, language)),
            Text(f"{words['with']}: {render.PRODUCT}, {render.TAGLINE}"), Text(DISCLAIMER)]


def signature(case: Case, officer: str, created_at: str, language: Language) -> str:
    """For every document: case number, person and time (FR-4.3)."""
    words = _WORDS[language]
    return (f"{words['number']}: {case.crime_number} | {words['by']}: {officer} | "
            f"{words['at']}: {created_at}")
