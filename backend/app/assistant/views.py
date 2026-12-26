"""Requests that a screen of the program answers. Recognised by code, never by the model.

The assistant searches call records. For next steps, leads, documents and the like it
opens the screen that already calculates them, with their sources. Legal provisions are
only shown because the officer asked for them here (FR-10.1). The Tamil words need
review by a Tamil speaker.
"""

from __future__ import annotations

import re
import unicodedata
from enum import StrEnum


class View(StrEnum):
    NEXT_STEPS = "NEXT_STEPS"
    SUMMARY = "SUMMARY"
    LEGAL = "LEGAL"
    DOCUMENTS = "DOCUMENTS"
    LEADS = "LEADS"
    LINKS = "LINKS"
    TIMELINE = "TIMELINE"
    PAYMENTS = "PAYMENTS"
    NUMBER = "NUMBER"


def _words(pattern: str) -> re.Pattern[str]:
    return re.compile(unicodedata.normalize("NFKC", pattern), re.IGNORECASE)


_VIEWS = (
    (View.LEGAL, _words(
        r"\b(?:which|what|suggest|applicable|relevant|legal)\b.*\b(?:sections?|provisions?|acts?|"
        r"laws?)\b|\b(?:bns|bnss|bsa|ipc|crpc|pmla|it act)\b|சட்டப்?\s*பிரிவு|"
        r"\bsatta\s+pirivu")),
    (View.DOCUMENTS, _words(
        r"\b(?:write|draft|create|generate|prepare|make)\b.*\b(?:letters?|e-?mails?|reports?|"
        r"documents?|notices?)\b|\b(?:letter|notice|e-?mail)\s+to\b|"
        r"(?:கடித|அறிக்கை|மின்னஞ்சல்|நோட்டீ).*(?:தயார|உருவாக்|எழுது|வேண்டும்)")),
    (View.NEXT_STEPS, _words(
        r"\bnext\s+steps?\b|\bwhat(?:'s|\s+is)?\s+next\b|\bwhat\s+(?:should|can|do)\s+(?:i|we)\s+do\s+(?:next|now)\b|"
        r"\bhow\s+(?:should|do)\s+(?:i|we)\s+(?:proceed|continue)\b|அடுத்த\s+(?:படி|நடவடிக்கை)|"
        r"\badutha\s+(?:step|padi)|\badutha\s+enna\b")),
    (View.SUMMARY, _words(
        r"\bcase\s+summary\b|\bsummar(?:y|i[sz]e)\b.*\b(?:case|evidence|findings)\b|வழக்\S*\s*சுருக்க")),
    (View.LEADS, _words(
        r"\b(?:suspicious|unusual|anomal\w+|red\s+flags?|leads?)\b|சந்தேக")),
    (View.LINKS, _words(
        r"\b(?:other|another|previous|linked|related)\s+cases?\b|(?:வேறு|மற்ற|பிற)\s+வழக்கு")),
    (View.TIMELINE, _words(r"\btime\s?line\b|\bsequence\s+of\s+events\b|காலவரிசை")),
)
# What call records cannot answer, but another screen can.
AFTER_REFUSAL = {
    "BANK_DATA": View.PAYMENTS, "SUBSCRIBER_DETAILS": View.NUMBER, "INTERNET_DATA": View.NUMBER,
    "OTHER_CASE": View.LINKS, "LEGAL": View.LEGAL, "DOCUMENT": View.DOCUMENTS,
}


def view_for(question: str) -> View | None:
    text = unicodedata.normalize("NFKC", question)
    # With a number it is a search, or needs one: "suspicious calls of 90000 00001".
    if len(re.sub(r"\D", "", text)) >= 10:
        return next((view for view, words in _VIEWS[:2] if words.search(text)), None)
    return next((view for view, words in _VIEWS if words.search(text)), None)
