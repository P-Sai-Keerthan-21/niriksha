"""Fills templates and writes DOCX, PDF and plain text.

A supplied template is an untrusted file: it is checked before it is opened, and only
its text is used. Values are inserted once, so a value that looks like a placeholder
stays plain text.
"""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace
from functools import cache
from pathlib import Path
from typing import Any

import docx
from docx.document import Document
from docx.oxml.ns import qn
from docx.table import Table as DocxTable
from docx.table import _Cell
from docx.text.paragraph import Paragraph
from fontTools.ttLib import TTFont
from fpdf import FPDF
from fpdf.enums import WrapMode
from lxml import etree

from app.documents.templates import Block, Heading, Table, Text

MAX_TEMPLATE_BYTES = 5 * 1024 * 1024
_MAX_UNPACKED = 50 * 1024 * 1024
_PLACEHOLDER = re.compile(r"\{\{\s*([a-z][a-z0-9_]{0,49})\s*\}\}")
PRODUCT = "NIRIKSHA"
TAGLINE = "AI-Powered Cybercrime Investigation System"
_FONTS = Path(__file__).with_name("fonts")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\ud800-\udfff\ufffe\uffff]")
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_PARSER = etree.XMLParser(resolve_entities=False, no_network=True)
_MAX_ELEMENTS = 200_000
_MAX_COLUMNS = 63  # Word allows no more
_RELATIONS = frozenset({
    "officeDocument", "core-properties", "extended-properties", "custom-properties", "thumbnail",
    "styles", "stylesWithEffects", "settings", "webSettings", "fontTable", "theme", "numbering",
    "header", "footer", "footnotes", "endnotes", "image", "customXml", "customXmlProps"})
_IMAGES = frozenset({"image/png", "image/jpeg", "image/gif", "image/bmp", "image/tiff"})
_FORBIDDEN = frozenset({
    "altChunk", "object", "OLEObject", "control", "subDoc", "mailMerge", "attachedTemplate",
    "movie", "script"})
_FIELDS = frozenset({"PAGE", "NUMPAGES", "SECTIONPAGES", "SECTION", "DATE", "TIME"})


