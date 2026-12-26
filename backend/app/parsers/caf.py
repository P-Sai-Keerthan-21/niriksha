"""Subscriber details from customer application forms (FR-5.3).

Two shapes are read: a table with one subscriber in each row, and a form with a
label beside each value, which is the usual PDF. The names of columns and labels are
common wordings, not a verified operator layout. See docs/planning/EVIDENCE_IMPORT.md.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Iterator
from datetime import date
from typing import NamedTuple

from app.investigation.entity_values import InvalidEntityValue, normalize
from app.investigation.models import EntityType
from app.parsers.source_file import ImportFileError
from app.parsers.table_file import (
    Cell,
    InvalidValue,
    RejectedRow,
    TableFile,
    as_json,
    digits,
    labelled_values,
    limited,
    readings,
    simplify,
)
from app.parsers.table_source import SourceLine

# Raise this whenever the same file could give different records.
PARSER_VERSION = "CAF_1"

MAX_FORM_LINES = 2_000

_ALIASES: dict[str, tuple[str, ...]] = {
    "phone": (
        "mobile number", "mobile no", "mobile", "phone number", "phone no", "phone", "msisdn",
        "telephone number", "telephone no", "subscriber number", "subscriber no",
        "customer mobile number", "customer mobile no", "connection number", "mobile number allotted"),
    "subscriber_name": (
        "subscriber name", "customer name", "name", "name of subscriber", "name of the subscriber",
        "name of customer", "name of the customer", "applicant name", "name of applicant",
        "name of the applicant", "full name"),
    "father_or_spouse_name": (
        "father name", "fathers name", "father s name", "father husband name", "father spouse name",
        "father s husband s name", "father s spouse s name", "father s husband name",
        "name of father", "name of father husband", "name of father spouse",
        "father or spouse name", "father or husband name"),
    "spouse_name": (
        "husband name", "husband s name", "spouse name", "spouse s name", "wife name"),
    "date_of_birth": ("date of birth", "dob", "birth date"),
    "address": (
        "address", "subscriber address", "customer address", "local address", "present address",
        "current address", "residential address", "communication address", "full address"),
    "permanent_address": ("permanent address",),
    "id_type": (
        "id type", "id proof type", "type of id", "type of id proof", "poi type", "identity type",
        "proof of identity", "poi", "id proof", "identity proof", "document type"),
    "id_number": (
        "id number", "id no", "id proof number", "id proof no", "poi number", "poi no",
        "identity number", "identity proof number", "document number", "document no"),
    "alternate_phone": (
        "alternate number", "alternate no", "alternate mobile number", "alternate mobile no",
        "alternate phone", "alternate phone number", "alternate phone no",
        "alternate contact number", "alternate contact no"),
    "email": ("email", "e mail", "email id", "e mail id", "email address"),
    "sim_number": (
        "sim number", "sim no", "sim", "iccid", "iccid number", "iccid no", "sim serial number",
        "sim card number", "sim card no", "sim iccid"),
    "imei": (
        "imei", "imei number", "imei no", "imei at activation", "activation imei", "handset imei"),
    "activated_at": (
        "activation date", "date of activation", "activated on", "sim activation date", "doa",
        "activation date time"),
    "operator": (
        "operator", "operator name", "telecom operator", "service provider",
        "service provider name", "tsp", "tsp name"),
    "circle": ("circle", "circle name", "telecom circle", "service area", "licensed service area", "lsa"),
    "point_of_sale": (
        "point of sale", "pos", "pos name", "point of sale name", "retailer", "retailer name",
        "dealer name", "point of sale details", "pos details"),
}


class CafRow(NamedTuple):
    source_row: int  # of a form: the line of its first label
    phone: str
    subscriber_name: str | None
    father_or_spouse_name: str | None
    date_of_birth: date | None
    address: str | None
    id_type: str | None
    id_number: str | None
    alternate_phone: str | None
    email: str | None
    sim_number: str | None
    imei: str | None
    activated_at: date | None
    operator: str | None
    circle: str | None
    point_of_sale: str | None
    warnings: tuple[str, ...]
    source_values: str  # JSON list of the row's cells, or of all lines of the form
    source_place: str | None = None  # sheet name, or page


class _Form:
    def __init__(self, line: SourceLine) -> None:
        self.number, self.place = line.number, line.place
        self.values: dict[str, str] = {}
        self.repeated: set[str] = set()
        self.warnings: list[str] = []
        self.source: list[str] = []


class CafFile(TableFile[CafRow]):
    parser_version = PARSER_VERSION
    aliases = _ALIASES
    optional = (
        "father_or_spouse_name", "date_of_birth", "address", "id_type", "id_number",
        "alternate_phone", "email", "sim_number", "imei", "activated_at", "operator", "circle",
        "point_of_sale")
    spare = ("permanent_address", "spouse_name")
    empty_words = frozenset({"-", "--", "n/a"})  # "NA" and "NIL" could be names
    wrapped_field = "address"

    _is_form = False

    # ----- table ------------------------------------------------------------

    def _is_header(self, line: SourceLine) -> bool:
        """A line with three pairs of label and value also holds three known names."""
        for _, cells in readings(line):
            parts = [cell.strip() for cell in cells if cell.strip()]
            known = [simplify(part) in self.field_of for part in parts]
            if sum(known) >= 3 and (
                    any(part.startswith(":") or part.endswith(":") for part in parts)
                    or (all(known[::2]) and not any(known[1::2]))):
                return False
        return super()._is_header(line)

    def _missing(self, names: list[str]) -> list[str]:
        found = self._positions
        for field, other in (("address", "permanent_address"), ("father_or_spouse_name", "spouse_name")):
            if field not in found and other in found:
                found[field] = found.pop(other)
                if field == "address":
                    self.file_warnings["PERMANENT_ADDRESS_USED"] = 1
        return [field for field in ("phone", "subscriber_name") if field not in found]

    def _read_above(self, above: list[SourceLine]) -> None:
        """Only dates are read here, so a time zone does not matter."""

    # ----- form -------------------------------------------------------------

    def _without_header(self, lines: list[SourceLine], following: SourceLine | None) -> bool:
        first: SourceLine | None = None
        labels: dict[str, str] = {}  # field -> as written
        for line in lines:
            for pair in labelled_values(line, self.field_of):
                if field := self.field_of.get(simplify(pair.label)):
                    first = first or line
                    labels.setdefault(field, pair.label)
        if first is None or len(labels) < 2:
            return False
        self._is_form, self._first_field = True, next(iter(labels))
        self.header_row, self.columns = first.number, list(labels.values())
        self._sheet = first.place if first.cells is not None else None
        again = lines[lines.index(first):] + ([following] if following else [])
        self._lines = itertools.chain(again, self._lines)
        return True

    def rows(self) -> Iterator[CafRow | RejectedRow]:
        if not self._is_form:
            yield from super().rows()
            return
        seen: dict[str, int] = {}
        for form in self._forms():
            source_values = as_json([text.replace("\0", "\ufffd") for text in form.source])
            first = seen.setdefault(source_values, form.number)
            if first != form.number:
                yield RejectedRow(form.number, "DUPLICATE_ROW", None, first, source_values, form.place)
                continue
            yield self._form_row(form, source_values)
        self._finish()

    def _forms(self) -> Iterator[_Form]:
        """A new form begins where the first label of the file appears again."""
        form: _Form | None = None
        unknown: set[str] = set()
        address_line = -1  # the last line that belongs to an address
        for line in self._own_lines():
            pairs = labelled_values(line, self.field_of)
            continues = (
                form is not None and address_line + 1 == line.number and len(pairs) == 1
                and not pairs[0].value and ":" not in (line.text or ":")
                and simplify(pairs[0].label) not in self.field_of)
            for pair in pairs:
                field = self.field_of.get(simplify(pair.label))
                if field is None:
                    if pair.value and len(unknown) < 1_000:
                        unknown.add(pair.label)
                    continue
                if form is None or (field == self._first_field and self._is_new(form, field, pair.value)):
                    if form is not None:
                        yield form
                    form = _Form(line)
                if form.values.setdefault(field, pair.value) != pair.value and pair.value:
                    if form.values[field]:
                        form.repeated.add(field)
                    form.values[field] = pair.value
                if pair.cut:
                    form.warnings.append("VALUE_MAY_BE_INCOMPLETE")
                address_line = line.number if field == "address" else -1
            if form is None:
                continue
            if continues:
                form.values["address"] += " " + pairs[0].label
                form.warnings.append("ADDRESS_JOINED_FROM_LINES")
                address_line = line.number
            if line.cells is not None:
                form.source += [cell for cell in line.cells if cell.strip()]
            elif line.text is None:
                form.warnings.append("VALUE_MAY_BE_INCOMPLETE")
            elif line.text.strip():
                form.source.append(line.text)
            if len(form.source) > MAX_FORM_LINES:
                raise ImportFileError("FORM_TOO_LONG")
        if form is not None:
            yield form
        if unknown:
            self.file_warnings["COLUMN_NOT_RECOGNISED"] = len(unknown)

    @staticmethod
    def _is_new(form: _Form, field: str, value: str) -> bool:
        # The number may be printed on every page of one form.
        return field in form.values and not (field == "phone" and form.values[field] == value)

    def _form_row(self, form: _Form, source_values: str) -> CafRow | RejectedRow:
        warnings = list(dict.fromkeys(form.warnings))
        if form.repeated:
            warnings.append("FIELD_REPEATED")

        def cell(field: str) -> str:
            text = form.values.get(field, "")
            if field in form.repeated:
                if field == "phone":
                    raise InvalidValue("AMBIGUOUS_VALUE", field)
                return ""
            return "" if text.lower() in self.empty_words else text

        # The form is one record, so what it does not have is noted there.
        others = {"address": "permanent_address", "father_or_spouse_name": "spouse_name"}
        for field in self.optional:
            if not form.values.get(field) and not form.values.get(others.get(field, "")):
                warnings.append(f"{field.upper()}_MISSING")
        try:
            return self._parse(form.number, form.place, cell, warnings, source_values)
        except InvalidValue as problem:
            return RejectedRow(form.number, problem.reason, problem.field, None, source_values, form.place)

    # ----- values -----------------------------------------------------------

    def _parse(self, number: int, place: str | None, cell: Cell, warnings: list[str],
               source_values: str) -> CafRow:
        phone = self._phone(cell, "phone")
        name = limited(cell("subscriber_name"), 300, "SUBSCRIBER_NAME_TOO_LONG", warnings)
        if name is None:
            warnings.append("SUBSCRIBER_NAME_MISSING")
        parent = cell("father_or_spouse_name") or cell("spouse_name")
        born = self.dates.optional_day(cell("date_of_birth"), "DATE_OF_BIRTH_INVALID", warnings)
        address = cell("address")
        if not address and (address := cell("permanent_address")):
            warnings.append("PERMANENT_ADDRESS_USED")
        address_or_none = limited(address, 1000, "ADDRESS_TOO_LONG", warnings)
        alternate = None
        if written := cell("alternate_phone"):
            alternate = self._normal_number(written)
            if alternate is None:
                warnings.append("ALTERNATE_PHONE_INVALID")
        email = None
        if written := cell("email"):
            try:
                email = normalize(EntityType.EMAIL, written)
            except InvalidEntityValue:
                warnings.append("EMAIL_INVALID")
        sim_number: str | None = re.sub(r"[\s-]", "", cell("sim_number")).upper() or None
        if sim_number and not re.fullmatch(r"\d{10,22}[A-Z]?", sim_number, re.ASCII):
            warnings.append("SIM_NUMBER_INVALID")
            sim_number = None
        return CafRow(
            number, phone, name,
            limited(parent, 300, "FATHER_OR_SPOUSE_NAME_TOO_LONG", warnings),
            born, address_or_none,
            limited(cell("id_type"), 100, "ID_TYPE_TOO_LONG", warnings),
            limited(cell("id_number"), 100, "ID_NUMBER_TOO_LONG", warnings),
            alternate, email, sim_number,
            digits(cell("imei"), 14, 16, "IMEI_INVALID", warnings),
            self.dates.optional_day(cell("activated_at"), "ACTIVATION_DATE_INVALID", warnings),
            limited(cell("operator"), 100, "OPERATOR_TOO_LONG", warnings),
            limited(cell("circle"), 100, "CIRCLE_TOO_LONG", warnings),
            limited(cell("point_of_sale"), 300, "POINT_OF_SALE_TOO_LONG", warnings),
            tuple(warnings), source_values, place,
        )
