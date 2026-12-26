"""Answers in the chat from bank statements, internet sessions, subscriber forms and the
case as a whole. No language model takes part: code reads the question, the database
finds the records, and every line names where it stands (FR-7.3, FR-9.1 to 9.3, FR-10).

A condition that cannot be searched ends the question. Leaving it out silently would give
a total that looks right and is not. The Tamil needs review by a Tamil speaker.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import Any
from uuid import UUID

from app.assistant.reading import Covered, Reading, Unclear, asks_whose, plain, read
from app.assistant.views import View
from app.investigation import analysis_text as text
from app.investigation.analysis_models import (
    CaseMatch,
    Event,
    EventKind,
    LeadRequest,
    Payment,
    PaymentRequest,
    ProfileRequest,
    Reference,
    Subscriber,
    TimelineRequest,
)
from app.investigation.analysis_service import AnalysisService
from app.investigation.query_models import IST, _Model

SHOWN = 10
_OUTCOMES = {
    "ANSWERED": ("answered", "பதில் கிடைத்தது"), "PARTLY_ANSWERED": ("partly answered", "ஓரளவு பதில்"),
    "REFUSED": ("no answer in the records", "பதிவுகளில் பதில் இல்லை"),
    "OPENS_VIEW": ("opened a screen", "ஒரு திரை திறக்கப்பட்டது")}


class Topic(StrEnum):
    PAYMENTS = "PAYMENTS"
    SUBSCRIBER = "SUBSCRIBER"
    SESSIONS = "SESSIONS"
    NEXT_STEPS = "NEXT_STEPS"
    SUMMARY = "SUMMARY"
    LEADS = "LEADS"
    LINKS = "LINKS"
    LEGAL = "LEGAL"
    EARLIER = "EARLIER"


class RecordLine(_Model):
    text_en: str
    text_ta: str
    sources: list[Reference]
    source_count: int = 0  # can be more than are listed
    other_cases: list[UUID] = []  # that this line tells something about


class RecordAnswer(_Model):
    topic: Topic
    searched_en: str  # what was really searched: the officer must be able to see it
    searched_ta: str
    # The conditions once more, to open the screen with the same search.
    number: str | None = None
    account: str | None = None
    side: str | None = None
    min_paise: int | None = None
    first_day: date | None = None
    last_day: date | None = None
    lines: list[RecordLine]
    total: int  # results found, of which ``lines`` may show the first
    advisory_en: str | None = None
    advisory_ta: str | None = None
    # Another officer reads it: nothing about cases that this reader may not open is shown.
    for_asker: bool = False


@dataclass(frozen=True)
class Request:
    topic: Topic
    number: str | None = None
    account: str | None = None
    first_day: date | None = None
    last_day: date | None = None
    side: str | None = None
    min_paise: int | None = None

    def stored(self) -> dict[str, Any]:
        """For a later question of the same conversation."""
        return {"records": self.topic, "number": self.number, "account": self.account,
                "first_day": self.first_day and self.first_day.isoformat(),
                "last_day": self.last_day and self.last_day.isoformat(),
                "side": self.side, "min_paise": self.min_paise}


@dataclass(frozen=True)
class Refuse:
    code: str


def _words(pattern: str) -> re.Pattern[str]:
    return re.compile(unicodedata.normalize("NFKC", pattern), re.IGNORECASE)


_CALLS = _words(r"\b(?:calls?|called|calling|sms|messages?|contacts?|spoke|talk\w*|tower|cell)\b|அழை|பேசி|\bpesin")
_TOPICS = (
    (Topic.EARLIER, _words(
        r"\bwhat\b.*\b(?:did|have)\s+(?:i|we)\s+(?:already\s+)?(?:ask|search|look|find|found)|"
        r"\b(?:earlier|previous|past)\s+(?:questions?|conversations?|chats?|searches)\b|"
        r"\bsummar\w+\b.*\b(?:conversation|chat)\b|முந்தைய\s+(?:கேள்வி|உரையாடல்)|"
        r"(?:ஏற்கனவே|முன்பு)\s+.*கேட்ட")),
    (Topic.SUBSCRIBER, _words(
        r"\bwhose\s+(?:(?:mobile|phone|telephone|sim)\s+)?(?:number|sim|connection|phone|mobile)\b|\bsubscribers?\b|\bcaf\b|"
        r"\bwho\s+(?:owns?|is\s+the\s+owner|holds)\b|\bowner\s+of\b|\bname\s+and\s+address\b|"
        r"\bregistered\s+(?:to|in|under)\b|யாருடைய\s+(?:எண்|சிம்)|சந்தாதார|(?:எண்|சிம்)\S*\s+உரிமையாள|"
        r"\byaaru?da\s+(?:number|sim)\b")),
    (Topic.SESSIONS, _words(
        r"\bip\s*(?:address(?:es)?|s)?\b|\bipdr\b|\b(?:internet|data|web)\s+(?:sessions?|use|usage|"
        r"activity|records?)\b|\bbrows\w+\b|இணைய|\bஐ\.?பி\b")),
    (Topic.PAYMENTS, _words(
        r"\b(?:transactions?|payments?|paid|transferr?s?|transferred|credits?|credited|debits?|debited|"
        r"withdraw\w*|deposit\w*)\b|\b(?:bank|account)\s+(?:statement|records?|entries)\b|"
        r"\bmoney\b.*\b(?:received|sent|went|came|moved)\b|\b(?:received|sent)\b.*\bmoney\b|"
        r"பரிவர்த்தனை|வங்கிக்?\s+(?:பதிவு|கணக்கு|அறிக்கை)|பணம்|வரவு|\bpanam\b")),
)
_FROM_VIEW = {View.NEXT_STEPS: Topic.NEXT_STEPS, View.SUMMARY: Topic.SUMMARY,
              View.LEADS: Topic.LEADS, View.LINKS: Topic.LINKS, View.LEGAL: Topic.LEGAL}
FROM_REFUSAL = {"BANK_DATA": Topic.PAYMENTS, "SUBSCRIBER_DETAILS": Topic.SUBSCRIBER,
                "INTERNET_DATA": Topic.SESSIONS}
VIEW_OF = {Topic.PAYMENTS: View.PAYMENTS, Topic.SUBSCRIBER: View.NUMBER,
           Topic.SESSIONS: View.NUMBER, **{topic: view for view, topic in _FROM_VIEW.items()}}

_MONEY = r"(?:rs\.?|inr|₹|ரூ\.?)\s*"
_FIGURE = r"(?P<{0}>\d[\d,]*(?:\.\d+)?)\s*(?P<{0}u>lakhs?|crores?|thousand|k\b|லட்ச\w*|கோடி|ஆயிர\w*)?"
_AT_LEAST = _words(
    # "50,000 or more" comes first: it includes 50,000 itself.
    rf"(?:{_MONEY})?{_FIGURE.format('c')}(?:\s*(?:rupees|ரூபாய்))?\s*(?:or\s+(?:more|above|over)\b|அல்லது\s+(?:அதற்கு\s+)?(?:மேல்|மேற்பட்ட\S*|அதிக\S*))|"
    rf"\b(?:above|over|more\s+than|at\s+least|exceeding|greater\s+than)\s+(?:{_MONEY})?{_FIGURE.format('a')}"
    rf"(?:\s*(?:rupees|ரூபாய்))?|(?:{_MONEY})?{_FIGURE.format('b')}(?:\s*(?:rupees|ரூபாய்))?\s*(?:க்கு|\S*க்கு)\s*(?:மேல்|மேற்பட்ட\S*)")
_UNITS = {"lakh": 10**5, "crore": 10**7, "thousand": 1000, "k": 1000, "லட்ச": 10**5, "கோடி": 10**7,
          "ஆயிர": 1000}
_ACCOUNT = _words(r"(?:\b(?:account|acct|a/c)(?:\s+(?:number|no\.?))?|கணக்கு(?:\s+எண்)?)\s*[:#]?\s*(\d{9,18})(?!\d)")
_LONG = re.compile(r"(?<!\d)\d{11,18}(?!\d)")
_OUT = _words(r"\b(?:debits?|debited|paid|sent|withdraw\w*|went\s+out|outgoing|left)\b|பற்று|அனுப்பிய|செலுத்திய")
_IN = _words(r"\b(?:credits?|credited|received|deposit\w*|came\s+in|incoming)\b|வரவு|பெற்ற|வந்த")
# Conditions that the search does not have. Better refused than left out.
_NOT_SEARCHED = _words(
    r"\b(?:below|under(?!\s+whose\b)|less\s+than|at\s+most|up\s+to|exactly|except|excluding|without|other\s+than|"
    r"largest|biggest|highest|smallest|lowest|average|most|compare\w*|versus|vs|upi|neft|imps|rtgs|"
    r"atm|cash|cheque|mode|round)\b|குறைவ|அதிகபட்ச|பெரிய|சிறிய|தவிர|சராசரி|ஒப்பிட|"
    r"\b\d{1,3}(?:\.\d{1,3}){3}\b|\bports?\s+\d")
_MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec"
# "to Ravi", "from Kumar": a name is not searched either.
_NAMED = re.compile(
    rf"\b(?:to|from|by|with|for|of)\s+(?!(?:the|this|that|these|those|my|our|any|all|a|an|each|every|which|what|it|them|her|him|"
    rf"account|acct|number|mobile|phone|case|bank|today|yesterday|now|last|past|both|{_MONTHS})\b|(?:{_MONTHS})[a-z]*\b|[\d§;:+])[a-z]", re.I)


def speaks_of_calls(question: str) -> bool:
    return _CALLS.search(plain(question)) is not None


def topic_of(question: str, view: View | None) -> Topic | None:
    """Which records can answer this, as far as code can tell from the words."""
    if view is not None:
        return _FROM_VIEW.get(view)
    words = plain(question)
    if asks_whose(question):
        return Topic.SUBSCRIBER
    for topic, pattern in _TOPICS:
        if pattern.search(words):
            # "Who called after the payment?" is about calls, or about both.
            return None if topic is not Topic.EARLIER and _CALLS.search(words) else topic
    return None


def request(
    question: str, topic: Topic, today: date, covered: Covered, before: Mapping[str, Any] | None = None,
) -> Request | Refuse:
    """The search that the question asks for. ``before`` is the last one, for a follow-up."""
    if topic not in (Topic.PAYMENTS, Topic.SUBSCRIBER, Topic.SESSIONS, Topic.EARLIER):
        if topic is not Topic.LEADS:
            return Request(topic)  # always about the whole case
        days = read(question, today, covered).days
        if isinstance(days, Unclear):
            return Refuse(days.code)
        return Request(topic, None, None, *(days or (None, None)))
    words = plain(question)
    account = minimum = None
    if topic is Topic.PAYMENTS:
        if match := _ACCOUNT.search(words) or _LONG.search(words):
            digits = match[1] if match.re is _ACCOUNT else match[0]
            # A mobile number with 91 in front has 12 digits too.
            if match.re is _ACCOUNT or not re.fullmatch(r"91[6-9]\d{9}", digits):
                account, words = digits, f"{words[:match.start()]} account {words[match.end():]}"
        if match := _AT_LEAST.search(words):
            minimum, words = _paise(match), f"{words[:match.start()]} {words[match.end():]}"
    seen = read(words, today, covered)
    if len(set(seen.numbers)) > 1:
        return Refuse("TOO_MANY_NUMBERS")
    if problem := _unsearched(words, seen, topic):
        return Refuse(problem)
    number = seen.numbers[0] if seen.numbers else None
    days = seen.days if isinstance(seen.days, tuple) else (None, None)
    side = None
    if topic is Topic.PAYMENTS:
        ways = [way for way, pattern in (("DEBIT", _OUT), ("CREDIT", _IN)) if pattern.search(words)]
        side = ways[0] if len(ways) == 1 else None
    wanted = Request(topic, number, account, *days, side, minimum)
    if before:
        kept = {k: before.get(k) for k in ("number", "account", "side", "min_paise")}
        kept |= {k: before[k] and date.fromisoformat(before[k]) for k in ("first_day", "last_day")
                 if before.get(k)} if days == (None, None) else {}
        if number or account:
            kept |= {"number": number, "account": account}
        wanted = replace(wanted, **{k: v for k, v in kept.items() if getattr(wanted, k) is None})
    if topic is Topic.SUBSCRIBER and wanted.number is None:
        return Refuse("NUMBER_MISSING")
    if topic is Topic.PAYMENTS and wanted.number and (wanted.account or wanted.side or wanted.min_paise):
        return Refuse("UNSUPPORTED_CONDITION")
    return wanted


def _paise(match: re.Match[str]) -> int:
    part = next(name for name in "abc" if match[name])
    unit = (match[f"{part}u"] or "").lower()
    factor = next((value for name, value in _UNITS.items() if unit.startswith(name)), 1)
    paise = round(float(match[part].replace(",", "")) * factor * 100)
    # "Above 50,000" leaves out exactly 50,000.
    return paise if part == "c" or re.match(r"at\s+least", match[0], re.I) else paise + 1


def _unsearched(words: str, seen: Reading, topic: Topic) -> str | None:
    for part in (seen.days, seen.hours):
        if isinstance(part, Unclear):
            return part.code
    if "days" in seen.open:
        return "PERIOD_UNCLEAR"
    figure = re.search(rf"{_MONEY}\d|\d\s*(?:rupees|lakh|crore|ரூபாய்|லட்ச)", words, re.I)
    if seen.unsupported or seen.hours or figure or _NOT_SEARCHED.search(words) or (
            topic is not Topic.EARLIER and _NAMED.search(words)):
        return "UNSUPPORTED_CONDITION"
    return None


# ----- answers --------------------------------------------------------------------


def _day(at: datetime | date) -> str:
    value = at.astimezone(IST).date() if isinstance(at, datetime) else at
    return f"{value.day} {value:%b %Y}"


_MONTHS_TA = ("ஜன", "பிப்", "மார்ச்", "ஏப்", "மே", "ஜூன்", "ஜூலை", "ஆக", "செப்", "அக்", "நவ", "டிச")


def _day_ta(at: datetime | date) -> str:
    value = at.astimezone(IST).date() if isinstance(at, datetime) else at
    return f"{value.day} {_MONTHS_TA[value.month - 1]} {value.year}"


def _clock(at: datetime) -> str:
    return at.astimezone(IST).strftime("%H:%M:%S")


def _scope(wanted: Request) -> tuple[str, str]:
    """The filters in words, always complete."""
    english, tamil = [], []

    def add(en: str, ta: str) -> None:
        english.append(en)
        tamil.append(ta)

    if wanted.number:
        add(f"number {wanted.number}", f"எண் {wanted.number}")
    if wanted.topic is Topic.PAYMENTS and not wanted.number:
        account = wanted.account
        add(f"account {account}" if account else "all accounts",
            f"கணக்கு {account}" if account else "அனைத்துக் கணக்குகள்")
    if wanted.side:
        out = wanted.side == "DEBIT"
        add("money paid out" if out else "money paid in", "பற்று" if out else "வரவு")
    if wanted.min_paise:
        above = wanted.min_paise % 100 == 1
        amount = text.rupees(wanted.min_paise - above)
        add(f"more than {amount}" if above else f"{amount} or more",
            f"{amount} க்கு மேல்" if above else f"{amount} அல்லது அதற்கு மேல்")
    if wanted.topic in (Topic.PAYMENTS, Topic.SESSIONS, Topic.LEADS):
        first, last = wanted.first_day, wanted.last_day
        if first and last:
            add(_day(first) if first == last else f"{_day(first)} to {_day(last)}",
                _day_ta(first) if first == last else f"{_day_ta(first)} முதல் {_day_ta(last)} வரை")
        elif first or last:
            add(f"from {_day(first)}" if first else f"until {_day(last)}",  # type: ignore[arg-type]
                f"{_day_ta(first)} முதல்" if first else f"{_day_ta(last)} வரை")  # type: ignore[arg-type]
        else:
            add("all days", "அனைத்து நாட்கள்")
    return ", ".join(english), ", ".join(tamil)


_TITLES: dict[Topic, tuple[str, str]] = {
    Topic.PAYMENTS: ("Bank statements", "வங்கி அறிக்கைகள்"),
    Topic.SUBSCRIBER: ("Subscriber forms", "சந்தாதாரர் படிவங்கள்"),
    Topic.SESSIONS: ("Internet sessions", "இணைய அமர்வுகள்"),
    Topic.NEXT_STEPS: ("Gaps and leads in this case", "இந்த வழக்கின் இடைவெளிகளும் தடயங்களும்"),
    Topic.SUMMARY: ("All imported evidence of this case", "இந்த வழக்கில் இறக்குமதி செய்த அனைத்து ஆதாரங்கள்"),
    Topic.LEADS: ("All imported records, with the standard rules",
                  "அனைத்துப் பதிவுகளும், வழக்கமான விதிகளுடன்"),
    Topic.LINKS: ("This case and your other cases", "இந்த வழக்கும் உங்கள் மற்ற வழக்குகளும்"),
    Topic.LEGAL: ("Provisions that fit facts of this case", "இந்த வழக்கின் தகவல்களுக்குப் பொருந்தும் பிரிவுகள்"),
    Topic.EARLIER: ("Your earlier questions in this case", "இந்த வழக்கில் நீங்கள் முன்பு கேட்ட கேள்விகள்"),
}


def _payment_line(p: Payment) -> RecordLine:
    out = p.debit_paise is not None
    amount = text.rupees(p.debit_paise if out else p.credit_paise or 0)  # type: ignore[arg-type]
    when = f", {_clock(p.transaction_at)}" if p.has_time else ""
    other = p.counterparty_name or p.counterparty_account or ""
    detail = f" ({p.description})" if p.description else ""
    account = p.account_number or "-"
    return RecordLine(
        text_en=f"{_day(p.transaction_at)}{when}: {amount} paid {'out of' if out else 'into'} account "
                f"{account}{(', to ' if out else ', from ') + other if other else ''}{detail}.",
        text_ta=f"{_day_ta(p.transaction_at)}{when}: கணக்கு {account}, {'பற்று' if out else 'வரவு'} "
                f"{amount}{', ' + other if other else ''}{detail}.",
        sources=[p.source], source_count=1)


def _subscriber_line(number: str, s: Subscriber) -> RecordLine:
    def join(labels: Mapping[str, str]) -> str:
        parts = []
        for name, label in labels.items():
            value = getattr(s, name)
            if value is not None:
                parts.append(f"{label}: {value.isoformat() if isinstance(value, date) else value}")
        return "; ".join(parts)
    english = join({
        "subscriber_name": "Name", "father_or_spouse_name": "Father or spouse",
        "date_of_birth": "Date of birth", "address": "Address", "id_type": "ID type",
        "id_number": "ID number", "sim_number": "SIM", "imei": "IMEI at activation",
        "activated_at": "Activated", "operator": "Operator", "circle": "Circle"})
    tamil = join({
        "subscriber_name": "பெயர்", "father_or_spouse_name": "தந்தை அல்லது துணைவர்",
        "date_of_birth": "பிறந்த தேதி", "address": "முகவரி", "id_type": "அடையாள வகை",
        "id_number": "அடையாள எண்", "sim_number": "SIM", "imei": "செயல்படுத்தியபோது IMEI",
        "activated_at": "செயல்படுத்திய தேதி", "operator": "நிறுவனம்", "circle": "வட்டம்"})
    return RecordLine(
        text_en=f"The form of {number} says: {english}.", text_ta=f"{number} எண்ணின் படிவத்தில்: {tamil}.",
        sources=[s.source], source_count=1)


def _session_line(e: Event) -> RecordLine:
    d = e.details
    size = [d.get("upload_bytes"), d.get("download_bytes")]
    sent, received = (f"{(n or 0) / 1_000_000:.1f} MB" for n in size)
    public = d.get("public_ip") or "-"
    port = f", port {d['public_port']}" if d.get("public_port") else ""
    port_ta = f", போர்ட் {d['public_port']}" if d.get("public_port") else ""
    target = f", destination {d['destination_ip']}" if d.get("destination_ip") else ""
    target_ta = f", சேருமிடம் {d['destination_ip']}" if d.get("destination_ip") else ""
    who = d.get("subscriber")
    volume = any(n is not None for n in size)
    return RecordLine(
        text_en=f"{_day(e.at)}, {_clock(e.at)}: {who + ' used ' if who else ''}public IP {public}{port}{target}"
                f"{f'; {sent} sent, {received} received' if volume else ''}.",
        text_ta=f"{_day_ta(e.at)}, {_clock(e.at)}: {who + ', ' if who else ''}பொது IP {public}{port_ta}{target_ta}"
                f"{f'; அனுப்பியது {sent}, பெற்றது {received}' if volume else ''}.",
        sources=[e.source], source_count=1)


def _line(
    case: UUID, english: str, tamil: str, records: list[Reference], shown: int,
    count: int | None = None,
) -> RecordLine:
    others = dict.fromkeys(r.case_id for r in records if r.case_id != case)
    return RecordLine(text_en=english, text_ta=tamil, sources=records[:shown],
                      source_count=len(records) if count is None else count, other_cases=list(others))


def _link_line(case: UUID, match: CaseMatch) -> RecordLine:
    cases = ", ".join(dict.fromkeys(other.crime_number for other in match.other_cases))
    return _line(case, f"{match.value} also stands in case {cases}.",
                 f"{match.value} என்பது {cases} வழக்கிலும் உள்ளது.",
                 [match.source, *(other.source for other in match.other_cases)], 1 + len(match.other_cases))


_ABOUT_OTHERS = frozenset({Topic.LINKS, Topic.SUMMARY, Topic.NEXT_STEPS})


def for_reader(stored: dict[str, Any], case: UUID, may_open: set[UUID], asked_it: bool) -> dict[str, Any]:
    """A stored answer for the officer who reads it now. An answer in this case can tell
    about other cases of the officer who asked; the reader may have no access to those."""
    def allowed(line: dict[str, Any]) -> bool:
        named = {*line.get("other_cases", ()), *(s["case_id"] for s in line["sources"])}
        return {UUID(one) for one in named} <= may_open | {case}
    lines = [line for line in stored["lines"] if allowed(line)]
    if stored["topic"] not in _ABOUT_OTHERS or (asked_it and len(lines) == len(stored["lines"])):
        return stored
    # Said to every other reader, also if nothing was left out: so it betrays nothing.
    return {**stored, "lines": lines, "total": len(lines), "for_asker": True}


class RecordAnswers:
    """Finds and words the answers. Access and audit are those of ``AnalysisService``."""

    def __init__(self, analysis: AnalysisService) -> None:
        self._analysis = analysis

    def answer(self, user_id: UUID, case_id: UUID, wanted: Request) -> RecordAnswer:
        find: dict[Topic, Callable[[], tuple[list[RecordLine], int]]] = {
            Topic.PAYMENTS: lambda: self._payments(user_id, case_id, wanted),
            Topic.SUBSCRIBER: lambda: self._subscriber(user_id, case_id, wanted),
            Topic.SESSIONS: lambda: self._sessions(user_id, case_id, wanted),
            Topic.NEXT_STEPS: lambda: self._steps(user_id, case_id),
            Topic.SUMMARY: lambda: self._summary(user_id, case_id),
            Topic.LEADS: lambda: self._leads(user_id, case_id, wanted),
            Topic.LINKS: lambda: self._links(user_id, case_id),
        }
        advisory: tuple[str | None, str | None] = (None, None)
        if wanted.topic is Topic.LEGAL:
            legal = self._analysis.legal(user_id, case_id)
            advisory = legal.advisory_en, legal.advisory_ta
            lines = [_line(
                case_id,
                f"{s.act}, section {s.section} ({s.heading}). Supported by: "
                + " ".join(f.text_en for f in s.facts),
                f"{s.act}, பிரிவு {s.section} ({s.heading}). ஆதாரம்: "
                + " ".join(f.text_ta for f in s.facts),
                [r for f in s.facts for r in f.records], SHOWN) for s in legal.suggestions]
            total = len(lines)
        else:
            lines, total = find[wanted.topic]()
        title, scope = _TITLES[wanted.topic], _scope(wanted)
        searched = [f"{name}: {what}" if what else name for name, what in zip(title, scope, strict=True)]
        return RecordAnswer(
            topic=wanted.topic, searched_en=searched[0], searched_ta=searched[1],
            number=wanted.number, account=wanted.account, side=wanted.side, min_paise=wanted.min_paise,
            first_day=wanted.first_day, last_day=wanted.last_day, lines=lines,
            total=total, advisory_en=advisory[0], advisory_ta=advisory[1])

    @staticmethod
    def _period(wanted: Request) -> dict[str, datetime]:
        """Both days are included, as people say it."""
        period = {}
        if wanted.first_day:
            period["start"] = datetime.combine(wanted.first_day, time(), IST)
        if wanted.last_day:
            period["end"] = datetime.combine(wanted.last_day, time(), IST) + timedelta(days=1)
        return period

    def _payments(self, user: UUID, case: UUID, wanted: Request) -> tuple[list[RecordLine], int]:
        period = self._period(wanted)
        if wanted.number:
            profile = self._analysis.profile(user, case, ProfileRequest(number=wanted.number, **period))
            return [_payment_line(p) for p in profile.payments[:SHOWN]], profile.payment_count
        found = self._analysis.payments(user, case, PaymentRequest(
            account=wanted.account, side=wanted.side, min_paise=wanted.min_paise, limit=SHOWN, **period))
        if not found.total:
            return [], 0
        paid_in, paid_out = text.rupees(found.credit_paise), text.rupees(found.debit_paise)
        total = RecordLine(
            text_en=f"{found.total} payments: {paid_in} paid in and {paid_out} paid out in total.",
            text_ta=f"{found.total} பரிவர்த்தனைகள்: மொத்த வரவு {paid_in}, மொத்தப் பற்று {paid_out}.",
            sources=[p.source for p in found.results], source_count=found.total)
        return [total, *map(_payment_line, found.results)], found.total

    def _subscriber(self, user: UUID, case: UUID, wanted: Request) -> tuple[list[RecordLine], int]:
        assert wanted.number is not None
        profile = self._analysis.profile(user, case, ProfileRequest(number=wanted.number))
        return ([_subscriber_line(wanted.number, s) for s in profile.subscribers[:SHOWN]],
                len(profile.subscribers))

    def _sessions(self, user: UUID, case: UUID, wanted: Request) -> tuple[list[RecordLine], int]:
        found = self._analysis.timeline(user, case, TimelineRequest(
            number=wanted.number, kinds=[EventKind.SESSION], limit=SHOWN, **self._period(wanted)))
        return [_session_line(e) for e in found.events], found.total

    def _steps(self, user: UUID, case: UUID) -> tuple[list[RecordLine], int]:
        steps = self._analysis.next_steps(user, case)
        return [_line(case, s.text_en, s.text_ta, s.records, SHOWN) for s in steps[:SHOWN]], len(steps)

    def _leads(self, user: UUID, case: UUID, wanted: Request) -> tuple[list[RecordLine], int]:
        leads = self._analysis.leads(user, case, LeadRequest(**self._period(wanted))).leads
        return [RecordLine(text_en=x.text_en, text_ta=x.text_ta, sources=x.records[:SHOWN],
                           source_count=x.record_count) for x in leads[:SHOWN]], len(leads)

    def _links(self, user: UUID, case: UUID) -> tuple[list[RecordLine], int]:
        links = self._analysis.links(user, case)
        return [_link_line(case, match) for match in links[:SHOWN]], len(links)

    def _summary(self, user: UUID, case: UUID) -> tuple[list[RecordLine], int]:
        found = self._analysis.summary(user, case)
        used = [f for f in found.files if f.rows_imported]
        if not used:
            return [], 0
        rows = sum(f.rows_imported for f in used)
        names = ", ".join(f.original_filename for f in used[:5]) + (" ..." if len(used) > 5 else "")
        period = f", {_day(found.first_at)} to {_day(found.last_at)}" if found.first_at and found.last_at else ""
        period_ta = (f", {_day_ta(found.first_at)} முதல் {_day_ta(found.last_at)} வரை"
                     if found.first_at and found.last_at else "")
        lines = [RecordLine(
            text_en=f"{rows} records from {len(used)} files{period}: {names}.",
            text_ta=f"{len(used)} கோப்புகளிலிருந்து {rows} பதிவுகள்{period_ta}: {names}.", sources=[])]
        lines += [RecordLine(text_en=x.text_en, text_ta=x.text_ta, sources=x.records[:3],
                             source_count=x.record_count) for x in found.leads[:4]]
        lines += [_link_line(case, match) for match in found.links[:2]]
        lines += [_line(case, s.text_en, s.text_ta, s.records, 3) for s in found.next_steps[:3]]
        return lines, len(lines)


def earlier(questions: list[tuple[datetime, str, str]], total: int) -> RecordAnswer:
    """The officer's own questions. Only what was asked; the answers stay with their sources."""
    lines = []
    for at, question, outcome in questions:
        english, tamil = _OUTCOMES.get(outcome, ("not searched", "தேடப்படவில்லை"))
        when = at.astimezone(IST).strftime("%H:%M")
        lines.append(RecordLine(
            text_en=f"{_day(at)}, {when}: \u201c{question}\u201d ({english})",
            text_ta=f"{_day_ta(at)}, {when}: \u201c{question}\u201d ({tamil})", sources=[]))
    title = _TITLES[Topic.EARLIER]
    return RecordAnswer(topic=Topic.EARLIER, searched_en=title[0], searched_ta=title[1],
                        lines=lines, total=total)
