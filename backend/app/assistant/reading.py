"""What code can read in a question by itself: days, hours, direction, call type, numbers.

The model's plan is compared with this. A plan that differs is refused, however sure the
model was. Nothing here guesses: where a question has more than one meaning, the result
is ``Unclear`` and the officer is asked.

It works in three steps. Tamil words, also in English letters, become English words. Every
day, month and clock time becomes a token. The words around the tokens say how they belong
together. The word lists need the review of a Tamil speaker.
"""

from __future__ import annotations

import calendar
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from app.assistant import direction as who_called
from app.investigation.answer_text import MONTHS, replace_dates
from app.investigation.entity_values import InvalidEntityValue, normalize
from app.investigation.models import EntityType
from app.investigation.query_models import IST, Direction, Kind

Covered = tuple[datetime | None, datetime | None]
Days = tuple[date | None, date | None]  # both included
Hours = tuple[str, str]  # HH:MM; the second may be earlier, across midnight


@dataclass(frozen=True)
class Unclear:
    code: str


@dataclass(frozen=True)
class Reading:
    numbers: tuple[str, ...]  # as written in the question, in order, in the stored form
    days: Days | Unclear | None
    hours: Hours | Unclear | None
    direction: Direction | Unclear | None  # seen from the only number, or from the one still missing
    caller: int | None  # with two numbers: which of them made the call
    kind: Kind | None
    unsupported: bool  # a condition that no search has, such as "longer than 5 minutes"
    open: frozenset[str]  # named in words that code cannot read; the plan may fill them in
    short: str | None = None  # a number such as 1930 next to the only long one


# ----- text and telephone numbers ------------------------------------------------

_GAP = r"[\s().-]*"
_MOBILE = re.compile(rf"(?<!\d)(?:\+?(?:00)?91{_GAP}|0)?[6-9](?:{_GAP}\d){{9}}(?!\d)")
_OTHER_LONG = re.compile(r"\+?\d(?:[ -]?\d){6,}")
_NUMBER = "§"


def plain(question: str) -> str:
    """Full-width and Tamil digits become 0-9, curly quotation marks straight ones."""
    text = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c
                   for c in unicodedata.normalize("NFKC", question))
    return text.translate({0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"',
                           0x2013: "-", 0x2014: "-", 0xA7: " "})


def _without_numbers(text: str) -> tuple[str, tuple[str, ...]]:
    """The text with a sign in place of each telephone number, and the numbers in order."""
    places: list[tuple[int, int, str]] = [
        (m.start(), m.end(), normalize(EntityType.PHONE, m[0])) for m in _MOBILE.finditer(text)]
    rest = _MOBILE.sub(lambda m: ";" * len(m[0]), text)
    rest = replace_dates(rest, lambda m: ";" * len(m[0]))
    for match in _OTHER_LONG.finditer(rest):
        try:
            places.append((match.start(), match.end(), normalize(EntityType.PHONE, match[0])))
        except InvalidEntityValue:
            pass
    for start, end, _number in sorted(places, reverse=True):
        text = f"{text[:start]}{_NUMBER}{text[end:]}"
    return text, tuple(number for _start, _end, number in sorted(places))


def numbers_in(question: str) -> tuple[str, ...]:
    return _without_numbers(plain(question))[1]


# ----- Tamil words become English words ------------------------------------------

_TA = "[\u0b80-\u0bff]*"  # the rest of a Tamil word: endings are written onto the word
_FULL_MONTHS = tuple(name.lower() for name in calendar.month_name[1:])
_TAMIL_MONTHS = ("ஜனவரி", "பிப்ரவரி", "மார்ச்", "ஏப்ரல்", "மே", "ஜூன்", "ஜூலை", "ஆகஸ்ட்",
                 "செப்டம்பர்", "அக்டோபர்", "நவம்பர்", "டிசம்பர்")
_COUNTS = {
    1: "one|ஒரு|ஒன்று|oru|onnu", 2: "two|இரண்டு|ரெண்டு|rendu|irandu|randu",
    3: "three|மூன்று|மூணு|moonu|moondru|munu", 4: "four|நான்கு|நாலு|naalu|naangu",
    5: "five|ஐந்து|அஞ்சு|anju|aindhu", 6: "six|ஆறு|aaru", 7: "seven|ஏழு|ezhu|yezhu|elu",
    8: "eight|எட்டு|ettu", 9: "nine|ஒன்பது|onbadhu|ombodhu", 10: "ten|பத்து|pathu|paththu",
    11: "eleven|பதினொரு|பதினோரு|padhinoru", 12: "twelve|பன்னிரண்டு|பன்னெண்டு|pannendu",
    14: "fourteen", 15: "fifteen", 30: "thirty|முப்பது|muppadhu"}
# "Noon" only as a word of its own: "import", "permission" and names such as Mathi contain it.
_NOON = rf"(?<![\u0b80-\u0bff])மதிய(?:ான(?=[மத])|(?![\u0bbe-\u0bcdழர])){_TA}"
_UNIT = (rf"(?P<day>days?\b|நாள்{_TA}|நாட்{_TA}|naa?l[a-z]*|naa?t[a-z]*)|"
         rf"(?P<week>weeks?\b|வார{_TA}|va+ra[a-z]*)|"
         rf"(?P<month>months?\b|மாத{_TA}|மாச{_TA}|ma+[sd]h?a[a-z]*)|"
         rf"(?P<year>years?\b|வருட{_TA}|வருஷ{_TA}|ஆண்டு{_TA}|varu[sd][a-z]*)")
_LAST = r"last|past|previous|கடந்த|கடைசி|போன|சென்ற|kada[nd]+h?a|kadaisi|po+na|sendra"
_THIS = r"this|current|இந்த|i[nd]+h?a|intha"

