"""Fixed texts of the assistant. The model never writes to the officer.

English only: Tamil texts have to be written or reviewed by a Tamil speaker first.
"""

from __future__ import annotations

from app.investigation.answer_models import Reason

_ELSEWHERE = "You can also use the search forms, which work without the NIRIKSHA AI Engine."
_TEXTS = {
    # needs input
    "NUMBER_MISSING": "Which telephone number do you mean? Please write it in the question.",
    "PERIOD_UNCLEAR": "Which days do you mean? Please write the dates.",
    "HOURS_UNCLEAR": "Which hours do you mean? Please write them with am or pm, for example "
                     "10 pm to 5 am.",
    "DIRECTION_UNCLEAR": "Who called whom? Please ask again with the number, for example: incoming "
                         "calls of the number, outgoing calls of the number, or calls from one "
                         "number to another. Nothing was searched.",
    "UNSUPPORTED_CONDITION": "The question has a condition that cannot be searched, such as a "
                             "minimum duration, a tower, an exception or a comparison. Please ask "
                             "without it, one search at a time. Nothing was searched.",
    "RECORDS_NOT_SELECTED": "Select the records first, then ask for their original lines.",
    "WHICH_NUMBER": "The last search was about two numbers. Please write both numbers.",
    "TOO_MANY_NUMBERS": "Please ask about at most two telephone numbers at a time.",
    # refused: says what kind of evidence is missing, never that something did not happen
    "SUBSCRIBER_DETAILS": "Call records do not contain the names or addresses of subscribers. "
                          "The page of a number shows imported subscriber forms.",
    "BANK_DATA": "Call records do not contain bank transactions. "
                 "The Payments page searches imported statements.",
    "INTERNET_DATA": "Call records do not contain IP addresses or internet use. "
                     "The page of a number shows imported internet sessions.",
    "CALL_CONTENT": "Call records show when a call took place, not what was said.",
    "OTHER_CASE": "The NIRIKSHA AI Engine only searches the case that is open. The Links page "
                  "shows matches with your other cases.",
    "GUILT_OR_INTENT": "Call records do not show guilt, intent or who was speaking. "
                       "That is for the investigator to judge.",
    "LEGAL": "The NIRIKSHA AI Engine does not answer legal questions. The Legal page lists "
             "provisions for the Legal Cell to check.",
    "DOCUMENT": "The NIRIKSHA AI Engine does not write documents. Use the Documents page.",
    "OUT_OF_SCOPE": "The NIRIKSHA AI Engine can only answer questions about the imported call records.",
    # nothing found: says what was looked at, never that something did not happen (FR-7.4)
    "NOTHING_PAYMENTS": "No such payment was found in the bank statements imported in this case. If "
                        "a statement is missing, import it first.",
    "NOTHING_SUBSCRIBER": "No subscriber form for this number is imported in this case.",
    "NOTHING_SESSIONS": "No such session was found in the internet records imported in this case. If "
                        "a file is missing, import it first.",
    "NOTHING_NEXT_STEPS": "The imported records show no gap or lead that leads to a next step.",
    "NOTHING_SUMMARY": "Nothing is imported in this case yet.",
    "NOTHING_LEADS": "The rules found nothing in the imported records. This does not prove that "
                     "there is nothing.",
    "NOTHING_LINKS": "No value of this case was found in your other cases.",
    "NOTHING_LEGAL": "No provision on the list fits the facts found so far.",
    "NOTHING_EARLIER": "No earlier question in this case fits.",
    # not understood
    "UNSUPPORTED_CHARACTERS": "The question contains characters that are not supported.",
    "QUESTION_TOO_LONG": "The question is too long. Please shorten it.",
}
_NOT_UNDERSTOOD = "The question was not understood reliably, so nothing was searched."
_NOTICES = {
    "SYSTEM_COUNT": "Counted by the system; not checked again against the evidence lines.",
    "LIST_SHORTENED": "The checked statements cover only the first results. The table has more.",
}


def reason(code: str) -> Reason:
    return Reason(code=code, text=_TEXTS.get(code) or f"{_NOT_UNDERSTOOD} {_ELSEWHERE}")


def ocr_notice(confidence: float) -> Reason:
    return Reason(code="FROM_OCR", text=(
        "The source is a processed extract (OCR) of a scanned page. Lowest confidence of a page: "
        f"{confidence:g}%. Compare with the original."))


def notice(code: str) -> Reason:
    return Reason(code=code, text=_NOTICES[code])
