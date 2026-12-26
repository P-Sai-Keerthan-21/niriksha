"""Legal provisions, only when an officer asks for them (FR-10.1, FR-10.2).

A fixed list, never a model: a model may invent sections. The list was written from
general knowledge and NOT checked by a lawyer, so each entry is advisory and marked as
not reviewed until the Legal Cell confirms it. A provision is only named together with
facts of the case, and those facts are leads, not proof.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from app.investigation.analysis_models import (
    CaseSummary,
    LeadType,
    Reference,
)
from app.investigation.query_models import _Model

ADVISORY_EN = ("Advisory only. The Legal Cell must verify every provision before it is used. The "
               "facts named here are leads and do not prove an offence.")
ADVISORY_TA = ("இது ஆலோசனை மட்டுமே. பயன்படுத்தும் முன் ஒவ்வொரு பிரிவையும் சட்டப் பிரிவு சரிபார்க்க "
               "வேண்டும். இங்கு உள்ள தகவல்கள் குற்றத்தை நிரூபிக்கவில்லை.")
# The new codes apply to offences from this day on.
_NEW_CODES = date(2024, 7, 1)

_MONEY = (LeadType.RAPID_CREDIT_DEBIT, LeadType.ROUND_AMOUNTS, LeadType.CALL_NEAR_PAYMENT)
_CONTACT = (LeadType.CALL_NEAR_PAYMENT, LeadType.CALL_FORWARDING)


@dataclass(frozen=True)
class _Provision:
    act: str
    section: str
    heading: str
    summary: str
    leads: tuple[LeadType, ...] = ()
    steps: tuple[str, ...] = ()
    files: bool = False  # follows from having electronic records at all
    era: str = "ANY"  # NEW or OLD: which side of _NEW_CODES the incident lies on


_PROVISIONS = (
    _Provision("Bharatiya Nyaya Sanhita, 2023", "318", "Cheating",
               "Deceiving a person so that they hand over property or act to their harm.",
               leads=_MONEY, era="NEW"),
    _Provision("Indian Penal Code, 1860", "415, 420", "Cheating",
               "Deceiving a person so that they hand over property or act to their harm.",
               leads=_MONEY, era="OLD"),
    _Provision("Bharatiya Nyaya Sanhita, 2023", "319", "Cheating by personation",
               "Cheating while pretending to be someone else.", leads=_CONTACT, era="NEW"),
    _Provision("Indian Penal Code, 1860", "416, 419", "Cheating by personation",
               "Cheating while pretending to be someone else.", leads=_CONTACT, era="OLD"),
    _Provision("Information Technology Act, 2000", "66C", "Identity theft",
               "Dishonest use of another person's password, signature or other unique "
               "identification.", leads=_CONTACT),
    _Provision("Information Technology Act, 2000", "66D",
               "Cheating by personation using a computer resource",
               "Cheating by personation by means of a communication device or computer.",
               leads=_CONTACT),
    _Provision("Telecom Commercial Communications Customer Preference Regulations, 2018 (TRAI)",
               "whole regulation", "Unsolicited commercial communication",
               "Rules for commercial calls and messages, and for complaints about senders that are "
               "not registered. Whether the calls of this case were commercial has to be checked.",
               leads=(LeadType.ACTIVITY_SPIKE,)),
    _Provision("Prevention of Money Laundering Act, 2002", "3, 4", "Money laundering",
               "Taking part in dealing with the proceeds of a scheduled offence. Whether an offence "
               "is scheduled has to be checked.", leads=(LeadType.RAPID_CREDIT_DEBIT,)),
    _Provision("Bharatiya Nagarik Suraksha Sanhita, 2023", "94", "Production of documents",
               "Order to produce a document or electronic record needed for an investigation.",
               steps=("REQUEST_SUBSCRIBER_DETAILS", "REQUEST_CALL_RECORDS",
                      "TRACE_RECIPIENT_ACCOUNT", "IDENTIFY_IP_USER"), era="NEW"),
    _Provision("Code of Criminal Procedure, 1973", "91", "Production of documents",
               "Order to produce a document needed for an investigation.",
               steps=("REQUEST_SUBSCRIBER_DETAILS", "REQUEST_CALL_RECORDS",
                      "TRACE_RECIPIENT_ACCOUNT", "IDENTIFY_IP_USER"), era="OLD"),
    _Provision("Bharatiya Nagarik Suraksha Sanhita, 2023", "106", "Seizure of property",
               "Power of a police officer to seize property under suspicion of an offence. Whether "
               "it covers a bank account in this case has to be checked.",
               leads=(LeadType.RAPID_CREDIT_DEBIT,), era="NEW"),
    _Provision("Code of Criminal Procedure, 1973", "102", "Seizure of property",
               "Power of a police officer to seize property under suspicion of an offence. Whether "
               "it covers a bank account in this case has to be checked.",
               leads=(LeadType.RAPID_CREDIT_DEBIT,), era="OLD"),
    _Provision("Bharatiya Sakshya Adhiniyam, 2023", "63", "Electronic records as evidence",
               "Conditions, including a certificate, under which an electronic record is admitted.",
               files=True, era="NEW"),
    _Provision("Indian Evidence Act, 1872", "65B", "Electronic records as evidence",
               "Conditions, including a certificate, under which an electronic record is admitted.",
               files=True, era="OLD"),
)


class LegalFact(_Model):
    text_en: str
    text_ta: str
    records: list[Reference]


class LegalSuggestion(_Model):
    act: str
    section: str
    heading: str
    summary: str
    reviewed: bool = False  # by the Legal Cell
    facts: list[LegalFact]


class LegalAnswer(_Model):
    advisory_en: str = ADVISORY_EN
    advisory_ta: str = ADVISORY_TA
    suggestions: list[LegalSuggestion]


def suggest(incident: date, summary: CaseSummary) -> LegalAnswer:
    era = "NEW" if incident >= _NEW_CODES else "OLD"
    suggestions = []
    for provision in _PROVISIONS:
        if provision.era not in ("ANY", era):
            continue
        facts = [LegalFact(text_en=x.text_en, text_ta=x.text_ta, records=x.records)
                 for x in summary.leads if x.type in provision.leads]
        facts += [LegalFact(text_en=x.text_en, text_ta=x.text_ta, records=x.records)
                  for x in summary.next_steps if x.code in provision.steps]
        imported = sum(file.rows_imported > 0 for file in summary.files)
        if provision.files and imported:
            facts.append(LegalFact(
                text_en=f"This case uses electronic records from {imported} files.",
                text_ta=f"இந்த வழக்கு {imported} கோப்புகளின் மின்னணுப் பதிவுகளைப் பயன்படுத்துகிறது.",
                records=[]))
        if facts:
            suggestions.append(LegalSuggestion(
                act=provision.act, section=provision.section, heading=provision.heading,
                summary=provision.summary, facts=facts[:5]))
    return LegalAnswer(suggestions=suggestions)