_WORDS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(unicodedata.normalize("NFKC", pattern)), word) for pattern, word in (
        (r"a\.\s?m\.?(?![a-z])", "am"), (r"p\.\s?m\.?(?![a-z])", "pm"),
        # Endings that stand after a day or an hour.
        (rf"(?:யி|இ)?லிருந்து|(?:\bல\s+|ல\s*)?இருந்து(?!{_TA[:-1]})|"
         r"\b(?:la\s+|le\s+)?iru[nd]+h?u\b|\birunthu\b", " >> "),
        (r"(?<![a-z])mud[h]?al\b|முதல்", " >>f "),
        (rf"வரை{_TA}|\bvarai[a-z]*|\bvaraik[a-z]*", " << "),
        # Days.
        (rf"முந்தா\s?நாள்{_TA}|முந்தா\s?நே[றத]{_TA}|நேற்{_TA}\s*முன்\s?தின{_TA}|"
         r"\bmu[nd]+h?a+\s?na+l[a-z]*|\bmunthana+l[a-z]*|\bne(?:th|t+h?r)u\s+mun\s?[td]h?inam|"
         r"\bday before yesterday\b", " daybeforeyesterday "),
        (rf"நேற்{_TA}|நேத்{_TA}|\bne(?:th|t+h?r)(?:u|i|ai)[a-z]*", " yesterday "),
        (rf"இன்று|இன்றை{_TA}|இன்னை{_TA}|இன்னி{_TA}|\binn?(?:i|ai)k[a-z]*|\bind?h?ru\b", " today "),
        (rf"சமீப{_TA}|\bsa?me+ba[a-z]*", " recently "),
        (r"\b(?:sila|konja)\b|சில|கொஞ்ச", " some "),
        (rf"கிழமை{_TA}|\bki[zl]h?amai[a-z]*", " weekday "),
        # Parts of the day. The longer words first.
        (rf"(?:நள்ளிரவு|நள்ளிரவில்){_TA}|\bnalliravu[a-z]*", " midnight "),
        (rf"நண்பகல்{_TA}|\bnanpagal[a-z]*", " noon "),
        (rf"அதிகாலை{_TA}|விடியற்?\s?காலை{_TA}|\b(?:adhi|athi|vidiya)\s?ka+lai[a-z]*|"
         r"\bearly (?:in the )?mornings?\b", " dawn "),
        (rf"காலை{_TA}|\bka+lai[a-z]*", " morning "),
        (rf"{_NOON}|மத்தியான{_TA}|\bma[dt]h?i?ya+[nm][a-z]*", " afternoon "),
        (rf"மாலை{_TA}|சாய[ங்]*கால{_TA}|\bma+lai[a-z]*|\bsa+ya[n]?ga+la[a-z]*", " evening "),
        (rf"(?:இரவு|இரவில்){_TA}|ராத்திரி{_TA}|\biravu[a-z]*|\bra+t?h?[t]?h?iri[a-z]*", " night "),
        # Before and after stand behind the word in Tamil.
        (rf"முன்{_TA}|\bmunn?a+[dl][a-z]*|\bmunbu\b", " bef> "),
        (rf"மேல்|பிறகு|பின்{_TA}|அப்புறம்|\bmela\b|\bpiragu\b|\bapp?uram\b|\bpinn?a+di\b",
         " aft> "),
    )]
_TAMIL_MONTH_WORDS = [
    (re.compile(unicodedata.normalize("NFKC", (
        rf"(?<=\d)[\s-]*மே(?!{_TA[:-1]})|மே(?=\s*(?:\d|மாத))" if name == "மே" else f"{name}{_TA}"))),
     f" {english} ") for name, english in zip(_TAMIL_MONTHS, _FULL_MONTHS, strict=True)]
_COUNT_WORDS = [
    (re.compile(unicodedata.normalize("NFKC", (
        rf"(?<![a-z\u0b80-\u0bff])(?:{words})(?=\s*(?:{re.sub(r'[?]P<[a-z]+>', '?:', _UNIT)}|மணி|mani|o'?clock))"))),
     f" {count} ") for count, words in _COUNTS.items()]
_HOUR_WORD = re.compile(unicodedata.normalize(
    "NFKC", rf"(\d)\s*(?:மணி{_TA}|mani[a-z]*|o'?\s?clock)(?:\s*(\d\d?)\s*(?:நிமி{_TA}|nimi[a-z]*))?"))
_AFTER_A_DATE = re.compile(unicodedata.normalize("NFKC", (
    rf"^\s*(?:-?\s*(?:ஆம்|ம்|aam\b|m\b))?\s*(?:தேதி{_TA}|[td]h?e[td]h?i[a-z]*)?\s*"
    rf"(?:அன்று|அன்னை{_TA}|ann(?:ai|i)k[a-z]*)?\s*(?:-?\s*(?:க்கு?ப்?|kk?u\b|ல்?(?=\s)|la\b))?\s*")))


def _translate(text: str) -> str:
    for pattern, word in (*_TAMIL_MONTH_WORDS, *_COUNT_WORDS):
        text = pattern.sub(word, text)
    text = _HOUR_WORD.sub(lambda m: f"{m[1]}{f':{m[2]:0>2}' if m[2] else ''} oclock ", text)
    for pattern, word in _WORDS:
        text = pattern.sub(word, text)
    return re.sub(r"\s+", " ", text)


# ----- days ----------------------------------------------------------------------

_YEAR_FIRST = re.compile(
    rf"\b(20\d\d)\s+({'|'.join(_FULL_MONTHS)})\s+(\d{{1,2}})(?!\d)")
