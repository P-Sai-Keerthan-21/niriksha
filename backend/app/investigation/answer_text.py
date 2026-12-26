"""What code can check in a sentence: its numbers, dates and times, and some words.

It cannot check the meaning. "A did not call B" holds the same values as "A called
B". That is why a checked claim gets its own statement, written here from the
checked values, and why the drafted sentence is never presented as proven.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from datetime import date, datetime, time, timedelta
from typing import Any, Literal

from app.investigation.answer_models import Metric
from app.investigation.entity_values import InvalidEntityValue, normalize
from app.investigation.models import EntityType
from app.investigation.query_models import IST, CallFilter

MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_MONTH = r"(?P<name>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_DATES = [re.compile(p, re.I) for p in (
    r"(?P<y>\d{4})[-/.](?P<m>\d{1,2})[-/.](?P<d>\d{1,2})(?!\d)",
    r"(?<!\d)(?P<d>\d{1,2})[-/.](?P<m>\d{1,2})[-/.](?P<y>\d{4})(?!\d)",
    rf"(?<!\d)(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+{_MONTH}(?:,?\s+(?P<y>\d{{4}}))?(?!\d)",
    rf"\b{_MONTH}\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?!\d)(?:,?\s+(?P<y>\d{{4}}))?(?!\d)",
)]
_TIME = re.compile(
    r"(?<!\d)(?P<h>\d{1,2}):(?P<m>\d\d)(?::(?P<s>\d\d))?(?!\d)(?:\s*(?P<half>am|pm)\b)?", re.I)
_LONG = re.compile(r"\+?\d(?:[ -]?\d){9,}")
_INTEGER = re.compile(r"\d+(?:[.,]\d+)*")

# Records of calls cannot show any of this (FR-8.6). English only: see the document.
_JUDGEMENT = re.compile(
    r"\b(guilt\w*|crim(?:e|es|inal\w*)|culprit\w*|offen[cs]e\w*|offender\w*|fraud\w*|scam\w*|"
    r"conspir\w*|accomplice\w*|mastermind\w*|kingpin\w*|ringleader\w*|gangs?|launder\w*|mules?|"
    r"illegal\w*|unlawful\w*|suspicious\w*|suspect\w*|prov(?:e|es|en|ing)|proof|probabl[ey]|"
    r"likely|possibly|perhaps|maybe|because|therefore)\b", re.I)


def judges(text: str) -> bool:
    return _JUDGEMENT.search(text) is not None


def replace_dates(text: str, take: Callable[[re.Match[str]], str]) -> str:
    """Hand every written date to ``take``: groups y, m or name, and d."""
    for pattern in _DATES:
        text = pattern.sub(take, text)
    return text


def dates_in(text: str) -> tuple[list[tuple[int | None, int, int]], str]:
    """The written dates as (year or None, month, day), and the text without them."""
    found: list[tuple[int | None, int, int]] = []

    def take(match: re.Match[str]) -> str:
        parts = match.groupdict()
        name, year = parts.get("name"), parts.get("y")
        month = MONTHS.index(name.lower()) + 1 if name else int(parts["m"])
        found.append((int(year) if year else None, month, int(parts["d"])))
        return " ; "

    rest = replace_dates(text, take)
    return found, rest


class Allowed:
    """The values that a sentence may contain."""

    def __init__(self, values: Iterable[Any], filenames: Iterable[str] = ()) -> None:
        self.names = sorted(set(filenames), key=len, reverse=True)
        self.long: set[str] = set()
        self.dates: set[date] = set()
        self.times: set[time] = set()
        self.integers: set[str] = set()
        for value in values:
            if isinstance(value, datetime):
                local = value.astimezone(IST)
                self.dates.add(local.date())
                self.times.add(local.time().replace(microsecond=0))
            elif isinstance(value, date):
                self.dates.add(value)
            elif isinstance(value, time):
                self.times.add(value)
            elif isinstance(value, int):
                self.integers.add(str(value))
            elif isinstance(value, str):
                self.long.add(re.sub(r"[ -]", "", value))
                if not re.fullmatch(r"\+?\d{10,}", value):  # a cell or tower such as "TWR 12"
                    self.integers.update(_INTEGER.findall(value))

    def add_duration(self, seconds: int) -> None:
        self.integers |= {str(seconds), str(seconds // 60), str(seconds % 60)}

    def covers(self, text: str) -> bool:
        """Whether every number, date and time in ``text`` is one of the values."""
        # Signs such as a Roman numeral, a fraction or a superscript two are numbers too.
        if any(unicodedata.category(c) in ("Nl", "No") for c in text):
            return False
        text = "".join(
            str(unicodedata.decimal(c)) if c.isdecimal() else c
            for c in unicodedata.normalize("NFKC", text))
        for name in self.names:
            text = re.sub(re.escape(unicodedata.normalize("NFKC", name)) + r"(?::L\d+)?", " ", text)
        wrong = False

        def take(pattern: re.Pattern[str], known: Any) -> None:
            nonlocal text, wrong

            def check(match: re.Match[str]) -> str:
                nonlocal wrong
                wrong = wrong or not known(match)
                return " ; "  # keeps the neighbours from joining into a new number

            text = pattern.sub(check, text)

        for pattern in _DATES:
            take(pattern, self._knows_date)
        take(_TIME, self._knows_time)
        take(_LONG, self._knows_long)
        take(_INTEGER, lambda match: match[0].replace(",", "") in self.integers)
        return not wrong

    def _knows_date(self, match: re.Match[str]) -> bool:
        parts = match.groupdict()
        month = MONTHS.index(parts["name"].lower()) + 1 if parts.get("name") else int(parts["m"])
        wanted = (month, int(parts["d"]))
        year = parts.get("y")
        return any((d.month, d.day) == wanted and (not year or d.year == int(year))
                   for d in self.dates)

    def _knows_time(self, match: re.Match[str]) -> bool:
        hour = int(match["h"])
        if match["half"]:
            hour = hour % 12 + (12 if match["half"].lower() == "pm" else 0)
        return any(
            (t.hour, t.minute) == (hour, int(match["m"]))
            and (match["s"] is None or t.second == int(match["s"])) for t in self.times)

    def _knows_long(self, match: re.Match[str]) -> bool:
        # In "9000000001 3 times" the count is not a part of the number.
        words = match[0].split(" ")
        return any(
            self._is_long(" ".join(words[:end])) and all(w in self.integers for w in words[end:])
            for end in range(len(words), 0, -1))

    def _is_long(self, text: str) -> bool:
        if re.sub(r"[ -]", "", text) in self.long:
            return True
        try:
            return normalize(EntityType.PHONE, text) in self.long
        except InvalidEntityValue:
            return False


_FIELD_NAMES = {
    "calling_number": "calling number", "called_number": "called number", "started_at": "start",
    "duration_seconds": "duration in seconds", "call_type": "call type", "imei": "IMEI",
    "imsi": "IMSI", "cell_id": "cell", "tower_location": "tower location",
}
_METRIC_NAMES = {
    Metric.CALLS: "number of calls", Metric.INCOMING: "incoming calls",
    Metric.OUTGOING: "outgoing calls", Metric.VOICE: "voice calls", Metric.SMS: "messages",
    Metric.TOTAL_DURATION_SECONDS: "total duration in seconds",
    Metric.CONTACTS: "number of different contacts",
    Metric.ACTIVE_DAYS: "number of days with calls",
    Metric.FILES: "number of evidence files with these calls", Metric.FIRST_CALL_AT: "first call",
    Metric.LAST_CALL_AT: "last call", Metric.TOP_CONTACT: "contact with the most calls",
    Metric.BUSIEST_DAY: "day with the most calls",
}


# Machine-written Tamil. NOT yet reviewed by a Tamil speaker: see QUESTIONS_FOR_KEERTHAN.md.
Language = Literal["en", "ta"]
_FIELD_NAMES_TA = {
    "calling_number": "அழைத்த எண்", "called_number": "அழைக்கப்பட்ட எண்", "started_at": "தொடக்க நேரம்",
    "duration_seconds": "கால அளவு (வினாடிகள்)", "call_type": "அழைப்பு வகை", "imei": "IMEI",
    "imsi": "IMSI", "cell_id": "செல் எண்", "tower_location": "கோபுர இடம்",
}
_FILTER_NAMES_TA = {
    "start": "முதல்", "end": "இதற்கு முன் வரை", "number": "எண்", "contact": "தொடர்பு எண்",
    "direction": "திசை", "kind": "வகை", "daily_from": "தினமும் இந்த நேரம் முதல்",
    "daily_to": "தினமும் இந்த நேரம் வரை", "evidence_id": "ஆதாரக் கோப்பு",
}
_METRIC_NAMES_TA = {
    Metric.CALLS: "அழைப்புகளின் எண்ணிக்கை", Metric.INCOMING: "உள்வரும் அழைப்புகள்",
    Metric.OUTGOING: "வெளிச்செல்லும் அழைப்புகள்", Metric.VOICE: "குரல் அழைப்புகள்",
    Metric.SMS: "குறுஞ்செய்திகள்", Metric.TOTAL_DURATION_SECONDS: "மொத்த கால அளவு (வினாடிகள்)",
    Metric.CONTACTS: "வெவ்வேறு தொடர்பு எண்களின் எண்ணிக்கை",
    Metric.ACTIVE_DAYS: "அழைப்புகள் இருந்த நாட்களின் எண்ணிக்கை",
    Metric.FILES: "இந்த அழைப்புகள் உள்ள ஆதாரக் கோப்புகளின் எண்ணிக்கை",
    Metric.FIRST_CALL_AT: "முதல் அழைப்பு", Metric.LAST_CALL_AT: "கடைசி அழைப்பு",
    Metric.TOP_CONTACT: "அதிக அழைப்புகள் கொண்ட தொடர்பு எண்",
    Metric.BUSIEST_DAY: "அதிக அழைப்புகள் இருந்த நாள்",
}
_VALUES_TA = {
    "INCOMING": "உள்வரும்", "OUTGOING": "வெளிச்செல்லும்", "SELF": "தன் எண்ணுக்கே", "VOICE": "குரல்",
    "SMS": "SMS", "UNKNOWN": "தெரியவில்லை", "VOICE_OUT": "வெளிச்செல்லும் குரல் அழைப்பு",
    "VOICE_IN": "உள்வரும் குரல் அழைப்பு", "SMS_OUT": "வெளிச்செல்லும் SMS",
    "SMS_IN": "உள்வரும் SMS",
}


def _written_ta(value: object) -> str:
    return _VALUES_TA.get(str(value), _written(value))


def metric_name(metric: Metric, language: Language = "en") -> str:
    return (_METRIC_NAMES_TA if language == "ta" else _METRIC_NAMES)[metric]


def field_name(name: str) -> str:
    return _FIELD_NAMES[name]


def _written(value: object) -> str:
    if isinstance(value, datetime):
        return f"{value.astimezone(IST):%Y-%m-%d %H:%M:%S} IST"
    return str(value)


def describe_facts(
    facts: Mapping[str, Any], labels: list[str], language: Language = "en"
) -> str:
    more = len(labels) - 5
    shown = ", ".join(labels[:5])
    if language == "ta":
        shown += f" (மேலும் {more})" if more > 0 else ""
        values = ", ".join(f"{_FIELD_NAMES_TA[name]}: {_written_ta(value)}"
                           for name, value in facts.items())
        return f"பதிவு ({shown}): {values}."
    shown += f" and {more} more" if more > 0 else ""
    values = ", ".join(f"{_FIELD_NAMES[name]} {_written(value)}" for name, value in facts.items())
    return f"Recorded in {shown}: {values}."


def describe_calculation(
    metric: Metric, value: object, wanted: CallFilter, language: Language = "en"
) -> str:
    parts = wanted.model_dump(exclude_none=True).items()
    if language == "ta":
        search = ", ".join(f"{_FILTER_NAMES_TA[name]}: {_written_ta(part)}" for name, part in parts)
        return (f"இறக்குமதி செய்யப்பட்ட பதிவுகளில், {_METRIC_NAMES_TA[metric]}: {_written_ta(value)}. "
                f"தேடப்பட்டது: {search or 'அனைத்து அழைப்புகளும்'}.")
    names = {"start": "from", "end": "until before", "evidence_id": "evidence"}
    search = ", ".join(f"{names.get(name, name.replace('_', ' '))} {_written(part)}"
                       for name, part in parts)
    return (f"In the imported records, {_METRIC_NAMES[metric]}: {_written(value)}. "
            f"Searched: {search or 'all calls'}.")


def filter_values(wanted: CallFilter) -> list[Any]:
    values = [v for k, v in wanted.model_dump(exclude_none=True).items()
              if k not in ("evidence_id", "end")]
    if wanted.end:
        # The end is not included: until midnight of 3 March is "on 2 March", never "on 3 March".
        values += [wanted.end.time(), wanted.end - timedelta(microseconds=1)]
    return values
