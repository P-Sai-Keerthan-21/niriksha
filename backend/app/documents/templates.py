"""The built-in documents, and which values every document can use.

Wording and layout are our proposal, not an official format of any office. An officer
can supply their own template instead (FR-12.2). No legal provision is named here,
because the program may only suggest one when asked (FR-10.1): the officer types it.
The Tamil is machine-written and still needs review by a Tamil speaker.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

Language = Literal["en", "ta"]
DISCLAIMER = "This document is a processed extract. Original files are preserved unaltered."


class Kind(StrEnum):
    REPORT = "REPORT"
    LETTER = "LETTER"
    EMAIL = "EMAIL"


@dataclass(frozen=True)
class Field:
    key: str
    en: str
    ta: str
    multiline: bool = False


@dataclass(frozen=True)
class Heading:
    text: str
    level: int = 1


@dataclass(frozen=True)
class Text:
    text: str


@dataclass(frozen=True)
class Table:
    rows: tuple[tuple[str, ...], ...]  # the first is the header
    widths: tuple[int, ...] = ()  # relative


Block = Heading | Text | Table

# Filled from the case, so nobody has to type them.
AUTOMATIC = ("crime_number", "incident_date", "station", "district", "officer", "created_at",
             "today")
_COMMON = {
    "recipient": Field("recipient", "To (name and address)", "பெறுநர் (பெயர், முகவரி)", True),
    "numbers": Field("numbers", "Mobile numbers", "கைபேசி எண்கள்", True),
    "accounts": Field("accounts", "Account numbers", "கணக்கு எண்கள்", True),
    "period": Field("period", "Period", "காலம்"),
    "records": Field("records", "Records requested", "கோரப்படும் பதிவுகள்", True),
    "legal_basis": Field("legal_basis", "Legal basis (typed by the officer)",
                         "சட்ட அடிப்படை (அதிகாரி எழுத வேண்டும்)", True),
    "reply_by": Field("reply_by", "Reply needed by", "பதில் தேவைப்படும் தேதி"),
    "subject": Field("subject", "Subject", "பொருள்"),
    "message": Field("message", "Message", "செய்தி", True),
    "designation": Field("designation", "Officer's designation", "அதிகாரியின் பதவி"),
}


@dataclass(frozen=True)
class Template:
    key: str
    kind: Kind
    en: str
    ta: str
    fields: tuple[Field, ...]
    body: dict[Language, tuple[Block, ...]]

    def name(self, language: Language) -> str:
        return self.ta if language == "ta" else self.en


def _fields(*keys: str) -> tuple[Field, ...]:
    return tuple(_COMMON[key] for key in keys)


def _letter(records_en: str, records_ta: str, subject: str) -> dict[Language, tuple[Block, ...]]:
    return {
        "en": (
            Text("{{today}}"), Text("To\n{{recipient}}"),
            Text("Subject: Request for records in crime number {{crime_number}}"),
            Text("Station: {{station}}, {{district}}. Date of incident: {{incident_date}}."),
            Text(f"For the investigation of this case, please provide the following for the "
                 f"{records_en}:"),
            Text(f"{{{{{subject}}}}}"), Text("Records requested: {{records}}"),
            Text("Period: {{period}}"), Text("Legal basis: {{legal_basis}}"),
            Text("Please send the records in their original electronic form, with the certificate "
                 "that the law requires for electronic records, by {{reply_by}}."),
            Text("{{officer}}\n{{designation}}\n{{station}}, {{district}}")),
        "ta": (
            Text("{{today}}"), Text("பெறுநர்\n{{recipient}}"),
            Text("பொருள்: குற்ற எண் {{crime_number}} தொடர்பான பதிவுகள் கோருதல்"),
            Text("காவல் நிலையம்: {{station}}, {{district}}. சம்பவ தேதி: {{incident_date}}."),
            Text(f"இந்த வழக்கின் புலனாய்வுக்காக, கீழ்க்கண்ட {records_ta} தொடர்பான விவரங்களை "
                 "வழங்குமாறு கேட்டுக்கொள்கிறோம்:"),
            Text(f"{{{{{subject}}}}}"), Text("கோரப்படும் பதிவுகள்: {{records}}"),
            Text("காலம்: {{period}}"), Text("சட்ட அடிப்படை: {{legal_basis}}"),
            Text("பதிவுகளை அவற்றின் மூல மின்னணு வடிவில், மின்னணுப் பதிவுகளுக்குச் சட்டம் கோரும் "
                 "சான்றிதழுடன், {{reply_by}} தேதிக்குள் அனுப்பவும்."),
            Text("{{officer}}\n{{designation}}\n{{station}}, {{district}}")),
    }


TEMPLATES: dict[str, Template] = {template.key: template for template in (
    # The body of the report is built from the case summary: see ``report.py``.
    Template("CASE_REPORT", Kind.REPORT, "Case report", "வழக்கு அறிக்கை", (), {"en": (), "ta": ()}),
    Template("LETTER_TELECOM", Kind.LETTER, "Letter to a telecom operator",
             "தொலைத்தொடர்பு நிறுவனத்துக்குக் கடிதம்",
             _fields("recipient", "numbers", "records", "period", "legal_basis", "reply_by",
                     "designation"), _letter("mobile numbers", "கைபேசி எண்கள்", "numbers")),
    Template("LETTER_BANK", Kind.LETTER, "Letter to a bank", "வங்கிக்குக் கடிதம்",
             _fields("recipient", "accounts", "records", "period", "legal_basis", "reply_by",
                     "designation"), _letter("bank accounts", "வங்கிக் கணக்குகள்", "accounts")),
    Template("EMAIL_DRAFT", Kind.EMAIL, "Email draft", "மின்னஞ்சல் வரைவு",
             _fields("recipient", "subject", "message", "designation"), {
                 "en": (Text("To: {{recipient}}"),
                        Text("Subject: {{subject}} (crime number {{crime_number}})"),
                        Text("{{message}}"),
                        Text("{{officer}}\n{{designation}}\n{{station}}, {{district}}")),
                 "ta": (Text("பெறுநர்: {{recipient}}"),
                        Text("பொருள்: {{subject}} (குற்ற எண் {{crime_number}})"),
                        Text("{{message}}"),
                        Text("{{officer}}\n{{designation}}\n{{station}}, {{district}}")),
             }),
)}