_NAME = "|".join((*_FULL_MONTHS, *(name for name in MONTHS if name != "may")))
_SAME_MONTH = [re.compile(p) for p in (
    rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?\s*(to|-|and|until|till|>>f?)\s*"
    rf"(\d{{1,2}}(?:st|nd|rd|th)?)\s+({_NAME})\b",
    rf"\b({_NAME})\s+(\d{{1,2}})(?:st|nd|rd|th)?\s*(to|-|and|until|till|>>f?)\s*"
    r"(\d{1,2})(?:st|nd|rd|th)?(?!\d|:|\s*(?:am|pm|oclock))",
)]
_SHORT_DATE = re.compile(r"(?<![\d/.:-])(\d{1,2})/(\d{1,2})(?:/(\d\d))?(?![\d/])")
_MONTH_ONLY = re.compile(
    rf"\b(?:(?P<sure>in|during|of|for)\s+)?(?:the\s+month\s+of\s+)?"
    rf"(?P<name>{'|'.join(_FULL_MONTHS)})(?:\s+(?P<word>month|மாத{_TA}|மாச{_TA}|ma+[sd]h?a[a-z]*))?"
    r"(?:,?\s+(?P<year>20\d\d))?\b")
_YEAR_ONLY = re.compile(r"\b(?:in|during|of|year)\s+(20\d\d)\b(?!\s*(?:hrs?|hours))")
_SPAN = re.compile(unicodedata.normalize(
    "NFKC", rf"(?<![a-z\u0b80-\u0bff])(?P<which>{_LAST}|{_THIS})\s+(?:(?P<n>\d{{1,3}})\s+)?(?:{_UNIT})"))
_AGO = re.compile(unicodedata.normalize("NFKC", rf"(?<!\d)(?P<n>\d{{1,3}})\s*(?:{_UNIT})\s*(?:ago|bef>|earlier)"))
_THIS_WORD = re.compile(unicodedata.normalize("NFKC", rf"(?:{_THIS})$"))
_VAGUE_DAYS = re.compile(
    r"\b(?:some\s+time|a\s+while|long)\s+(?:ago|back)\b|\bsome\s+(?:காலத்|ka+la)\S*\s+bef>|"
    r"\brecent(?:ly)?\b|\blately\b|\bweekends?\b|\bweekday\b|\bfortnight\b|\blast night\b|\btonight\b|"
    r"\b(?:mon|tues|wednes|thurs|fri|satur|sun)days?\b|\b(?:some|few|couple(?: of)?|several)\s+"
    r"(?:days?|weeks?|months?|naa?l|naa?t|நாள்|நாட்)|"
    r"\b(?:last|past|previous)\s+\d+\s*(?:hours?|hrs?|minutes?|mins?)\b")
_DAY_HINT = re.compile(
    r"(?<!\d)20\d\d(?!\d)|\b\d+(?:st|nd|rd|th)\b|\b(?:days?|weeks?|months?|years?)\b|\bago\b|"
    r"தேதி|நாள்|நாட்|வார|மாத|வருட|ஆண்டு|\bna+l[a-z]*|\bva+ra[a-z]*|\bma+[sd]h?am\b")
_NO_PERIOD = re.compile(
    r"\b(?:which|what|busiest|per|each|every|active|same|e[nd]+h?a)\s+(?:\w+\s+)?"
    r"(?:days?|weeks?|months?|na+l[a-z]*)\b|எந்த\s+நா[ளட]\S*|\bday\s?-?wise\b|"
    r"\bdays?\s+(?:had|has|with|was|did)\b|\bnumber of days\b|\bhow many days\b")
_BEFORE_IT = re.compile(r"(since|starting|from|after|before|until|till|up ?to|between)\s+(?:the\s+)?$")
_BEHIND_IT = re.compile(r"^\s*(>>f|>>|<<|aft>|bef>|onwards?\b)")
_JOIN = re.compile(r"^\s*(to|-|until|till|up ?to|and|>>f?)\s+$|^\s*-\s*$")
_CALL_WORD = re.compile(r"^\s*(?:call|அழைப்|contact|sms|தொடர்)")

_Span = tuple[date, date]


class _Vague(Exception):
    pass


def _month_span(year: int, month: int) -> _Span:
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def _relative(which_is_this: bool, count: int | None, unit: str, today: date) -> _Span:
    if count is not None and which_is_this:
        raise _Vague
    if unit == "day":
        if count is None:
            raise _Vague
        return today - timedelta(days=count - 1), today
    if count is not None and unit == "week":
        return today - timedelta(days=7 * count - 1), today
    if count is not None:
        raise _Vague
    monday = today - timedelta(days=today.weekday())
    if unit == "week":
        return ((monday, today) if which_is_this
                else (monday - timedelta(days=7), monday - timedelta(days=1)))
    first = today.replace(day=1) if unit == "month" else date(today.year, 1, 1)
    if which_is_this:
        return first, today
    before = first - timedelta(days=1)
    return before.replace(day=1) if unit == "month" else date(before.year, 1, 1), before


def _unit(match: re.Match[str]) -> str:
    return next(name for name in ("day", "week", "month", "year") if match[name])


