"""Who called whom, read from the words of a question.

In Tamil the ending of the number says it, together with the verb: "X-க்கு பண்ண calls" went to
X, "X பண்ண calls" were made by X, and "X-ல இருந்து வந்த calls" also came from X, although
வந்த means "came". So the ending counts only if it stands at the number itself. The endings of
days and times ("10 மணிக்கு", "நேற்றிலிருந்து") are taken out before.

Nothing is guessed. A question that leaves out who called is ``ASK``: the officer is asked,
because a search in both directions would look like an answer. A question about all calls has
no direction. The word lists need the review of a Tamil speaker.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

from app.investigation.query_models import Direction

NUMBER = "§"  # stands for each telephone number
Ask = Literal["ASK"]
ASK: Ask = "ASK"
_T = "[\u0b80-\u0bff]"


def _re(pattern: str) -> re.Pattern[str]:
    return re.compile(unicodedata.normalize("NFKC", pattern))


# ----- words that are not about a call --------------------------------------------

_PART = "dawn|morning|afternoon|evening|night|midnight|noon"
_END = rf"[\s-]*(?:க்கு{_T}*|ல்?(?!{_T})|இல்|ku\b|la\b|il\b)?\s*(?:>>f?|<<|aft>|bef>)?"
_WHEN = _re(
    rf"(?:\b(?:{_PART})\s+)?\b\d{{1,2}}(?:[:.]\d\d)?\s*(?:oclock|am\b|pm\b|hrs?\b|hours\b){_END}|"
    rf"\b(?:{_PART}|today|yesterday|recently|weekday)\b{_END}|"
    rf";\s*-?\s*(?:ஆம்|ம்|aam\b|m\b)?\s*(?:தேதி{_T}*|[td]h?e[td]h?i[a-z]*)?{_END}")
_NOT_WANTED = r"(?:வேண்டா|வேணா|வேணாம்|\bv[ea]+n+d?a+m?\b|இல்லாம|\billa+ma)"
_NAMED = (r"(?:incoming|inbound|outgoing|outbound|received|dialled|dialed|உள்வரும்|வெளிச்செல்லும்|"
          r"ulvarum|velichell?um|receive|dial|attend)")
_NOT_THIS = _re(
    rf"{_NAMED}\S*\s+(?:[^\s§,]+\s+)?{_NOT_WANTED}\S*|"
    r"\b(?:do\s+not|don't|not|no|without|exclude|excluding)\s+(?:(?:show|include|list|count|the|any|me)\s+)*"
    rf"{_NAMED}(?:\s+(?:calls?|sms|messages?))?(?:\s+(?:of|for|to|from|by)\s+§)?")
_TO_THE_PROGRAM = _re(
    # "print it", "write it down", "registered", "arrested": not a call.
    r"(?:filter|check|print|mail|save|search|select|sort|list|compare|track|trace|verify|register|open|"
    r"group|count|export|download|share|add|remove|type|block|arrest|file|record|பதிவு|கைது|தேடி|தேடு)"
    r"(?:-?ஐ|\s+ah)?\s+(?:pann|பண்ண|செய்|se(?:i|y))\S*|"
    r"(?:எடுத்து|\bedu[th]+u)\s+(?:குடு|தா|காட்|kudu|kodu|tha|kaa?t)\S*|"
    r"(?:அனுப்பி|\banup+i)\s+(?:வை|குடு|தா|vai|kudu|tha)\S*|"
    r"எனக்கு|எங்களுக்கு|\bena[k]+u\b|\benga(?:lu)?[k]+u\b|"
    # "X வந்து ...": only a filler.
    r"வந்து(?=\s)|\bvan[dt]h?u\b(?!\s+iru)")
_RECORDS_CAME = _re(  # "from which file did the records come?"
    r"(?:விவர|பதிவு|பதிவ|கோப்ப|data|files?\b|records?\b|details?\b)\S*\s+(?:[^\s§;]+\s+){0,2}(?:வந்|கிடை|van[dt]h)\S*|"
    r"(?:பற்றி|பத்தி|குறித்து|\bpa[td]h?i)\s+(?:வந்த|கிடைத்த|van[dt]h?a)\b")
_OTHER_NEWS = _re(r"(?:வந்த|van[dt]h?a)\s+(?:complaint|report|தகவல்|புகார்|mail)")


def _only_calls(text: str) -> str:
    """The question without days, times, requests to the program and unwanted directions."""
    for pattern in (_WHEN, _NOT_THIS, _TO_THE_PROGRAM, _RECORDS_CAME):
        text = pattern.sub(" ; ", text)
    return text


# ----- the ending of a number -------------------------------------------------------

_NOUN = (r"(?:எண்|நம்பர்?|ஃ?போன்(?!ல)|மொபைல்|சிம்|n[ua]mb[ae]r|phone(?!\s+(?:pann|பண்ண|அடி|adi|போ|po|call))|"
         r"mobile|sim(?:\s?card)?)")
_N = "(?:ண(?=[\u0bbe-\u0bcd]))?"  # எண் + உக்கு is written எண்ணுக்கு
_ENDINGS: tuple[tuple[str, re.Pattern[str]], ...] = tuple((name, _re(pattern)) for name, pattern in (
    ("FROM", rf"{_N}(?:ி|ு)?(?:ல்|ல|இல்|இடம்|\s*கிட்டே?|il\b|la\b|le\b|\s*k+it+[ae]\b|idam\b)?[\s'-]*>>(?!f)|ிடமிருந்து|இடமிருந்து"),
    ("BOTH", rf"{_N}ு?க்கும்|[uk]*kum\b"),
    ("TO", rf"{_N}ு?க்கு|{_N}ிற்கு|ற்கு|[uk]*ku\b"),
    ("BY", rf"{_N}ால்|ஆல்|a+l\b"),
    ("TO", rf"{_N}ை(?:[கசதப]்)?(?!{_T})|{_N}ையா|ஐ|ai\b|ah\b"),
    ("WITH", rf"{_N}ு?டன்|உடன்|{_N}ோடு|கூட|கிட்ட|ko+da\b|ku+da\b|udan\b|odu\b|k+it+a\b"),
    ("OF", rf"{_N}ோட|{_N}ு?டைய|உடைய|ஓட|{_N}ின்|இன்|ன்(?!{_T})|oda\b|udaiya\b|'?s\b"),
    ("AT", rf"{_N}ில்?(?!{_T})|இல்|ல்?(?!{_T})(?<=ல|்)|la\b|il\b|le\b"),
))
_AFTER_NUMBER = _re(rf"(?:[\s'-]*(?:oda\b|udaiya\b|ஓட|உடைய|'?s\b))?\s*-?\s*{_NOUN}")


def _endings(text: str) -> list[str]:
    """For each number how it stands in the sentence; "" without an ending."""
    found = []
    for match in re.finditer(NUMBER, text):
        rest = text[match.end():]
        if noun := _AFTER_NUMBER.match(rest):
            rest = rest[noun.end():]
        rest = re.sub(r"^[\s'-]+", "", rest)
        found.append(next((name for name, pattern in _ENDINGS if pattern.match(rest)), ""))
    return found


# ----- who, and what was done --------------------------------------------------------

_WHOM = _re(r"யாரை|யாருக்க[ுெ]|எந்த(?:ெந்த)?\s+(?:எண்ணை|எண்ணுக்கு|நம்பருக்கு|number[\s-]*க்கு)|எவரை|எவருக்கு|"
            r"\bya+ru?\s?k+[ue]|\bya+rai\b|\bya+ra\b")
_FROM_WHOM = _re(r"யாரிடமிருந்து|யாரு?\s*கிட்ட\s*>>|\bya+ru?\s?k*it+a\s*>>")
_WITH_WHOM = _re(r"யாருடன்|யார[ு்]?\s*கூட|யாரோட|யார்?\s*கிட்ட|\bya+ru?\s?(?:ko+da|ku+da|k+it+a|oda|udan)\b|\bya+roda\b")
_WHO = _re(rf"யார்|யாரு|யாரெ|யாரும்|யாவர்|எவர்|\bya+ru?\b|\bya+r(?:um|el+a+m)\b")
# "Those who called": they are the callers, so the number is not.
_THOSE_WHO = _re(rf"{_T}{{3,}}வ(?:ர்கள்|ங்க)|[a-z]{{3,}}avanga\b|{_T}{{3,}}வர்(?!{_T})")

_OBJECT = (r"(?:calls?|phone|ring|dial|sms|msgs?|messages?|texts?|try|போன்|கால்|டயல்|அழைப்பு|குறுஞ்செய்தி|"
           r"மெசேஜ்)")
# "Did", but not the request "do it": பண்ணுங்க, பண்ணாதீங்க.
_DID = r"(?:பண்ண(?!ு(?:ங்க|$|\s)|ி\s|ாத)|பண்ணுற|பண்ணுச்|\bpann(?!u\b|ung|i\b|aadh?ee|adh?ee))"
_PLACED = _re(
    rf"{_OBJECT}\S*\s+(?:[^\s§;]+\s+)?{_DID}|{_DID}\S*\s+(?:[^\s§;]+\s+)?{_OBJECT}|"
    r"அழை(?:த்|க்|ச்)|கூப்பி|கூப்டு|கூப்ட|\bko+p+i?[td]|"
    r"(?:call|phone|போன்|கால்|டயல்|dial|sms|அழைப்பு)\S*\s+செய்|செய்(?:த|யப்பட்ட)\s+(?:அழைப்பு|calls?|sms|குறுஞ்)|"
    r"அனுப்ப(?:ி|ல|ு[னற]|ப்ப)|\banup+(?:[iu]n(?!g)|i[yc]|al|u[rd])|"
    r"(?:அழைப்பு|call|கால்|போன்|phone|ring|dial|sms|message)\S*\s+(?:விடு|போட்ட|அடிச்|அடித்|குடுத்|கொடுத்|குடுக்|"
    r"pot+a|adich|adith|kudu?th?|kodu?th?)")
# "Numbers that X contacted": in both directions, unless the sentence says to whom.
_CONTACTED = _re(rf"தொடர்பு\s*கொ[ணள]|\bcontact\S*\s+(?:[^\s§;]+\s+)?{_DID}")
_PASSIVE = _re(r"அழைக்கப்பட்ட|அனுப்பப்பட்ட")
_CAME = _re(
    r"வந்த|வந்துச்|வந்திரு|வந்தி|வருது|வருகி|வரல|வராத|கிடைத்|கிடைச்|கெடச்|"
    r"\bvan[dt]h?(?:a|i|u(?:ch|s))|\bvan[dt]h?u\s+iru|\bvaru[dt]h?u|\bvaral+a")
_WENT = _re(r"போன(?!்)|போச்சு|போயி|போகுது|போகல|சென்ற|\bpo+na\b|\bpo+na(?:dh?u|v)|\bpo+ch+u|\bpo+[yi]+ru|\bsendr")
_ANSWERED = _re(
    r"\b(?:receive|attend|answer|miss|pick(?:\s?up)?)\s+(?:pann|பண்ண|செய்|ஆன|ஆச்|aa?na|aa?ch)\S*|எடுத்த(?!ு)|எடுக்கல|"
    r"\bedu[th]+a|\bedukal|பெற்ற|பெறப்பட்ட|வாங்கின|வாங்கிய")
_TALKED = _re(r"பேசி|பேசு|பேசின|\bpes[iu]")
_BETWEEN = _re(r"இடை|நடு|\bnadu|\bidai|\bbetween\b")


def of_one_number(text: str) -> Direction | Ask | None:
    """``text`` has ``§`` for the number and marks such as ``>>`` for "from" (see ``reading``)."""
    text = _only_calls(text)
    ends = _endings(text)
    if len(ends) != 1:
        return None
    [end] = ends
    news = _OTHER_NEWS.search(text) is not None
    answered = _ANSWERED.search(text) is not None
    text = _ANSWERED.sub(" ; ", text)
    whom, from_whom = _WHOM.search(text) is not None, _FROM_WHOM.search(text) is not None
    if _WITH_WHOM.search(text) and end == "" and not (whom or from_whom):
        return None  # "with whom": in both directions
    rest = _WITH_WHOM.sub(" ", _FROM_WHOM.sub(" ", _WHOM.sub(" ", text)))
    they = _WHO.search(rest) is not None or _THOSE_WHO.search(rest) is not None
    placed, came, went = (p.search(text) is not None for p in (_PLACED, _CAME, _WENT))
    if end or whom or from_whom:
        placed = placed or _CONTACTED.search(text) is not None

    found: set[Direction | Ask] = set()
    if end == "FROM" and not news:
        found.add(Direction.OUTGOING)
    elif end == "BY":
        found.add(Direction.INCOMING if answered and not placed else Direction.OUTGOING)
    elif end == "TO" and (placed or came or went or answered):
        found.add(ASK if whom else Direction.INCOMING)
    elif end == "TO" and _TALKED.search(text) and _WHO.search(rest):
        found.add(ASK)  # "talked to X" or "phoned X"?
    elif end == "" and _PASSIVE.search(text):
        found.add(ASK)
    elif end == "":
        if from_whom:
            found.add(Direction.INCOMING)
        elif whom and (placed or went):
            found.add(Direction.OUTGOING)
        elif placed:
            found.add(ASK if they else Direction.OUTGOING)
        elif came or went:
            found.add(ASK)
        if answered:
            found.add(Direction.INCOMING)
    elif end != "WITH" and (placed or came or went):  # "X-ல வந்த calls": could be either
        found.add(ASK)
    if news:
        found.add(ASK)
    return None if not found else found.pop() if len(found) == 1 else ASK


def caller_of_two(text: str) -> int | Ask | None:
    """Which of two numbers called the other. ``None``: the calls between them are meant."""
    text = _only_calls(text)
    ends = _endings(text)
    if len(ends) != 2 or "BOTH" in ends or "WITH" in ends or _BETWEEN.search(text):
        return None
    placed, came, went = (p.search(text) is not None for p in (_PLACED, _CAME, _WENT))
    placed = placed or _CONTACTED.search(text) is not None
    if ends.count("FROM") == 1:
        return ends.index("FROM")
    if ends.count("BY") == 1:
        return ends.index("BY")
    if ends.count("TO") == 1 and ends.count("") == 1 and placed and not _LISTED.search(text):
        return ends.index("")
    return ASK if (placed or came or went) else None


_LISTED = _re(r"§\s*(?:,|and\b|&|மற்றும்|\bmatrum\b)\s*§")

# ----- English ------------------------------------------------------------------------

_CALL = r"(?:call|phon|dial|text|messag|ring)"
_DID_CALL = r"(?:called|phoned|dialled|dialed|texted|messaged|rang|rung|contacted)"
_THING = r"(?:calls?|sms|smses|messages?|texts?|sent|made|placed|dialled|dialed)"
_WHERE_IN = r"\bincoming\b|\binbound\b|உள்வரும்|\bulvarum\b"
_WHERE_OUT = r"\boutgoing\b|\boutbound\b|வெளிச்செல்லும்|\bvelichell?um\b"
_IN_WORD, _OUT_WORD = _re(_WHERE_IN), _re(_WHERE_OUT)
_MADE = r"(?:made|make|sent|send|placed|dialled|dialed|called|outgoing)(?:\s+(?:to|from|by))?"
_GOT = r"(?:received|receive|got|get|answered|incoming)(?:\s+(?:from|by))?"
_BOTH_WAYS = _re(rf"\b{_MADE}\s*(?:and|or|&|/|,)\s*{_GOT}\b|\b{_GOT}\s*(?:and|or|&|/|,)\s*{_MADE}\b|"
                 r"\bvice\s+versa\b|\bother\s+way\s+(?:a?round)\b|\bboth\s+(?:directions|ways)\b|"
                 r"\beither\s+(?:direction|way)\b|\beach\s+other\b|\band\s+back\b")
_ONE = {who: ([_re(p.replace("@", who)) for p in ins], [_re(p.replace("@", who)) for p in outs])
        for who, ins, outs in [(who, (
            rf"\b{_THING}\s+to\s+@", rf"\b(?:was|were|is|did|does)\s+@\s+(?:being\s+|get\s+|ever\s+)*{_DID_CALL}\b",
           rf"\b{_DID_CALL}\s+@", rf"\b(?:who|any(?:one|body)|some(?:one|body)|every(?:one|body)|people|numbers?)\s+"
            rf"(?:(?:has|have|had|is|was|were|been|all|ever|also|that|which)\s+)*{_CALL}\w*\s+@",
            r"\b(?:came|come|coming|went|arrived)\s+(?:in\s+)?to\s+@", r"\b(?:did|does|has|had)\s+@\s+(?:ever\s+)?(?:get|got|answer)",
            r"@\s+(?:got|gets|answered)\b", r"\b(?:answered|got|picked\s+up)\s+by\s+@",
            rf"\breceiv\w*(?!\w*\s+(?:from\s+@|pann|பண்ண|ஆன|aa?na))"), (
            r"\breceived\s+from\s+@", rf"\b{_THING}\s+(?:from|by)\s+@",
            rf"\b(?:did|does|has|had|have)\s+@\s+(?:ever\s+|often\s+)?(?:{_CALL}|make|made|place|sen[dt])",
            rf"(?<!\bwas )(?<!\bwere )(?<!\bis )@\s+(?:{_CALL}\w*ed|rang|made|placed|sent|dialled)\b",
            rf"\b(?:was|is|were)\s+@\s+(?:{_CALL}\w*ing)\b",
            r"\b(?:came|come|coming|went|going)\s+(?:out\s+)?from\s+@")) for who in (
                NUMBER, r"(?:he|she|it|they|him|her|them)\b")]}


def in_english(text: str) -> Direction | Ask | None:
    """For at most one number. Without any, a pronoun stands for the one that is missing."""
    found = _in_english(text)
    if found is None and NUMBER in text and not both_ways(text):
        # "The suspect has X. How many calls did he make?"
        behind = re.split(r"[.?!]\s+", text[text.index(NUMBER):], maxsplit=1)[1:]
        return _in_english(behind[0]) if behind else None
    return found


def _in_english(text: str) -> Direction | Ask | None:
    text = _NOT_THIS.sub(" ; ", text)
    if _BOTH_WAYS.search(text) or (_IN_WORD.search(text) and _OUT_WORD.search(text)):
        return None
    ins, outs = _ONE[NUMBER if NUMBER in text else next(who for who in _ONE if who != NUMBER)]
    into = _IN_WORD.search(text) or any(p.search(text) for p in ins)
    out = _OUT_WORD.search(text) or any(p.search(text) for p in outs)
    if into and out:
        return ASK
    return Direction.INCOMING if into else Direction.OUTGOING if out else None


_PAIRS = [(_re(pattern), caller) for pattern, caller in (
    (rf"§\s+(?:(?:was|were|been|being|get|got)\s+)*(?:{_CALL}\w*|rung|contacted)\s+by\s+§", 1),
    (r"by\s+§\s+from\s+§|\bto\s+§\s+from\s+§|§\s+(?:receive|get|got|answer)\w*[^§]*\bfrom\s+§", 1),
    (r"\bfrom\s+§\s+to\s+§|\bby\s+§\s+to\s+§|§\s+(?:sen[dt]|ma[kd]e|place)\w*[^§]*\bto\s+§", 0),
    (rf"§\s+(?:ever\s+|often\s+|also\s+)?(?:{_CALL}\w*|rang)\s+(?:up\s+)?§", 0),
)]
_WORDS_OF_ONE = [(_re(rf"(?:{_WHERE_IN})\s+(?:\w+\s+)?(?:of|to|for)\s+§"), 1),
                 (_re(rf"(?:{_WHERE_OUT})\s+(?:\w+\s+)?(?:of|from|by|for)\s+§"), 0)]


def caller_in_english(text: str) -> int | Ask | None:
    text = _NOT_THIS.sub(" ; ", text)
    if _BOTH_WAYS.search(text):
        return None
    found = next((who for pattern, who in _PAIRS if pattern.search(text)), None)
    if found is not None:
        return found
    named = next((who for pattern, who in _WORDS_OF_ONE if pattern.search(text)), None)
    # "Outgoing calls from X and Y": not the calls from X to Y.
    return ASK if named is not None and _LISTED.search(text) else named


# ----- both ---------------------------------------------------------------------------


def both_ways(text: str) -> bool:
    return _BOTH_WAYS.search(text) is not None or (
        _IN_WORD.search(text) is not None and _OUT_WORD.search(text) is not None)


def without_both_ways(text: str) -> str:
    """"Made or received" names no direction: nothing about it is left open."""
    return _BOTH_WAYS.sub(" ; ", text)


def read(text: str, without_dates: str) -> Direction | int | Ask | None:
    """A direction for at most one number, and for two the position of the caller.

    ``text`` is the question as written. In ``without_dates`` every date is ``;`` and the
    words for "from", "until", "after" and "before" are signs (see ``reading``).
    """
    count = text.count(NUMBER)
    if count > 2:
        return None
    if count == 2:
        if _tamil_endings(without_dates):
            return caller_of_two(without_dates)
        found = caller_in_english(text)
        return found if found is not None or _BOTH_WAYS.search(text) else caller_of_two(without_dates)
    english, tamil = in_english(text), of_one_number(without_dates) if count else None
    if english is None or tamil is None:
        return english if tamil is None else tamil
    return tamil if english == tamil else ASK


def _tamil_endings(text: str) -> bool:
    return not {"FROM", "BY", "TO", "WITH", "BOTH"}.isdisjoint(_endings(_only_calls(text)))
