"""Internet session records (FR-5.2).

The column names are common wordings, not a verified operator layout. See
docs/planning/EVIDENCE_IMPORT.md.
"""

from __future__ import annotations

import ipaddress
import re
from datetime import datetime
from typing import NamedTuple

from app.parsers.source_file import ImportFileError
from app.parsers.table_file import (
    Cell,
    InvalidValue,
    TableFile,
    digits,
    limited,
    month_as_name,
)

# Raise this whenever the same file could give different records.
PARSER_VERSION = "IPDR_1"

_ALIASES: dict[str, tuple[str, ...]] = {
    "subscriber": (
        "msisdn", "msisdn number", "mobile number", "mobile no", "phone number", "phone no",
        "subscriber number", "subscriber no", "subscriber msisdn"),
    "private_ip": (
        "private ip", "private ip address", "internal ip", "internal ip address", "user ip",
        "user ip address", "private ipv4", "private source ip"),
    "public_ip": (
        "public ip", "public ip address", "translated ip", "translated ip address", "nat ip",
        "nat ip address", "natted ip", "public ipv4", "external ip"),
    # Not stated whether before or after translation: the address itself tells.
    "source_ip": ("source ip", "source ip address", "src ip"),
    "source_port": ("source port", "src port"),
    "public_port": ("public port", "translated port", "nat port", "public ip port"),
    "destination_ip": (
        "destination ip", "destination ip address", "dest ip", "dest ip address", "dst ip"),
    "destination_port": ("destination port", "dest port", "dst port"),
    "started_at": (
        "session start", "session start time", "session start datetime", "session start date time",
        "start datetime", "start date time", "start time ist"),
    "start_date": ("start date", "session start date", "date"),
    "start_time": ("start time",),
    "ended_at": (
        "session end", "session end time", "session end datetime", "session end date time",
        "end datetime", "end date time", "end time ist"),
    "end_date": ("end date", "session end date"),
    "end_time": ("end time",),
    "upload_bytes": (
        "upload bytes", "uplink bytes", "bytes uploaded", "bytes sent", "uplink volume bytes",
        "upload volume bytes", "data volume uplink bytes", "data volume up link bytes"),
    "download_bytes": (
        "download bytes", "downlink bytes", "bytes downloaded", "bytes received",
        "downlink volume bytes", "download volume bytes", "data volume downlink bytes",
        "data volume down link bytes"),
    "volume": (
        "uplink volume", "downlink volume", "upload volume", "download volume", "data volume",
        "data volume uplink", "data volume downlink", "total volume", "upload", "download"),
    "imei": ("imei", "imei number", "imei no"),
    "imsi": ("imsi", "imsi number", "imsi no"),
    "cell_id": ("cell id", "first cell id", "cgi", "first cgi", "cell global id"),
}
# Addresses that are never seen on the internet: RFC 1918, RFC 6598 and RFC 4193.
_PRIVATE = [ipaddress.ip_network(text) for text in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "fc00::/7")]


class IpdrRow(NamedTuple):
    source_row: int
    subscriber: str | None
    private_ip: str | None
    public_ip: str | None
    public_port: int | None
    destination_ip: str | None
    destination_port: int | None
    started_at: datetime
    ended_at: datetime | None
    upload_bytes: int | None
    download_bytes: int | None
    imei: str | None
    imsi: str | None
    cell_id: str | None
    warnings: tuple[str, ...]
    source_values: str  # JSON list of the row's cells, exactly as in the file
    source_place: str | None = None  # sheet name, or page