class _DayReader:
    """Replaces each named day or period by a token, then reads the words between them."""

    def __init__(self, today: date, covered: Covered) -> None:
        self._today = today
        self._covered = covered
        self._found: list[tuple[int | None, int | None, int | None] | _Span] = []

    def read(self, text: str) -> tuple[Days | None, str]:
        text = _YEAR_FIRST.sub(r"\3 \2 \1", text)
        text = _SAME_MONTH[0].sub(r"\1 \4 \2 \3 \4", text)
        text = _SAME_MONTH[1].sub(r"\1 \2 \3 \1 \4", text)
        if _VAGUE_DAYS.search(text):
            raise _Vague
        text = replace_dates(text, self._written)
        text = _SHORT_DATE.sub(lambda m: self._token(
            (2000 + int(m[3]) if m[3] else None, int(m[2]), int(m[1]))), text)
        for word, back in (("daybeforeyesterday", 2), ("yesterday", 1), ("today", 0)):
            day = self._today - timedelta(days=back)
            text = re.sub(rf"\b{word}(?:'s)?\b", lambda _m, day=day: self._token((day, day)), text)
        text = _AGO.sub(self._ago, text)
        text = _SPAN.sub(self._span, text)
        text = _MONTH_ONLY.sub(self._month, text)
        text = _YEAR_ONLY.sub(lambda m: self._token(
            (date(int(m[1]), 1, 1), date(int(m[1]), 12, 31))), text)
        parts = re.split(r"⟦(\d+)⟧", text)
        return self._together(parts), re.sub(r"⟦\d+⟧", " ; ", text)

    # ----- tokens ---------------------------------------------------------

    def _token(self, value: tuple[int | None, int | None, int | None] | _Span) -> str:
        self._found.append(value)
        return f" ⟦{len(self._found) - 1}⟧ "

    def _written(self, match: re.Match[str]) -> str:
        parts = match.groupdict()
        name, year = parts.get("name"), parts.get("y")
        month = MONTHS.index(name.lower()) + 1 if name else int(parts["m"])
        return self._token((int(year) if year else None, month, int(parts["d"])))

    def _ago(self, match: re.Match[str]) -> str:
        if match["day"] is None:
            raise _Vague  # "2 weeks ago" is not one day
        day = self._today - timedelta(days=int(match["n"]))
        return self._token((day, day))

    def _span(self, match: re.Match[str]) -> str:
        count = int(match["n"]) if match["n"] else None
        if count == 0:
            raise _Vague
        return self._token(_relative(
            _THIS_WORD.fullmatch(match["which"]) is not None, count, _unit(match), self._today))

    def _month(self, match: re.Match[str]) -> str:
        name = match["name"]
        if name == "may" and not (match["sure"] or match["word"] or match["year"]):
            return match[0]  # "What may be missing?"
        year = int(match["year"]) if match["year"] else None
        return self._token((year, _FULL_MONTHS.index(name) + 1, None))

    # ----- the words between them -----------------------------------------

    def _together(self, parts: list[str]) -> Days | None:
        tokens = [int(token) for token in parts[1::2]]
        if not tokens:
            return None
        if len(tokens) > 2:
            raise _Vague
        before = parts[0]
        behind = _AFTER_A_DATE.sub(" ", parts[2], count=1)
        spans = self._resolve([self._found[token] for token in tokens])
        said = _BEFORE_IT.search(before)
        if len(tokens) == 2:
            join = _JOIN.match(behind)
            word = join[0].strip() if join else None
            if word is None or (word == "and" and not (said and said[1] == "between")):
                raise _Vague
            if spans[1][1] < spans[0][0]:
                raise _Vague
            return spans[0][0], spans[1][1]
        [(first, last)] = spans
        follows = _BEHIND_IT.match(behind)
        if follows and follows[1] == ">>f" and _CALL_WORD.match(behind[follows.end():]):
            raise _Vague  # "since yesterday" or "yesterday's first call"
        word = follows[1] if follows else said[1] if said else None
        if word in ("since", "starting", ">>", ">>f", "onwards", "onward"):
            return first, None
        if word in ("until", "till", "up to", "upto", "<<"):
            return None, last
        if word in ("after", "aft>"):
            return last + timedelta(days=1), None
        if word in ("before", "bef>"):
            return None, first - timedelta(days=1)
        if word in ("from", "between"):
            raise _Vague  # "calls from 5 March": of that day, or since then?
        return first, last

    def _resolve(
        self, values: list[tuple[int | None, int | None, int | None] | _Span]
    ) -> list[_Span]:
        years = [v[0] for v in values if isinstance(v[0], int)]
        spans = []
        for value in values:
            if len(value) == 2:
                spans.append(value)
                continue
            year, month, day = value
            assert month is not None
            if year is None:
                year = years[0] if years else self._year(month, day)
            try:
                spans.append(_month_span(year, month) if day is None
                             else (date(year, month, day),) * 2)
            except ValueError:
                raise _Vague from None
        return spans

    def _year(self, month: int, day: int | None) -> int:
        """The one year in which the imported calls can contain this day."""
        first, last = (at.astimezone(IST).date() if at else None for at in self._covered)
        if first is None or last is None:
            past = (month, day or 1) <= (self._today.month, self._today.day)
            return self._today.year if past else self._today.year - 1
        if first.year == last.year:
            return first.year
        fits = []
        for year in range(first.year, last.year + 1):
            try:
                start, end = _month_span(year, month) if day is None else (date(year, month, day),) * 2
            except ValueError:
                continue
            if start <= last and end >= first:
                fits.append(year)
        if len(fits) != 1:
            raise _Vague
        return fits[0]


# ----- hours ---------------------------------------------------------------------

_PART = "dawn|morning|afternoon|evening|night|midnight|noon"
_PART_BEHIND = re.compile(
    rf"(\d{{1,2}}(?:[:.]\d\d)?)\s*(?:oclock)?\s*(?:at|in the)\s+({_PART})\b")
_CLOCK = (rf"(?:(?P<part{{0}}>{_PART})\s+)?(?P<h{{0}}>\d{{{{1,2}}}})(?:[:.](?P<m{{0}}>\d\d)(?::\d\d)?)?"
          r"(?:\s*(?P<unit{0}>am\b|pm\b|oclock\b|(?<=[:.]\d\d)\s*(?:hrs?|hours)\b))?"
          rf"|(?P<mil{{0}}>\d{{{{4}}}})\s*(?:hrs?|hours)\b|(?P<word{{0}}>noon|midnight)")
