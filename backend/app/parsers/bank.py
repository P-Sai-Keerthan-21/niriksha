"""Bank statements (FR-5.4). Money is whole paise, never a decimal number.

The column names are common wordings, not the verified layout of any bank. See
docs/planning/EVIDENCE_IMPORT.md.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import UTC, date, datetime, time
from typing import NamedTuple

from app.parsers.source_file import ImportFileError
from app.parsers.table_file import (
    IST,
    Cell,
    InvalidValue,
    RejectedRow,
    TableFile,
    labelled_values,
    limited,
    month_as_name,
    normal_number,
    simplify,
)
from app.parsers.table_source import SourceLine

# Raise this whenever the same file could give different records.
PARSER_VERSION = "BANK_1"

# This many rows decide whether the oldest or the newest transaction comes first.
ORDER_ROWS = 200

_ACCOUNT_LABELS = (
    "account number", "account no", "account num", "a c no", "a c number", "ac no", "acct no",
    "acc no", "account")
_HOLDER_LABELS = (
    "account holder", "account holder name", "account holder s name", "name of account holder",
    "account name", "customer name", "holder name", "name")

_ALIASES: dict[str, tuple[str, ...]] = {
    "transaction_at": (
        "transaction date", "txn date", "tran date", "trans date", "date", "transaction date time",
        "txn date time", "transaction datetime", "date time", "date of transaction"),
    "posting_date": ("posting date", "post date", "posted date"),
    "transaction_time": ("transaction time", "txn time", "tran time", "time"),
    "value_date": ("value date", "value dt", "val date"),
    "description": (
        "narration", "description", "particulars", "transaction particulars",
        "transaction remarks", "transaction description", "transaction details", "details"),
    "reference": (
        "reference", "reference number", "reference no", "ref no", "ref number", "utr", "utr no",
        "utr number", "upi ref no", "upi reference number", "transaction id", "txn id", "tran id",
        "chq ref no", "chq ref number", "cheque ref no", "ref no cheque no", "ref cheque no",
        "cheque reference number"),
    "cheque": ("cheque no", "cheque number", "chq no", "chq number", "instrument no", "instrument id"),
    "account_number": _ACCOUNT_LABELS,
    "holder_name": ("account holder", "account holder name", "account name", "customer name"),
    "counterparty_account": (
        "counterparty account", "counterparty account number", "counter party account",
        "beneficiary account", "beneficiary account number", "beneficiary account no",
        "beneficiary a c no", "opposite account", "opposite account number"),
    "counterparty_name": (
        "counterparty name", "counterparty", "counter party name", "beneficiary name",
        "beneficiary", "opposite party name"),
    "debit_paise": (
        "debit", "debits", "debit amount", "debit amt", "dr amount", "dr amt", "dr", "withdrawal",
        "withdrawals", "withdrawal amount", "withdrawal amt", "withdrawal dr", "debit inr",
        "debit rs", "withdrawal amount inr", "withdrawal inr", "amount debited"),
    "credit_paise": (
        "credit", "credits", "credit amount", "credit amt", "cr amount", "cr amt", "cr", "deposit",
        "deposits", "deposit amount", "deposit amt", "deposit cr", "credit inr", "credit rs",
        "deposit amount inr", "deposit inr", "amount credited"),
    "amount": (
        "amount", "transaction amount", "txn amount", "amount inr", "amount rs",
        "transaction amount inr"),
    "direction": (
        "dr cr", "cr dr", "debit credit", "credit debit", "dr cr indicator", "type",
        "transaction type", "txn type"),
    "balance_paise": (
        "balance", "closing balance", "running balance", "available balance", "balance amount",
        "balance amt", "balance inr", "balance rs", "account balance"),
    "channel": ("channel", "mode", "transaction mode", "payment mode"),
}

_DEBIT = frozenset({"dr", "d", "debit", "db", "withdrawal"})
_CREDIT = frozenset({"cr", "c", "credit", "deposit"})
_GROUPED = r"\d{1,3}(?:,\d{2})*,\d{3}|\d{1,3}(?:,\d{3})+"  # 12,34,567 or 1,234,567
_AMOUNT = re.compile(
    rf"(?:(?:Rs\.?|INR|\u20b9)\s*)?(?P<minus>-)?\s*(?P<rupees>{_GROUPED}|\d+)(?:\.(?P<paise>\d{{1,2}}))?"
    r"\s*\(?(?P<side>Dr|Cr)?\.?\)?", re.ASCII | re.IGNORECASE)
_MAX_DIGITS = 15  # of rupees

# How a payment was made. The first group wins over the second: "UPI ... CASH".
_CHANNELS = (
    {"UPI": "UPI", "IMPS": "IMPS", "NEFT": "NEFT", "RTGS": "RTGS"},
    {"ATM": "ATM", "ATW": "ATM", "POS": "POS", "CHQ": "CHEQUE", "CHEQUE": "CHEQUE",
     "CASH": "CASH"},
)
_CHANNEL_NAMES = {word: name for group in _CHANNELS for word, name in group.items()}


class BankRow(NamedTuple):
    source_row: int
    account_number: str | None
    holder_name: str | None
    transaction_at: datetime  # midnight in India if has_time is False
    has_time: bool
    value_date: date | None
    description: str | None
    reference: str | None
    counterparty_account: str | None
    counterparty_name: str | None
    debit_paise: int | None
    credit_paise: int | None
    balance_paise: int | None  # negative when overdrawn
    channel: str | None
    warnings: tuple[str, ...]
    source_values: str  # JSON list of the row's cells, exactly as in the file
    source_place: str | None = None  # sheet name, or page


class BankFile(TableFile[BankRow]):
    parser_version = PARSER_VERSION
    aliases = _ALIASES
    optional = (
        "value_date", "description", "reference", "counterparty_account", "counterparty_name",
        "balance_paise", "channel")
    spare = ("posting_date", "transaction_time", "cheque", "account_number", "holder_name",
             "direction")
    empty_words = frozenset({"-", "--", "na", "n/a", "nil", "null"})
    wrapped_field = "description"

    def __init__(self, lines) -> None:  # type: ignore[no-untyped-def]
        self._account: str | None = None
        self._holder: str | None = None
        super().__init__(lines)

    # ----- header -----------------------------------------------------------

    def _missing(self, names: list[str]) -> list[str]:
        found = self._positions
        missing = []
        if "transaction_at" not in found:
            if "posting_date" in found:
                found["transaction_at"] = found.pop("posting_date")
            else:
                missing.append("transaction_at")
        sides = [field for field in ("debit_paise", "credit_paise") if field not in found]
        if "amount" in found:
            if len(sides) < 2:
                raise ImportFileError("AMBIGUOUS_COLUMN", ("amount",))
        else:
            missing += sides
        if "reference" not in found and "cheque" in found:
            found["reference"] = found.pop("cheque")
        return missing

    def _read_above(self, above: list[SourceLine]) -> None:
        super()._read_above(above)
        known = dict.fromkeys(_ACCOUNT_LABELS, "account") | dict.fromkeys(_HOLDER_LABELS, "holder")
        written: dict[str, set[str]] = {"account": set(), "holder": set()}
        for line in above:
            for pair in labelled_values(line, known):
                if pair.value and (kind := known.get(simplify(pair.label))):
                    written[kind].add(pair.value)
        accounts = {_account(text) for text in written["account"]}
        if len(accounts) == 1:  # with two, we cannot know whose transactions these are
            self._account = accounts.pop()
        if len(written["holder"]) == 1:
            self._holder = limited(written["holder"].pop(), 300, "", [])
        if self._account is None and "account_number" not in self._positions:
            self.file_warnings["ACCOUNT_NUMBER_NOT_FOUND"] = 1

    # ----- rows -------------------------------------------------------------

    def rows(self) -> Iterator[BankRow | RejectedRow]:
        return self._check_balances(super().rows())

    def _check_balances(
        self, rows: Iterator[BankRow | RejectedRow]
    ) -> Iterator[BankRow | RejectedRow]:
        """Warn on a row whose balance does not follow from the row above it.

        A statement may start with its newest transaction. The balances of the first
        rows show which way it runs.
        """
        first: list[BankRow | RejectedRow] = []
        for row in rows:
            first.append(row)
            if len(first) == ORDER_ROWS:
                break
        def breaks(newest_first: bool) -> int:
            chain = _Balances(newest_first)
            return sum(not chain.follows(row) for row in first if isinstance(row, BankRow))

        chain = _Balances(newest_first=breaks(True) < breaks(False))
        for source in (first, rows):
            for row in source:
                if isinstance(row, BankRow) and not chain.follows(row):
                    row = row._replace(warnings=(*row.warnings, "BALANCE_MISMATCH"))
                yield row

    def _parse(self, number: int, place: str | None, cell: Cell, warnings: list[str],
               source_values: str) -> BankRow:
        transaction_at, has_time = self._transaction_at(cell, warnings)
        debit, credit = self._amounts(cell)
        balance = None
        if written := cell("balance_paise"):
            if amount := _amount(written):
                paise, side = amount
                balance = -paise if side in ("dr", "-") else paise
            else:
                warnings.append("BALANCE_INVALID")
        value_date = self.dates.optional_day(cell("value_date"), "VALUE_DATE_INVALID", warnings)

        account = self._account
        if written := cell("account_number"):
            account = _account(written)
            if account is None:
                warnings.append("ACCOUNT_NUMBER_INVALID")
        other = None
        if written := cell("counterparty_account"):
            other = _account(written)
            if other is None:
                warnings.append("COUNTERPARTY_ACCOUNT_INVALID")
        description = limited(cell("description"), 2_000, "DESCRIPTION_TOO_LONG", warnings)
        if written := cell("channel"):
            channel = _CHANNEL_NAMES.get(written.upper())
            if channel is None:
                warnings.append("CHANNEL_UNKNOWN")
        else:
            channel = _channel(description or "")
        reference = _reference(cell("reference")) or _reference(cell("cheque"))
        if reference is None and (reference := _reference_in(description or "", channel)):
            self.file_warnings["REFERENCE_FROM_DESCRIPTION"] += 1
        return BankRow(
            number, account,
            limited(cell("holder_name"), 300, "HOLDER_NAME_TOO_LONG", warnings) or self._holder,
            transaction_at, has_time, value_date, description,
            limited(reference or "", 100, "REFERENCE_TOO_LONG", warnings), other,
            limited(cell("counterparty_name"), 300, "COUNTERPARTY_NAME_TOO_LONG", warnings),
            debit, credit, balance, channel, tuple(warnings), source_values, place,
        )

    def _transaction_at(self, cell: Cell, warnings: list[str]) -> tuple[datetime, bool]:
        """Without a time it must never be matched with calls as if the time were known."""
        written = month_as_name(cell("transaction_at"))
        if not written:
            raise InvalidValue("MISSING_VALUE", "transaction_at")
        clock = cell("transaction_time")
        day = self.dates.day(written)
        if day is None or clock:
            moment = self.dates.moment(f"{written} {clock}".strip(), "transaction_at", warnings)
            # Exports write 00:00:00 when they know only the date.
            return moment, moment.astimezone(IST).time() != time()
        if not 1990 <= day.year:
            raise InvalidValue("INVALID_TIMESTAMP", "transaction_at")
        return datetime(day.year, day.month, day.day, tzinfo=IST).astimezone(UTC), False

    def _amounts(self, cell: Cell) -> tuple[int | None, int | None]:
        if "amount" in self._positions:
            return self._amount_with_direction(cell)
        amounts: list[int | None] = []
        for field, own_side in (("debit_paise", "dr"), ("credit_paise", "cr")):
            paise = None
            if written := cell(field):
                amount = _amount(written)
                if amount is None or amount[1] not in (None, own_side):
                    raise InvalidValue("INVALID_AMOUNT", field)
                paise = amount[0] or None  # 0.00 fills the column that is not used
            amounts.append(paise)
        debit, credit = amounts
        if debit is None and credit is None:
            raise InvalidValue("NO_AMOUNT", "debit_paise")
        if debit is not None and credit is not None:
            raise InvalidValue("DEBIT_AND_CREDIT", "debit_paise")
        return debit, credit

    @staticmethod
    def _amount_with_direction(cell: Cell) -> tuple[int | None, int | None]:
        written = cell("amount")
        amount = _amount(written)
        if written and amount is None:
            raise InvalidValue("INVALID_AMOUNT", "amount")
        if amount is None or not amount[0]:
            raise InvalidValue("NO_AMOUNT", "amount")
        paise, side = amount
        word = simplify(cell("direction"))
        sides = {side} if side else set()
        if word:
            sides.add("dr" if word in _DEBIT else "cr" if word in _CREDIT else "?")
        # A minus sign alone does not say it: banks use it in both ways.
        if sides == {"dr"}:
            return paise, None
        if sides == {"cr"}:
            return None, paise
        raise InvalidValue("AMOUNT_DIRECTION_UNKNOWN", "amount")


class _Balances:
    """Follows the balance of each account from row to row."""

    def __init__(self, newest_first: bool) -> None:
        self._newest_first = newest_first
        self._expected: dict[str | None, int] = {}

    def follows(self, row: BankRow) -> bool:
        change = (row.credit_paise or 0) - (row.debit_paise or 0)
        expected = self._expected.get(row.account_number)
        if expected is not None and not self._newest_first:
            expected += change
        balance = row.balance_paise if row.balance_paise is not None else expected
        if balance is not None:
            # Newest first, the next row holds the balance before this transaction.
            self._expected[row.account_number] = balance - (change if self._newest_first else 0)
        return expected is None or balance == expected


# ----- values ---------------------------------------------------------------


def _amount(text: str) -> tuple[int, str | None] | None:
    """Paise, and "dr", "cr", "-" or nothing. None if it is not an amount."""
    match = _AMOUNT.fullmatch(text)
    if match is None:
        return None
    rupees = match["rupees"].replace(",", "")
    if len(rupees) > _MAX_DIGITS or (match["minus"] and match["side"]):
        return None
    paise = int(rupees) * 100 + int((match["paise"] or "").ljust(2, "0"))
    return paise, (match["side"] or match["minus"] or "").lower() or None


def _account(text: str) -> str | None:
    """Digits only. A masked number such as XXXX0012 cannot be matched, so it is not used."""
    text = re.sub(r"[\s-]", "", text)
    return text if re.fullmatch(r"\d{6,20}", text, re.ASCII) else None


def _channel(description: str) -> str | None:
    words = set(re.findall(r"[A-Z]+", description.upper()))
    for group in _CHANNELS:
        found = {group[word] for word in words & group.keys()}
        if found:
            return found.pop() if len(found) == 1 else None
    return None


def _reference(text: str) -> str | None:
    return text if text.strip("0") else None  # 000000 stands for no cheque


def _reference_in(description: str, channel: str | None) -> str | None:
    """The one number in the text that has the form of a reference of this channel."""
    if channel in ("UPI", "IMPS"):
        numbers = {number for number in re.findall(r"(?<![A-Za-z0-9])\d{12}(?![A-Za-z0-9])", description)
                   if not (normal_number(number) or "").startswith("+91")}
    elif channel in ("NEFT", "RTGS"):
        numbers = set(re.findall(
            r"(?<![A-Z0-9])[A-Z]{4}(?:[A-Z0-9]\d{11}|R\d{17})(?![A-Z0-9])", description))
    else:
        return None
    return numbers.pop() if len(numbers) == 1 else None
