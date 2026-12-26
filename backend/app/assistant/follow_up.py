"""A question that only changes the last search, such as "now only incoming calls".

Code keeps the last search and applies the change. The model may choose another kind of
search, but it can neither drop nor change a filter that is kept: everything that is kept
is compared with its plan like everything that was asked. What was kept is named in the
answer, so an old filter cannot stay unnoticed.
"""

from __future__ import annotations

import dataclasses
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal
from uuid import UUID

from app.assistant.direction import both_ways
from app.assistant.reading import Reading, plain
from app.investigation.query_models import Direction, Kind

Language = Literal["en", "ta"]


@dataclass(frozen=True)
class Previous:
    asked: Mapping[str, Any]  # the fields of the last plan, as stored
    record_ids: tuple[UUID, ...] = ()  # the lines that the last answer cited


@dataclass(frozen=True)
class Kept:
    """The reading of the question together with what is kept from the last search."""

    seen: Reading
    carried: tuple[str, ...]
    tool: str | None  # the last search again; None: the model chooses
    original_lines: bool = False


class NotKept(Exception):
    """The question names a condition that code cannot read. The old one must not stay."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class WhichNumber(Exception):
    """One new number, but the last search was about two."""


def _words(pattern: str) -> re.Pattern[str]:
    return re.compile(unicodedata.normalize("NFKC", pattern))


# "What about", "the same", "only". A Tamil speaker has to review the Tamil words.
_CHANGES = _words(
    r"\b(?:what|how) about\b|\bsame\b|\badhe\b|அதே|\bas before\b|\binstead\b|\bagain\b")
_POINTS_BACK = _words(
    r"\bonly\b|\bnow\b|\bthese\b|\bthose\b|\bthem\b|\bit\b|\bits\b|\bhe\b|\bshe\b|\bthey\b|\bhis\b|"
    r"\bher\b|\btheir\b|\b(?:this|that) (?:number|person|contact|one|result|search)\b|\bresults?\b|"
    r"\blimit\b|\balso\b|மட்டும்|\bmattum\b|(?:இந்த|அந்த)\s+எண்|\b(?:indha|andha)\s+(?:number|en)\b|"
    r"அவர்|\bava[rnl]\b|அவன்|அவள்")
_ALL_DAYS = _words(
    r"\b(?:all|any|whole|entire|every)\s+(?:the\s+)?(?:days?|dates?|period|time)\b|"
    r"எல்லா\s+நாட்|\bella\s+naa?t")
_ORIGINAL = _words(
    r"\b(?:supporting|original|source|underlying)\s+(?:records?|lines?|rows?|entries)\b|"
    r"\b(?:show|see|give)\b.*\b(?:the\s+)?(?:evidence|sources?|proof)\b|ஆதாரப்?\s+பதிவு|மூலப்?\s+பதிவு")
_TO_TAMIL = _words(r"\bin(?:to)?\s+tamil\b|\btamil\s?(?:la|il)\b|தமிழில்|தமிழ்ல")
_TO_ENGLISH = _words(r"\bin(?:to)?\s+english\b|\benglish\s?(?:la|il)\b|ஆங்கிலத்தில்")

# A question that holds nothing else only changes filters, so no model is needed.
_FILLER = frozenset("""
a about again all also and any ask before between calls call change day days days' entire every
explain filter for from give how i in incoming instead into is it just last limit made make me
messages message month months now number of on one only outgoing past period please received records
repeat restrict result results same say search sent show sms tell text that the them then these this
those to until voice want week weeks what whole with year years yesterday today ago am pm morning
afternoon evening night noon midnight since after before till oclock tamil english la il
two three four five six seven eight nine ten eleven twelve fourteen thirty
january february march april may june july august september october november december
jan feb mar apr jun jul aug sep sept oct nov dec st nd rd th
adhe mattum netru nethu innikku indru calls kaattunga kaattu pona vaaram maasam naal indha andha
அதே மட்டும் நேற்று நேத்து இன்று அழைப்புகள் காட்டுங்கள் காட்டுங்க எண் கடந்த வாரம் மாதம் நாட்கள் தமிழில்
""".split())


def language_asked(question: str) -> Language | None:
    text = plain(question).lower()
    return "ta" if _TO_TAMIL.search(text) else "en" if _TO_ENGLISH.search(text) else None


def language_of(question: str) -> Language:
    return "ta" if any("\u0b80" <= letter <= "\u0bff" for letter in question) else "en"


def keep(question: str, seen: Reading, previous: Previous) -> Kept | None:
    """What stays from the last search, or None if the question stands for itself."""
    text = plain(question).lower()
    before = previous.asked
    only_changes = _only_changes(text)
    named = (seen.days, seen.hours, seen.direction, seen.kind)
    changes = _CHANGES.search(text) is not None
    if _ORIGINAL.search(text) and not seen.numbers and named == (None,) * 4:
        return Kept(seen, (), None, original_lines=True)
    if seen.numbers:
        # A question with its own number is a new one, unless it says otherwise.
        if not (changes or only_changes):
            return None
    elif not (changes or only_changes or _POINTS_BACK.search(text) or language_asked(text)):
        return None
    if not (only_changes or before.get("number") or changes):
        return None

    whole = _ALL_DAYS.search(text) is not None
    if not whole:
        _refuse_unread(text, seen, only_changes)
    values: dict[str, Any] = {}
    carried: list[str] = []

    def carry(name: str, value: Any) -> None:
        if value is not None:
            values[name] = value
            carried.append({"numbers": "number"}.get(name, name))

    old_numbers = tuple(n for n in (before.get("number"), before.get("contact")) if n)
    if not seen.numbers:
        carry("numbers", old_numbers or None)
    elif len(seen.numbers) < len(old_numbers):
        raise WhichNumber
    if whole:
        values["days"] = values["hours"] = None
    if seen.days is None and not whole:
        carry("days", _days(before))
    if seen.hours is None and not whole:
        carry("hours", _pair(before, "daily_from", "daily_to"))
    if both_ways(text):
        values["direction"] = None
    elif seen.direction is None and seen.caller is None:
        carry("direction", before.get("direction") and Direction(before["direction"]))
    if seen.kind is None:
        carry("kind", before.get("kind") and Kind(before["kind"]))
    # Nothing is left open: a filter comes from this question or from the last search.
    merged = dataclasses.replace(seen, **values, open=frozenset())
    return Kept(merged, tuple(carried), str(before["tool"]) if only_changes else None)


def _refuse_unread(text: str, seen: Reading, only_changes: bool) -> None:
    for part, code in (("days", "PERIOD_UNCLEAR"), ("hours", "HOURS_UNCLEAR")):
        if part in seen.open:
            raise NotKept(code)
    figure = re.search(r"\d+(\s*(?:calls?|sms|messages?|records?|results?)\b)?", text)
    if only_changes and figure and not (seen.numbers or seen.days or seen.hours):
        raise NotKept("UNSUPPORTED_CONDITION" if figure[1] else "PERIOD_UNCLEAR")


def _only_changes(text: str) -> bool:
    text = re.sub(r"[^\w\s\u0b80-\u0bff']", " ", text)
    return all(word in _FILLER or re.fullmatch(r"\d+(?:st|nd|rd|th|am|pm)?", word)
               for word in text.split())


def _days(before: Mapping[str, Any]) -> tuple[date | None, date | None] | None:
    first, last = (value if value is None or isinstance(value, date) else date.fromisoformat(value)
                   for value in (before.get("first_day"), before.get("last_day")))
    return (first, last) if first or last else None


def _pair(before: Mapping[str, Any], first: str, last: str) -> tuple[Any, Any] | None:
    pair = before.get(first), before.get(last)
    return pair if any(pair) else None


def refers_back(question: str) -> bool:
    """Changes the last search, or points at its number, rather than standing for itself."""
    text = plain(question).lower()
    return bool(_only_changes(text) or _CHANGES.search(text) or _POINTS_BACK.search(text)
                or re.search(r"\b(?:it|same)\b|அதே|\badhe\b", text))