_ONE_CLOCK = re.compile(rf"(?<![\d.:⟦§/])(?:{_CLOCK.format(0)})(?![\d:])")
_HOUR_HINT = re.compile(rf"\b(?:{_PART})\b|\btonight\b|\bday\s?time\b|\bduring (?:the )?day\b")
# "after 10", "at 1 to 3": a time was meant, but not which one.
_BARE_BEFORE = re.compile(r"\b(?:after|since|before|until|till|by|at|from)\s+$")
_JOIN_HOURS = re.compile(r"^\s*(?:(?:to|and|-|until|till|up ?to|>>f?|,)\s*)+$")
_CLOCK_BEFORE = re.compile(r"(after|since|from|before|until|till|between|by)\s+(?:the\s+)?$")


@dataclass(frozen=True)
class _Clock:
    hour: int
    minute: int
    sure: bool  # False: could be morning or afternoon
    strong: bool  # written as a time, not just a small number

    def options(self) -> tuple[int, ...]:
        minutes = self.hour * 60 + self.minute
        return (minutes,) if self.sure else (minutes % 720, minutes % 720 + 720)


def _clock(match: re.Match[str]) -> _Clock:
    if match["word0"]:
        return _Clock(12 if match["word0"] == "noon" else 0, 0, True, True)
    if match["mil0"]:
        hour, minute = int(match["mil0"][:2]), int(match["mil0"][2:])
        if hour > 24 or minute > 59:
            raise _Vague
        return _Clock(hour % 24, minute, True, True)
    hour, minute = int(match["h0"]), int(match["m0"] or 0)
    part, unit = match["part0"], (match["unit0"] or "").strip()
    if hour > 24 or minute > 59:
        raise _Vague
    strong = bool(part or unit or match["m0"])
    if unit in ("am", "pm"):
        if hour <= 12:
            hour = hour % 12 + (12 if unit == "pm" else 0)
        return _Clock(hour, minute, True, True)
    if hour > 12 or hour == 0 or (match["m0"] and match["h0"].startswith("0")):
        return _Clock(hour % 24, minute, True, strong)
    if part:
        late = {"dawn": False, "morning": False, "midnight": False, "evening": True,
                "afternoon": hour != 11, "noon": hour != 11, "night": 5 < hour < 12}[part]
        if part == "morning" and hour == 12:
            raise _Vague
        return _Clock(hour % 12 + (12 if late else 0), minute, True, True)
    return _Clock(hour, minute, False, strong)


def _hours(text: str) -> Hours | None:
    text = _PART_BEHIND.sub(r"\2 \1 ", text)
    found = [(m, _clock(m)) for m in _ONE_CLOCK.finditer(text)
             if m["h0"] is None or int(m["h0"]) <= 24]
    pairs = [(a, b) for a, b in zip(found, found[1:], strict=False)
             if _JOIN_HOURS.match(text[a[0].end():b[0].start()])
             and (a[1].strong or b[1].strong or re.search(r"\bbetween\s+$", text[:a[0].start()]))]
    strong = [f for f in found if f[1].strong]
    if len(pairs) > 1 or (not pairs and len(strong) > 1):
        raise _Vague
    if pairs:
        [((_a, first), (_b, second))] = pairs
        if any(f[1] not in (first, second) for f in strong):
            raise _Vague
        return _pair(first, second)
    if not strong:
        bare = any(m["h0"] and int(m["h0"]) <= 12 and _BARE_BEFORE.search(text[:m.start()]) for m, _ in found)
        if bare or _HOUR_HINT.search(text):
            raise _Vague  # "at night": from when until when?
        return None
    [(match, clock)] = strong
    if not clock.sure:
        raise _Vague
    at = _written(clock.options()[0])
    follows = _BEHIND_IT.match(re.sub(r"^\s*(?:க்கு?ப்?|kk?u\b)", " ", text[match.end():]))
    said = _CLOCK_BEFORE.search(text[:match.start()])
    word = follows[1] if follows else said[1] if said else None
    if at != "00:00" and word in ("after", "since", "from", "aft>", ">>", ">>f", "onwards"):
        return at, "00:00"
    if at != "00:00" and word in ("before", "until", "till", "by", "bef>", "<<"):
        return "00:00", at
    raise _Vague


def _pair(first: _Clock, second: _Clock) -> Hours:
    """"11 pm to 4": the 4 is the next one after 11 pm."""
    if not first.sure and not second.sure:
        raise _Vague
    if first.sure:
        start = first.options()[0]
        end = min(second.options(), key=lambda at: (at - start) % 1440 or 1440)
    else:
        end = second.options()[0]
        start = min(first.options(), key=lambda at: (end - at) % 1440 or 1440)
    if start == end:
        raise _Vague
    return _written(start), _written(end)


def _written(minutes: int) -> str:
    return f"{minutes // 60:02}:{minutes % 60:02}"


# ----- direction and call type ---------------------------------------------------

_TO_TA = r"(?:க்கு|\bk?ku\b)"
# Words of a direction that ``direction`` could not place.
_MAYBE_DIRECTION = re.compile(unicodedata.normalize("NFKC", (
    r"அழை(?!ப்)|\b(?:made|receiv\w*|sent|rang|(?:call|phon|dial|text|messag)(?:ed|led|ing))\b")))
_SMS = re.compile(unicodedata.normalize("NFKC", (
    r"\bsms(?:es)?\b|\bmsgs?\b|\bmessages?\b|\btexts?\b|\btexted\b|குறுஞ்செய்தி|எஸ்\.?\s?எம்\.?\s?எஸ்|மெசேஜ்")))
