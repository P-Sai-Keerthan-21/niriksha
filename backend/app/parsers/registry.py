"""Which parser reads which record type."""

from __future__ import annotations

from typing import Any

from app.investigation.models import EvidenceCategory
from app.parsers.bank import BankFile
from app.parsers.caf import CafFile
from app.parsers.cdr import CdrFile
from app.parsers.ipdr import IpdrFile
from app.parsers.source_file import ImportFileError
from app.parsers.table_file import TableFile

PARSERS: dict[EvidenceCategory, type[TableFile[Any]]] = {
    EvidenceCategory.CDR: CdrFile,
    EvidenceCategory.IPDR: IpdrFile,
    EvidenceCategory.CAF: CafFile,
    EvidenceCategory.BANK_STATEMENT: BankFile,
}


def parser_for(category: EvidenceCategory) -> type[TableFile[Any]]:
    """The parser class; its ``parser_version`` is the module's PARSER_VERSION."""
    try:
        return PARSERS[category]
    except KeyError:
        raise ImportFileError("RECORD_TYPE_NOT_SUPPORTED") from None
