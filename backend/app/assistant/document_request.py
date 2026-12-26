"""What a request such as "generate notice to Airtel" already says (FR-12.1).

The form opens filled in. The officer checks it and starts the document; nothing is
written, let alone sent, by asking.
"""

from __future__ import annotations

import re
from datetime import date

from app.assistant.follow_up import Language, language_asked, language_of
from app.assistant.reading import Covered, plain, read
from app.investigation.query_models import _Model

# How people name them, and the company a letter goes to. The officer adds the address.
_TELECOM = (
    (r"airtel|ஏர்டெல்", "Bharti Airtel Limited"),
    (r"jio|ஜியோ", "Reliance Jio Infocomm Limited"),
    (r"vodafone|idea|\bvi\b|வோடபோன்", "Vodafone Idea Limited"),
    (r"bsnl|பிஎஸ்என்எல்", "Bharat Sanchar Nigam Limited"),
)
_BANKS = (
    (r"\bsbi\b|state bank", "State Bank of India"), (r"hdfc", "HDFC Bank Limited"),
    (r"icici", "ICICI Bank Limited"), (r"axis bank", "Axis Bank Limited"),
    (r"\biob\b|indian overseas", "Indian Overseas Bank"), (r"indian bank", "Indian Bank"),
    (r"canara", "Canara Bank"), (r"\bpnb\b|punjab national", "Punjab National Bank"),
    (r"kotak", "Kotak Mahindra Bank Limited"), (r"karur vysya|\bkvb\b", "Karur Vysya Bank"),
    (r"city union|\bcub\b", "City Union Bank"), (r"bank of baroda", "Bank of Baroda"),
)


class DocumentRequest(_Model):
    template: str | None
    language: Language
    fields: dict[str, str]


def read_request(question: str, today: date, covered: Covered) -> DocumentRequest:
    text = plain(question).lower()
    fields: dict[str, str] = {}
    operator = next((name for words, name in _TELECOM if re.search(words, text)), None)
    bank = next((name for words, name in _BANKS if re.search(words, text)), None)
    accounts = re.findall(r"(?:account|a/c|கணக்கு)\D{0,12}(\d{9,18})(?!\d)", text)
    if re.search(r"e-?mail|மின்னஞ்சல்", text):
        template: str | None = "EMAIL_DRAFT"
    elif re.search(r"\breport\b|அறிக்கை", text) and not (operator or bank):
        template = "CASE_REPORT"
    elif operator or re.search(r"telecom|operator|தொலைத்தொடர்பு", text):
        template = "LETTER_TELECOM"
    elif bank or accounts or re.search(r"\bbank\b|வங்கி", text):
        template = "LETTER_BANK"
    else:
        template = None
    if operator or bank:
        fields["recipient"] = f"The Nodal Officer\n{operator or bank}"
    for account in accounts:
        text = text.replace(account, " ")
    seen = read(text, today, covered)
    if seen.numbers and template != "LETTER_BANK":
        fields["numbers"] = "\n".join(dict.fromkeys(seen.numbers))
    if accounts:
        fields["accounts"] = "\n".join(dict.fromkeys(accounts))
    if isinstance(seen.days, tuple) and all(seen.days):
        fields["period"] = f"{seen.days[0]} to {seen.days[1]}"
    if template in ("CASE_REPORT", None):
        fields = {}
    elif template == "EMAIL_DRAFT":
        fields = {k: v for k, v in fields.items() if k == "recipient"}
    return DocumentRequest(
        template=template, language=language_asked(question) or language_of(question), fields=fields)