_VOICE = re.compile(r"\bvoice\b|குரல்")
# "How many calls" asks for one number. Not: how many people or days, how long, or a count for
# each day or person. A list stays a list, although "show that it was so many" is no list.
_HOW_MANY = (r"(?:\bhow\s+many|\bnumber\s+of|\bno\.?\s+of|\bcount\s+of|எத்தனை(?!ய)|எத்தன(?!ை)|எவ்வளவு|எவ்ளோ|எண்ணிக்கை(?!\s*ப்?படி)|"
             r"\by?e(?:t|th|tth?|ththh?)ana?i?\b|\by?evv?a?low?\b|\by?evv?alavu\b|\bennikk?ai\b)")
_ONE_CALL = (r"(?:\b(?:calls?|sms|msgs?|messages?|times|murai|thadav[ae]i?|tharam|vaatti)|அழைப்பு|அழைப்ப|கால்|முறை|தடவை|தரம்|"
             r"குறுஞ்செய்தி|மெசேஜ்)")
_OTHER_AMOUNT = (r"(?:நேர|neram|நாள|நாட்|naa?l|பேர|\bper\b|மணி|mani|people|persons?|numbers?|contacts?|days?|minutes?|"
                 r"seconds?|hours?|files?)")
_A_TOTAL = re.compile(unicodedata.normalize("NFKC", (
    rf"\bhow\s+often\b|{_HOW_MANY}\S*\s+(?:(?!{_OTHER_AMOUNT})[^\s,]+\s+){{0,2}}{_ONE_CALL}|"
    rf"{_ONE_CALL}[^\s,]*\s+(?:(?!{_OTHER_AMOUNT})[^\s,]+\s+)?{_HOW_MANY}(?!\S*\s+(?:{_OTHER_AMOUNT}))")))
_SHOW_THAT = re.compile(unicodedata.normalize("NFKC", (
    r"\b(?:show|tell)\s+(?:me\s+)?(?=how\s+many|the\s+(?:total|number|count))|"
    r"(?:ன்னு|னு|என்று|\bnu)\s+(?:காட்டு|காமி|kaa?t+u|kaa?mi)\S*")))
_A_LIST = re.compile(unicodedata.normalize("NFKC", (
    r"\b(?:list|show|details?)\b|பட்டியல்|லிஸ்ட்|விவர|காட்டு|காமி|\bkaa?t+u|\bkaa?mi")))
_FOR_EACH = re.compile(unicodedata.normalize("NFKC", (
    r"\b(?:per|each|every|daily|which|whom?|when|what\s+times?|busiest|average|most|wise|rank|sort|order(?:ed)?)\b|ஒவ்வொரு|தினமும்|வாரியா|எந்த|"
    r"யார|எப்ப|அதிக|\bov+oru|\bdhinamum|\bvaariyaa?|\be[nd]+h?a\b|\bentha\b|\bya+r|\bepp[ao]|\badhiga")))
# Records of SMS hold no text, and messages of other programs are not in them at all.
_MESSAGE_TEXT = re.compile(unicodedata.normalize("NFKC", (
    r"(?<!\bthe\s)\bsaid\b|\b(?:say|says|written|wrote|wording|contents?|read\s+out|text\s+of)\b|"
    r"\bcontain(?:s|ed|ing)?\s+(?:the\s+|an?\s+)?(?:words?|text|otp|links?|codes?|[\"'])|"
    r"எழுதி|உள்ளடக்க|என்ன\s+சொல்|\bezhu[dt]h?i|\benna\s+sol")))
_OTHER_PROGRAM = re.compile(unicodedata.normalize("NFKC", (
    r"(?:\b(?:whats\s?app|telegram|instagram|facebook|messenger)\b|வாட்ஸ்\s?-?\s?அப்|வாட்சப்|டெலிகிராம்)\S*\s+"
    r"(?:[^\s§]+\s+)?(?:messages?|msgs?|chats?|calls?|sms|texts?|மெசேஜ்|செய்தி|குறுஞ்செய்தி|அழைப்பு|கால்)")))
_CALLS = re.compile(r"\bcalls?\b|அழைப்ப")

_AMOUNT = r"\d+\s*(?:s|secs?|seconds?|mins?|minutes?|hours?|hrs?|calls?|times)\b"
_UNSUPPORTED = re.compile(unicodedata.normalize("NFKC", (
    rf"\b(?:longer|shorter|more|less|fewer|greater|over|under|above|below|exceeding|at least|at most|"
    rf"minimum|maximum)\s+(?:than\s+|of\s+)?{_AMOUNT}|"
    rf"\d+\s*(?:நிமிட|வினாடி|விநாடி|nimi|second|minute|sec\b|min\b){_TA}[a-z]*{_TO_TA}?\s*(?:aft>|bef>|கூட|குறை|adhig|kammi)|"
    r"\b(?:compare|comparison|compared|versus|vs)\b|ஒப்பிட|\boppi[dt]"
    r"|\b(?:except|excluding|other than|apart from|not between|outside)\b|தவிர|\bthavira\b|"
    # A list always holds all calls: "the last 10" or "the 100 longest" would be shown as all.
    r"(?:\b(?:first|last|latest|recent|kadaisi|mudhal)|கடைசி|முதல்)\s+\d+\s+(?:calls?|sms|messages?|records?|அழைப்பு)|"
    r"\b\d+\s+(?:longest|shortest|latest|most\s+recent)\b|"
    # The files do not say whether a call was answered.
    r"\b(?:missed|unanswered|unattended|not\s+answered)\s+calls?\b|எடுக்காத\s+(?:அழைப்பு|calls?|கால்)|"
    r"\b(?:from|at|in|near|via|using)\s+(?:the\s+)?(?:tower|cell)\b")))