class IpdrFile(TableFile[IpdrRow]):
    parser_version = PARSER_VERSION
    aliases = _ALIASES
    optional = (
        "subscriber", "public_port", "destination_ip", "destination_port", "ended_at",
        "upload_bytes", "download_bytes", "imei", "imsi", "cell_id")
    spare = ("source_port",)
    empty_words = frozenset({"-", "--", "na", "n/a", "nil", "null"})

    def _map_columns(self, names: list[str]) -> None:
        # Several volumes without a unit are normal. None of them is used.
        volumes = [name for name in names if self.field_of.get(name) == "volume"]
        if volumes:
            self.file_warnings["VOLUME_UNIT_NOT_STATED"] = len(volumes)
        super()._map_columns(["" if name in volumes else name for name in names])
        self.file_warnings["COLUMN_NOT_RECOGNISED"] -= len(volumes)
        self.file_warnings += type(self.file_warnings)()  # drops a count of zero

    def _missing(self, names: list[str]) -> list[str]:
        found = self._positions
        for moment, day, time in (("started_at", "start_date", "start_time"),
                                  ("ended_at", "end_date", "end_time")):
            if moment in found and time in found or moment in found and day in found:
                raise ImportFileError("AMBIGUOUS_COLUMN", (moment,))
            if time in found and day not in found:
                if moment == "ended_at" and "start_date" in found:
                    # It could be the next day already.
                    self.file_warnings["END_TIME_WITHOUT_DATE"] = 1
                    del found[time]
                else:  # one column with both, or its values will be rejected
                    found[moment] = found.pop(time)
        if "source_ip" in found and "private_ip" in found and "public_ip" in found:
            self.file_warnings["COLUMN_AMBIGUOUS"] += 1
            del found["source_ip"]
        missing = []
        if "started_at" not in found:
            if "start_date" not in found:
                missing.append("started_at")
            elif "start_time" not in found:
                missing.append("start_time")
        if not {"private_ip", "public_ip", "source_ip"} & found.keys():
            missing.append("public_ip")
        return missing

    def _parse(self, number: int, place: str | None, cell: Cell, warnings: list[str],
               source_values: str) -> IpdrRow:
        private_ip = _ip_address(cell, "private_ip", warnings)
        public_ip = _ip_address(cell, "public_ip", warnings)
        destination_ip = _ip_address(cell, "destination_ip", warnings)
        source_ip = _ip_address(cell, "source_ip", warnings)
        source_is_public = False
        if source_ip is not None:
            address = ipaddress.ip_address(source_ip)
            source_is_public = not any(address in network for network in _PRIVATE)
            known = public_ip if source_is_public else private_ip
            if known not in (None, source_ip):
                warnings.append("SOURCE_IP_UNCLEAR")
            elif source_is_public:
                public_ip = source_ip
            else:
                private_ip = source_ip
        if private_ip is None and public_ip is None:
            raise InvalidValue("MISSING_VALUE", "public_ip")
        started_at = self.dates.moment(
            self._written(cell, "started_at", "start_date", "start_time"), "started_at", warnings)

        subscriber = None
        if written := cell("subscriber"):
            subscriber = self._normal_number(written)
            if subscriber is None:
                warnings.append("SUBSCRIBER_INVALID")
        public_port = _port(cell("public_port"), warnings)
        source_port = _port(cell("source_port"), warnings)
        if source_port is not None and public_port is None:
            if source_is_public and public_ip == source_ip:
                public_port = source_port
            else:  # it belongs to the address before translation
                warnings.append("SOURCE_PORT_NOT_USED")
        return IpdrRow(
            number, subscriber, private_ip, public_ip, public_port, destination_ip,
            _port(cell("destination_port"), warnings), started_at,
            self._ended_at(cell, started_at, warnings),
            _bytes(cell("upload_bytes"), warnings), _bytes(cell("download_bytes"), warnings),
            digits(cell("imei"), 14, 16, "IMEI_INVALID", warnings),
            digits(cell("imsi"), 14, 15, "IMSI_INVALID", warnings),
            limited(cell("cell_id"), 100, "CELL_ID_TOO_LONG", warnings),
            tuple(warnings), source_values, place,
        )

    def _written(self, cell: Cell, moment: str, day: str, time: str) -> str:
        if moment in self._positions:
            return month_as_name(cell(moment))
        return month_as_name(f"{cell(day)} {cell(time)}".strip())

    def _ended_at(self, cell: Cell, started_at: datetime, warnings: list[str]) -> datetime | None:
        written = self._written(cell, "ended_at", "end_date", "end_time")
        if not written:
            return None
        try:
            ended_at = self.dates.moment(written, "ended_at", warnings)
        except InvalidValue:
            warnings.append("END_TIME_INVALID")
            return None
        if ended_at < started_at:
            warnings.append("END_BEFORE_START")
            return None
        return ended_at


def _ip_address(cell: Cell, field: str, warnings: list[str]) -> str | None:
    text = cell(field)
    if not text:
        return None
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        raise InvalidValue("INVALID_IP_ADDRESS", field) from None
    if "%" in text:  # an interface of one computer
        raise InvalidValue("INVALID_IP_ADDRESS", field)
    if address.is_unspecified:  # 0.0.0.0 stands for "none"
        warnings.append("IP_ADDRESS_UNSPECIFIED")
        return None
    return str(address)


def _port(text: str, warnings: list[str]) -> int | None:
    if not text:
        return None
    if re.fullmatch(r"\d{1,5}", text, re.ASCII) and int(text) <= 65_535:
        return int(text)
    warnings.append("PORT_INVALID")
    return None


def _bytes(text: str, warnings: list[str]) -> int | None:
    if not text:
        return None
    if re.fullmatch(r"\d{1,18}", text, re.ASCII):
        return int(text)
    warnings.append("BYTES_INVALID")
    return None
