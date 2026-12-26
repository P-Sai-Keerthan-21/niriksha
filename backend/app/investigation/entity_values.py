"""Turns an observed value into the one form used for matching.

The observed text is always stored beside the result. Matching on PERSON is
weak: different people share names, so such a link is only a lead.
"""

from __future__ import annotations

import ipaddress
import re
import unicodedata
from uuid import UUID, uuid5

from app.investigation.models import EntityType

# Fixed forever: changing it would give existing entities new ids.
_ENTITY_NAMESPACE = UUID("6f1c2a54-6b0e-4c55-9a53-0d6a5d1f7f10")


class InvalidEntityValue(ValueError):
    """The value cannot be this kind of entity. The message never repeats the value."""


def entity_id(entity_type: EntityType, normalized_value: str) -> UUID:
    return uuid5(_ENTITY_NAMESPACE, f"{entity_type}:{normalized_value}")


def normalize(entity_type: EntityType, observed: str) -> str:
    text = unicodedata.normalize("NFKC", observed).strip()
    # Tamil and other Unicode digits become 0-9.
    text = "".join(
        str(unicodedata.decimal(c)) if unicodedata.category(c) == "Nd" else c for c in text
    )
    result = _NORMALIZERS[entity_type](text)
    if not result or len(result) > 500:
        raise InvalidEntityValue(f"not a valid {entity_type} value")
    return result


def _phone(text: str) -> str:
    if not re.fullmatch(r"\+?[\d\s().-]+", text):
        return ""
    digits = re.sub(r"\D", "", text)
    national = re.fullmatch(r"(?:0091|91|0)?([6-9]\d{9})", digits)
    if national and not (text.startswith("+") and not digits.startswith("91")):
        return "+91" + national.group(1)
    if not 3 <= len(digits) <= 15:
        return ""
    return ("+" if text.startswith("+") else "") + digits


def _email(text: str) -> str:
    text = text.lower()
    return text if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text) else ""


def _ip_address(text: str) -> str:
    try:
        return str(ipaddress.ip_address(text))
    except ValueError:
        return ""


def _domain(text: str) -> str:
    text = text.lower().rstrip(".")
    return text if re.fullmatch(r"([^\s./@:]{1,63}\.)+[^\s./@:]{2,63}", text) else ""


def _identifier(text: str) -> str:
    """Account numbers, IMEI and similar: letters and digits only."""
    text = re.sub(r"[\s-]", "", text).upper()
    return text if re.fullmatch(r"[A-Z0-9]{4,64}", text) else ""


def _person(text: str) -> str:
    return " ".join(text.casefold().split())


_NORMALIZERS = {
    EntityType.PERSON: _person,
    EntityType.PHONE: _phone,
    EntityType.EMAIL: _email,
    EntityType.IP_ADDRESS: _ip_address,
    EntityType.BANK_ACCOUNT: _identifier,
    EntityType.DEVICE: _identifier,
    EntityType.DOMAIN: _domain,
}