# Two numbers: what lies between them, or a third one that both have? No search finds the third.
_BETWEEN_THEM = re.compile(unicodedata.normalize("NFKC", (
    r"\bbetween\s+(?:[a-z]+\s+){0,3}§\s*(?:and|&|,)\s*(?:[a-z]+\s+){0,2}§|"
    r"§\s+(?:[a-z]+\s+)?in\s+(?:touch|contact)\s+with\s+§|"
    r"§[^§]{0,30}§[^§]{0,30}(?:இடை|நடு|\bnadu|\bidai)")))
_IN_COMMON = re.compile(unicodedata.normalize("NFKC", (
    r"(?<!most )\bcommon\b|\bmutual\b|\bboth\s+(?:[a-z]+\s+){0,2}§|\bmiddle\s?m[ae]n\b|"
    r"பொதுவா|\bpo[td]h?uva")))
# Two numbers, but not the calls between them.
_NOT_BETWEEN = re.compile(
    r"§[^§]*\b(?:without|not\s+(?:with|to|from)|or)\s+(?:[a-z]+\s+)?§|"
    r"§\s*(?:and|&)\s*§\s+(?:each|both)\b|"
    r"§\s*(?:and|&)\s*§\s+(?:ma[kd]e|receive|get|got|sen[dt]|place)\w*\b(?!.*\beach\s+other\b)")
_SHORT_NUMBER = re.compile(
    r"\b(?:to|from|with|by|and|number)\s+(?!20\d\d\b)(\d{3,6})\b(?!\s*(?:to\b|-|hrs?\b|hours\b|am\b|pm\b|[a-z]*\s*(?:mins?|secs?)))")
_ANOTHER_NUMBER = re.compile(unicodedata.normalize("NFKC", (
    r"\b(?:who|whom|whose|which|another|same|shared?|people|persons?|intermediar\w+|mediators?|third|through|via)\b|"
    r"\bother\s+(?:numbers?|contacts?)\b|\bnumbers\s+(?:[a-z]+\s+)?between\b|"
    r"யார|எந்த|வேற|\bya+r|\be[nd]+h?a\b|\bentha\b|\bvera\b")))


# "yaaru perula", "yaaroda sim": the owner. Not "ethana per" (people) and not "yaaroda pesinaaru".
_WHOSE = re.compile(unicodedata.normalize("NFKC", (
    r"\bya+ru?(?:da|oda)?\s+p(?:ae?|e)(?:ya)?r[ua]?\s?(?:la|le|il)\b|"
    r"\bya+r[uo]da\s+(?:sim|number|nambar|phone|mobile|connection)\b|"
    r"\bowner\s+(?:ya+ru?\b|யார)|(?:\bya+ru?|யாரு?)\s+owner\b|\bwhose\s+name\b|"
    r"யார\S*\s+(?:பேர்ல|பேருல|பேரில்|பெயர்ல|பெயரில்)|யாரோட\s+(?:நம்பர்|எண்|சிம்|போன்|sim|number|phone)")))
_ANY_CALLS = re.compile(unicodedata.normalize("NFKC", r"\b(?:calls?|called|sms|msgs?|messages?)\b|\bpesi|அழை|பேசி|பேசு"))
# "yaar kooda pesinaaru": with whom. Not what was said, and not who was met.
_WITH_WHOM = re.compile(unicodedata.normalize("NFKC", (
    r"(?:\bya+r(?:u?\s?(?:koo?da|kuda|kitta)|u?dan|[uo]da)|யார்?\s?(?:கூட|கிட்ட)|யாருடன்|யாரோட|யாரிடம்)"
    r"(?!\s+irun)\s+(?:\S+\s+){0,2}(?:pesu|pesi|pesar|பேசு|பேசி|contact|talk)|"
    r"\bwith\s+whom\b.*\b(?:speak|spoke|talk|contact|touch)|"
    r"\bwhom?\b.*\b(?:in\s+(?:contact|touch)|talk(?:s|ed|ing)?|speak(?:s|ing)?|spoke)\s+(?:with|to)\b")))
_WHAT_WAS_SAID = re.compile(unicodedata.normalize("NFKC", (
    r"\b(?:what|about|say|said|enna|edha?i?\s+pa(?:t|th|tth)+i|both|common|files?)\b|என்ன|பத்தி|பற்றி")))

# One person or telephone, but no number. In Tamil the endings follow without a space, except
# that of the plural: "all suspects" can mean the whole case.
_ALONE = "(?<![\u0b80-\u0bff])"
_SOMEBODY = re.compile(unicodedata.normalize("NFKC", (
    r"\b(?:suspect|accused|victim|complainant|culprit|offender|caller|he|she|him|his|her)\b|"
    r"\b(?:this|that)\s+(?:number|phone|mobile|sim|person|man|woman)\b(?!\s+of\b)|"
    rf"{_ALONE}(?:சந்தேக\s?நபர|குற்றவாளி|குற்றம்\s?சாட்டப்பட்டவர|பாதிக்கப்பட்டவர|புகார்தாரர|அவர|அவன|அவள)(?!்?கள்)|"
    rf"{_ALONE}அவ(?![\u0b80-\u0bff])|"
    rf"{_ALONE}(?:இந்த|அந்த)(?:[கசதப]்)?\s+(?:எண்(?!ணிக்)|நம்பர|போன|ஃபோன|சிம்|நபர்(?!கள்)|ஆள|number|phone|mobile|sim)|"
    r"\b(?:kut+ravaali|sand[h]?ega\s?nabar|ava(?:[rnl](?:u|oda|udaiya|ukku|kku|kitta)?)?)\b|"
    r"\b(?:i[nd]+h?a|a[nd]+h?a|intha|antha)\s+(?:number|n[ua]mb[ae]r|phone|mobile|sim|nabar|aal)\w*")))