class TemplateProblem(Exception):
    """The supplied template cannot be used. Holds a code, never its content."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def is_plain(text: str) -> bool:
    return _CONTROL.search(text) is None


def placeholders(texts: Sequence[str]) -> list[str]:
    """Names in order of appearance. Half a placeholder would stay in the document."""
    found: dict[str, None] = {}
    for text in texts:
        found |= dict.fromkeys(_PLACEHOLDER.findall(text))
        rest = _PLACEHOLDER.sub("", text)
        if "{{" in rest or "}}" in rest:
            raise TemplateProblem("PLACEHOLDER_MALFORMED")
    return list(found)


def fill(text: str, values: Mapping[str, str]) -> str:
    return _PLACEHOLDER.sub(lambda match: values[match[1]], text)


def fill_blocks(blocks: Sequence[Block], values: Mapping[str, str]) -> list[Block]:
    return [
        Table(tuple(tuple(fill(cell, values) for cell in row) for row in block.rows), block.widths)
        if isinstance(block, Table) else replace(block, text=fill(block.text, values))
        for block in blocks]


# ----- supplied templates ----------------------------------------------------------


def open_docx(content: bytes) -> Document:
    if len(content) > MAX_TEMPLATE_BYTES:
        raise TemplateProblem("TEMPLATE_TOO_LARGE")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            entries = archive.infolist()
            if sum(entry.file_size for entry in entries) > _MAX_UNPACKED or len(entries) > 1_000:
                raise TemplateProblem("TEMPLATE_TOO_LARGE")
            for entry in entries:
                name = entry.filename.lower()
                if "vbaproject" in name or "/embeddings/" in name or "/activex/" in name:
                    raise TemplateProblem("TEMPLATE_HAS_ACTIVE_CONTENT")
                # Also in parts that are not in use, which _check_parts does not see.
                if name.endswith(".rels") and re.search(
                        rb"TargetMode\s*=\s*[\"']External", archive.read(entry)):
                    raise TemplateProblem("TEMPLATE_HAS_LINKS")
        document = docx.Document(io.BytesIO(content))
        _check_parts(document)
        return document
    except TemplateProblem:
        raise
    except Exception:  # damaged in one of many ways, none of which matters
        raise TemplateProblem("TEMPLATE_NOT_READABLE") from None


def _check_parts(document: Document) -> None:
    """Allow only what a letter needs. Word may load links or run objects when it opens the
    finished document, so they are looked for in the parsed file, not in its spelling.

    Parts that no relationship leads to are not saved again, so they need no check.
    """
    size = 0
    for rel in document.part.package.iter_rels():
        if rel.is_external:
            raise TemplateProblem("TEMPLATE_HAS_LINKS")
        if rel.reltype.rsplit("/", 1)[-1] not in _RELATIONS:
            raise TemplateProblem("TEMPLATE_HAS_ACTIVE_CONTENT")
    for part in document.part.package.iter_parts():
        if part.content_type.startswith("image/"):
            if part.content_type not in _IMAGES:
                raise TemplateProblem("TEMPLATE_HAS_ACTIVE_CONTENT")
            continue
        if not part.content_type.endswith("xml"):
            raise TemplateProblem("TEMPLATE_HAS_ACTIVE_CONTENT")
        root = getattr(part, "element", None)
        if root is None:
            root = etree.fromstring(part.blob, _PARSER)
        size += _check_elements(root)
        if size > _MAX_ELEMENTS:
            raise TemplateProblem("TEMPLATE_TOO_LARGE")


def _check_elements(root: Any) -> int:
    count = 0
    field: list[str] | None = None  # the instruction of the field that is being read
    for count, element in enumerate(root.iter(etree.Element), 1):
        name = etree.QName(element).localname
        if name in _FORBIDDEN:
            raise TemplateProblem("TEMPLATE_HAS_ACTIVE_CONTENT")
        for key, value in element.items():
            # Old drawings can name a picture on another computer without a relationship.
            if etree.QName(key).localname in ("src", "href") and re.search(r"[:\\/]", value):
                raise TemplateProblem("TEMPLATE_HAS_LINKS")
        if name == "gridSpan" and int(element.get(f"{_W}val", "1")) > _MAX_COLUMNS:
            raise TemplateProblem("TEMPLATE_TOO_LARGE")
        if name == "tr" and len(element) > 2 * _MAX_COLUMNS:
            raise TemplateProblem("TEMPLATE_TOO_LARGE")
        if name == "fldSimple":
            _check_field(element.get(f"{_W}instr", ""))
        elif name in ("instrText", "delInstrText"):
            if field is None:
                raise TemplateProblem("TEMPLATE_HAS_ACTIVE_CONTENT")
            field.append(element.text or "")
        elif name == "fldChar":
            if element.get(f"{_W}fldCharType") == "begin":
                if field is not None:  # a field that builds the instruction of another one
                    raise TemplateProblem("TEMPLATE_HAS_ACTIVE_CONTENT")
                field = []
            elif field is not None:
                _check_field("".join(field))
                field = None
    if field is not None:
        raise TemplateProblem("TEMPLATE_HAS_ACTIVE_CONTENT")
    return count


def _check_field(instruction: str) -> None:
    if instruction.split() and instruction.split()[0].upper() not in _FIELDS:
        raise TemplateProblem("TEMPLATE_HAS_ACTIVE_CONTENT")


def _paragraphs(document: Document) -> Iterator[Any]:
    """Every paragraph, also in tables, text boxes, headers and footers."""
    yield from document.element.body.iter(f"{_W}p")
    for section in document.sections:
        for part in (section.header, section.footer, section.first_page_header,
                     section.first_page_footer, section.even_page_header,
                     section.even_page_footer):
            if not part.is_linked_to_previous:
                yield from part._element.iter(f"{_W}p")


def _own_texts(paragraph: Any) -> list[Any]:
    """Text elements of this paragraph, without those of a text box inside it."""
    return [text for text in paragraph.iter(f"{_W}t")
            if next(text.iterancestors(f"{_W}p")) is paragraph]


def docx_texts(document: Document) -> list[str]:
    return ["".join(t.text or "" for t in _own_texts(p)) for p in _paragraphs(document)]


def fill_docx(document: Document, values: Mapping[str, str]) -> None:
    for paragraph in _paragraphs(document):
        texts = _own_texts(paragraph)
        whole = "".join(text.text or "" for text in texts)
        if "{{" not in whole:
            continue
        # Word splits a line into pieces at will, so a placeholder can lie in several.
        # The line gets the format of its first piece.
        lines = fill(whole, values).split("\n")
        first = texts[0]
        for text in texts[1:]:
            text.text = ""
        first.text = lines[0]
        first.set(qn("xml:space"), "preserve")
        for line in reversed(lines[1:]):
            text = first.makeelement(f"{_W}t", {qn("xml:space"): "preserve"})
            text.text = line
            first.addnext(text)
            first.addnext(first.makeelement(f"{_W}br", {}))


def blocks_of(document: Document) -> list[Block]:
    """Text and tables of a DOCX in order, for the PDF. Pictures and layout are not taken."""
    blocks: list[Block] = []
    for item in document.iter_inner_content():
        if isinstance(item, DocxTable):
            # The cells as they are stored: python-docx repeats merged ones, which can take
            # very long in a table made for that.
            stored = [[_Cell(tc, item).text for tc in tr.tc_lst] for tr in item._tbl.tr_lst]
            width = max(map(len, stored), default=0)
            if width:
                blocks.append(Table(tuple(tuple(row + [""] * (width - len(row)))
                                          for row in stored)))
        elif isinstance(item, Paragraph):
            style = (item.style.name or "") if item.style is not None else ""
            level = re.fullmatch(r"Heading (\d)", style)
            if level or style == "Title":
                blocks.append(Heading(item.text, int(level[1]) if level else 1))
            else:
                blocks.append(Text(item.text))
    return blocks


# ----- output ---------------------------------------------------------------------


def to_text(blocks: Sequence[Block]) -> str:
    parts = ["\n".join("\t".join(row) for row in block.rows) if isinstance(block, Table)
             else block.text for block in blocks]
    return "\n\n".join(parts) + "\n"


def add_blocks(document: Document, blocks: Sequence[Block]) -> None:
    for block in blocks:
        if isinstance(block, Heading):
            document.add_heading(block.text, block.level)
        elif isinstance(block, Text):
            document.add_paragraph(block.text)
        else:
            table = document.add_table(len(block.rows), len(block.rows[0]))
            if "Table Grid" in {style.name for style in document.styles}:
                table.style = "Table Grid"
            for row, cells in zip(table.rows, block.rows, strict=True):
                for cell, text in zip(row.cells, cells, strict=True):
                    cell.text = text


def new_docx() -> Document:
    document = docx.Document()
    document.core_properties.author = PRODUCT
    style = document.styles["Normal"]
    fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
    # Word chooses by script: Tamil counts as a complex script. Both fonts are part of Windows.
    for attribute, name in (("w:ascii", "Calibri"), ("w:hAnsi", "Calibri"), ("w:cs", "Nirmala UI")):
        fonts.set(qn(attribute), name)
    return document


def docx_bytes(document: Document) -> bytes:
    data = io.BytesIO()
    document.save(data)
    return data.getvalue()


@cache
def _printable() -> frozenset[int]:
    fonts = (TTFont(_FONTS / f"{name}-Regular.ttf") for name in ("NotoSans", "NotoSansTamil"))
    return frozenset().union(*(font.getBestCmap() for font in fonts)) | {0x0A, 0x200C, 0x200D}


def _shown(text: str) -> str:
    """A character without a glyph would vanish silently, so it is shown as its code."""
    text = text.replace("\t", " ").replace("\u20b9", "Rs ")
    return "".join(c if ord(c) in _printable() else f"[U+{ord(c):04X}]" for c in text)


class _Page(FPDF):
    footer_text = ""

    def footer(self) -> None:
        self.set_y(-14)
        self.set_font("sans", size=8)
        self.cell(0, 5, f"{self.footer_text}   {self.page_no()} / {{nb}}", align="C")


def to_pdf(blocks: Sequence[Block], title: str, footer: str) -> bytes:
    page = _Page()
    for family, name in (("sans", "NotoSans"), ("tamil", "NotoSansTamil")):
        page.add_font(family, "", _FONTS / f"{name}-Regular.ttf")
        page.add_font(family, "B", _FONTS / f"{name}-Bold.ttf")
    page.set_fallback_fonts(["tamil"])
    page.set_text_shaping(True)  # Tamil letters are combined and reordered
    page.footer_text = _shown(footer)
    page.set_title(_shown(title))
    page.set_creator(PRODUCT)
    page.set_margins(18, 16, 18)
    page.set_auto_page_break(True, margin=18)
    page.add_page()
    for block in blocks:
        if isinstance(block, Heading):
            page.ln(3)
            page.set_font("sans", "B", {1: 15, 2: 12}.get(block.level, 11))
            page.multi_cell(0, 7, _shown(block.text), new_x="LMARGIN", new_y="NEXT")
            page.ln(1)
        elif isinstance(block, Text):
            page.set_font("sans", size=10)
            page.multi_cell(0, 5.5, _shown(block.text) or " ", align="L", new_x="LMARGIN", new_y="NEXT")
            page.ln(2)
        else:
            page.set_font("sans", size=8)
            with page.table(col_widths=block.widths or None, line_height=4.5, text_align="LEFT",
                            wrapmode=WrapMode.CHAR if len(block.rows[0]) > 1 else WrapMode.WORD,
                            padding=1) as table:
                for cells in block.rows:
                    row = table.row()
                    for cell in cells:
                        row.cell(_shown(cell))
            page.ln(3)
    return bytes(page.output())
