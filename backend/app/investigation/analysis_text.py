"""Sentences for leads and next steps, in English and Tamil, from the same values.

Written so that they report and never judge. The Tamil is machine-written and still
needs review by a Tamil speaker (docs/planning/QUESTIONS_FOR_KEERTHAN.md).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any

from app.investigation.analysis_models import LeadType, Rules
from app.investigation.query_models import IST, Limitation

LEADS_ONLY = Limitation(
    code="LEADS_ONLY",
    text="These are leads to verify. They follow from fixed rules and do not show an offence.")
DAY_ONLY = Limitation(
    code="PAYMENT_TIME_MISSING",
    text="Some payments have a date but no clock time. They stand at the start of the day and "
         "cannot be compared with calls.")
TEXT_MATCH = Limitation(
    code="PAYMENTS_BY_TEXT",
    text="Payments were found because their text contains the number. Check that it is meant.")
SHARED_ADDRESS = Limitation(
    code="IP_SHARED_BY_OPERATOR",
    text="An operator may give one public IP address to many customers at once. Port and exact "
         "time are needed to identify one.")
NAME_MATCH = Limitation(
    code="NAMES_NOT_UNIQUE", text="Different people can have the same name.")

_LEADS: dict[LeadType, tuple[str, str]] = {
    LeadType.NIGHT_ACTIVITY: (
        "{subject} has {night_calls} of {calls} calls between {night_from} and {night_to}.",
        "{subject}: மொத்தம் {calls} அழைப்புகளில் {night_calls} அழைப்புகள் {night_from} முதல் "
        "{night_to} வரை."),
    LeadType.ACTIVITY_SPIKE: (
        "{subject} has {calls} calls on {day}. The average of its {other_days} other active days "
        "is {average}.",
        "{subject}: {day} அன்று {calls} அழைப்புகள். மற்ற {other_days} நாட்களின் சராசரி {average}."),
    LeadType.CALL_FORWARDING: (
        "{times} times, a call to {subject} was followed within {seconds} seconds by a call from "
        "it to {target}. This can happen when calls are forwarded.",
        "{subject} எண்ணுக்கு வந்த அழைப்பைத் தொடர்ந்து {seconds} வினாடிகளுக்குள் {target} எண்ணுக்கு "
        "{times} முறை அழைப்பு சென்றது. அழைப்பு திருப்பிவிடப்பட்டால் இப்படி நிகழலாம்."),
    LeadType.RAPID_CREDIT_DEBIT: (
        "Account {subject} received {credit} on {at}, and {debit} left it {within} in {debits} "
        "payments.",
        "கணக்கு {subject}: {at} அன்று {credit} வரவு, அதன் பின் {within_ta} {debits} "
        "பரிவர்த்தனைகளில் {debit} பற்று."),
    LeadType.ROUND_AMOUNTS: (
        "Account {subject} has {payments} payments in round amounts, together {total}.",
        "கணக்கு {subject}: முழுத் தொகைகளில் {payments} பரிவர்த்தனைகள், மொத்தம் {total}."),
    LeadType.CALL_NEAR_PAYMENT: (
        "{calls} calls lie within {minutes} minutes of the payment of {amount} on {at} "
        "(account {subject}).",
        "{at} அன்று நடந்த {amount} பரிவர்த்தனைக்கு (கணக்கு {subject}) {minutes} நிமிடங்களுக்குள் "
        "{calls} அழைப்புகள் உள்ளன."),
    LeadType.SHARED_IP: (
        "{people} numbers used the public IP address {subject}, in {sessions} sessions.",
        "{subject} என்ற பொது IP முகவரியை {people} எண்கள் {sessions} அமர்வுகளில் பயன்படுத்தின."),
}
_STEPS: dict[str, tuple[str, str]] = {
    "REQUEST_SUBSCRIBER_DETAILS": (
        "Request the subscriber details (CAF) of {subject}: it takes part in {calls} calls, and no "
        "form for it is imported.",
        "{subject} எண்ணின் சந்தாதாரர் விவரங்களை (CAF) கோரவும்: இது {calls} அழைப்புகளில் உள்ளது, "
        "ஆனால் அதன் படிவம் இறக்குமதி செய்யப்படவில்லை."),
    "REQUEST_CALL_RECORDS": (
        "Request the call records of {subject}: it takes part in {calls} calls, but no imported "
        "file is about it.",
        "{subject} எண்ணின் அழைப்புப் பதிவுகளைக் கோரவும்: இது {calls} அழைப்புகளில் உள்ளது, ஆனால் "
        "அதற்கான கோப்பு இறக்குமதி செய்யப்படவில்லை."),
    "TRACE_RECIPIENT_ACCOUNT": (
        "Request the statement of account {subject}: it received {amount} in {payments} payments.",
        "கணக்கு {subject} இன் அறிக்கையைக் கோரவும்: இது {payments} பரிவர்த்தனைகளில் {amount} "
        "பெற்றுள்ளது."),
    "VERIFY_ADDRESS": (
        "Verify on site the address in the subscriber form of {subject}.",
        "{subject} எண்ணின் சந்தாதாரர் படிவத்தில் உள்ள முகவரியை நேரில் சரிபார்க்கவும்."),
    "IDENTIFY_IP_USER": (
        "Ask the operator who used the public IP address {subject}: it stands in {sessions} "
        "sessions without a subscriber.",
        "{subject} என்ற பொது IP முகவரியைப் பயன்படுத்தியவர் யார் என ஆபரேட்டரிடம் கேட்கவும்: "
        "சந்தாதாரர் விவரமின்றி {sessions} அமர்வுகளில் உள்ளது."),
    "COMPARE_WITH_CASE": (
        "Compare with case {case}: {subject} stands in both cases.",
        "வழக்கு {case} உடன் ஒப்பிடவும்: {subject} இரண்டு வழக்குகளிலும் உள்ளது."),
    "IMPORT_FILE": (
        "Import {subject}: the file is in the evidence folder but its records are not searched yet.",
        "{subject} கோப்பை இறக்குமதி செய்யவும்: அதன் பதிவுகள் இன்னும் தேடப்படவில்லை."),
}


def rupees(paise: int) -> str:
    """Indian grouping: 1,23,456.78."""
    whole, rest = divmod(abs(paise), 100)
    text = str(whole)
    head, tail = text[:-3], text[-3:]
    while head:
        head, tail = head[:-2], f"{head[-2:]},{tail}"
    return f"{'-' if paise < 0 else ''}Rs {tail}.{rest:02}"


def moment(value: str | datetime, with_time: bool = True) -> str:
    at = (datetime.fromisoformat(value) if isinstance(value, str) else value).astimezone(IST)
    return at.strftime("%Y-%m-%d %H:%M:%S IST" if with_time else "%Y-%m-%d")


def lead(kind: LeadType, subject: str, facts: Mapping[str, Any], rules: Rules) -> tuple[str, str]:
    words: dict[str, Any] = {**facts, "subject": subject}
    if kind is LeadType.NIGHT_ACTIVITY:
        words |= {"night_from": f"{rules.night_from:%H:%M}", "night_to": f"{rules.night_to:%H:%M}"}
    elif kind is LeadType.ACTIVITY_SPIKE:
        words["day"] = date.fromisoformat(facts["day"]).isoformat()
    elif kind is LeadType.RAPID_CREDIT_DEBIT:
        same_day = facts["same_day_only"]
        words |= {
            "credit": rupees(facts["credit_paise"]), "debit": rupees(facts["debit_paise"]),
            "at": moment(facts["at"], not same_day),
            "within": "on the same day" if same_day else f"within {facts['minutes']} minutes",
            "within_ta": "அதே நாளில்" if same_day else f"{facts['minutes']} நிமிடங்களுக்குள்"}
    elif kind is LeadType.ROUND_AMOUNTS:
        words["total"] = rupees(facts["total_paise"])
    elif kind is LeadType.CALL_NEAR_PAYMENT:
        words |= {"amount": rupees(facts["debit_paise"] or facts["credit_paise"] or 0),
                  "at": moment(facts["at"])}
    elif kind is LeadType.SHARED_IP:
        words["people"] = len(facts["subscribers"])
    english, tamil = _LEADS[kind]
    return re.sub(r"\b1 (call|payment|session)s\b", r"1 \1", english.format(**words)), tamil.format(**words)


def step(code: str, **words: object) -> tuple[str, str]:
    english, tamil = _STEPS[code]
    return english.format(**words), tamil.format(**words)