# A time that only the officer knows. The words around the event must say that a time is meant.
_EVENT = (r"(?:crime|incident|murder|killing|robbery|theft|burglary|offence|offense|attack|assault|accident|kidnap\w*|"
          r"occurrence|festival|function|wedding)")
_EVENT_TA = (r"(?:குற்ற(?!ம்\s?சாட்ட|வாளி)|சம்பவ|கொலை|திருட்டு|கொள்ளை|விபத்து|தாக்குதல்|கடத்தல்|திருவிழா|\bkut+ram(?!\s?saa)|"
             r"\bsambava|\bkolai|\bthirut+u|\bkollai|\bvibath|\bthiruvizha|\b" + _EVENT[3:-1].replace("|", r"\b|\b") + r"\b)")
_AT_AN_EVENT = re.compile(unicodedata.normalize("NFKC", (
    rf"\b(?:before|after|during|since|until|till|around|(?:time|day|night|date|hour|moment)\s+of)\s+(?:the\s+)?{_EVENT}\b(?!\s+case)|"
    rf"{_EVENT_TA}[^\s§]*\s+(?:ku\s+)?(?:bef>|aft>|போது|அப்போ|சமய|நேர|\bappo|\bsamaya|\bpo[dt]h?u\b|"
    r"நட[நக]\S*\s+\S|\bnada[nk]\S*\s+\S)")))
_THAT_DAY = re.compile(unicodedata.normalize("NFKC", (
    r"\bthat\s+(?:same\s+)?(?:day|night|morning|afternoon|evening|week|month)\b|"
    rf"{_ALONE}(?:அன்று|அன்றைய|அன்றிரவு|அன்னை|அன்னிக்கு|அந்த\s+(?:நாள|நாளி|இரவு|night\b))|"
    r"\bann(?:ai|i)k+u\b|\ba[nd]+h?a\s+(?:na+l|night|day)\b")))


def names_somebody(question: str) -> bool:
    """One person or telephone is meant. Whether a number is given is not looked at."""
    return _SOMEBODY.search(plain(question).lower()) is not None


def names_that_day(question: str) -> bool:
    """A day that was spoken of before. A question that follows another one may know it."""
    return _THAT_DAY.search(plain(question).lower()) is not None


def asks_whose(question: str) -> bool:
    """In whose name a number is. A question that also names calls is left to the other rules."""
    text = plain(question).lower()
    return _WHOSE.search(text) is not None and _ANY_CALLS.search(text) is None


def asks_with_whom(question: str) -> bool:
    text = plain(question).lower()
    return _WITH_WHOM.search(text) is not None and _WHAT_WAS_SAID.search(text) is None


def speaks_of_sms(seen: Reading) -> bool:
    return seen.kind is Kind.SMS or "kind" in seen.open


def asks_how_many(question: str) -> bool:
    """One total of calls or SMS, and nothing else."""
    text = _SHOW_THAT.sub(" ", plain(question).lower())
    return _A_TOTAL.search(text) is not None and not (_A_LIST.search(text) or _FOR_EACH.search(text))


def not_in_any_record(question: str) -> str | None:
    """Why no search can answer this question about messages, whatever a model says."""
    text = plain(question).lower()
    if _OTHER_PROGRAM.search(text):
        return "OUT_OF_SCOPE"
    return "CALL_CONTENT" if _SMS.search(text) and _MESSAGE_TEXT.search(text) else None


def about_two_numbers(question: str) -> bool:
    """True only if the question is about the calls between its two numbers and nobody else."""
    text, numbers = _without_numbers(plain(question).lower())
    return len(set(numbers)) == 2 and _BETWEEN_THEM.search(text) is not None and not (
        _IN_COMMON.search(text) or _ANOTHER_NUMBER.search(text))


def read(question: str, today: date, covered: Covered) -> Reading:
    text, numbers = _without_numbers(plain(question).lower())
    english = _translate(text)
    days: Days | Unclear | None
    hours: Hours | Unclear | None
    try:
        days, rest = _DayReader(today, covered).read(english)
    except _Vague:
        days, rest = Unclear("PERIOD_UNCLEAR"), replace_dates(english, lambda _m: " ; ")
        rest = re.sub(r"\b(?:last|past|previous)\s+\d+\s*(?:hours?|hrs?)\b|\blast night\b", " ", rest)
    unsupported = _UNSUPPORTED.search(english) is not None or (
        len(set(numbers)) == 2 and (_IN_COMMON.search(text) or _NOT_BETWEEN.search(text)) is not None)
    try:
        hours = _hours(_UNSUPPORTED.sub(" ; ", rest))
    except _Vague:
        hours = Unclear("HOURS_UNCLEAR")

    said = who_called.read(text, rest)
    caller = said if isinstance(said, int) else None
    direction = Unclear("DIRECTION_UNCLEAR") if said == who_called.ASK else (
        said if isinstance(said, Direction) else None)
    sms, voice, calls = (p.search(text) is not None for p in (_SMS, _VOICE, _CALLS))
    kind = Kind.SMS if sms and not (calls or voice) else Kind.VOICE if voice and not sms else None

    if days is None and _AT_AN_EVENT.search(english):
        days = Unclear("PERIOD_UNCLEAR")
    unread = set()
    if days is None and _DAY_HINT.search(_NO_PERIOD.sub(" ", english)):
        unread.add("days")
    if hours is None and re.search(r"நேர|\bneram\b", text):
        unread.add("hours")
    if numbers and said is None and _MAYBE_DIRECTION.search(who_called.without_both_ways(text)):
        unread.add("direction")
    if kind is None and sms and calls:
        unread.add("kind")
    short = _SHORT_NUMBER.search(rest) if len(numbers) == 1 and hours is None else None
    return Reading(numbers, days, hours, direction, caller, kind, unsupported, frozenset(unread),
                   short[1] if short else None)
