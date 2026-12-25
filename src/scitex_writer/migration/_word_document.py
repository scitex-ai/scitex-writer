#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/migration/_word_document.py

r"""Read a Word document (.docx) into paragraphs and tables of LaTeX.

A .docx is a ZIP of XML files; the standard library reads both, so this works
wherever the writer is installed. Nothing in the document is run. What has no
LaTeX here (charts, drawings, old equations) is counted in
:attr:`WordDocument.lost`, so the author can be told.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .._utils._tex_text import ESCAPES, escape
from ._zip_files import ZipRefused, unpack

__all__ = ["Paragraph", "Picture", "Table", "WordDocument", "read_word"]

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
_WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
_V = "{urn:schemas-microsoft-com:vml}"

#: Width of the text on a page of 210 mm with margins of 25 mm, in Word's units.
_TEXT_WIDTH = 9070
_EMU_PER_TWIP = 635


@dataclass
class Picture:
    """A picture in the text: its file, and its share of the text's width."""

    file: Path
    width: float


@dataclass
class Paragraph:
    """``tex`` of one paragraph. ``level``: 0 a title, 1.. a heading."""

    tex: str
    level: Optional[int] = None
    #: ``("itemize" or "enumerate", depth)`` of an item of a list.
    item: Optional[tuple] = None
    pictures: list = field(default_factory=list)


@dataclass
class Table:
    """Rows of cells; a cell is ``(tex, columns it spans)``."""

    rows: list


@dataclass
class WordDocument:
    """The document in its order; ``lost`` counts what has no LaTeX."""

    blocks: list = field(default_factory=list)
    lost: dict = field(default_factory=dict)


def _on(element: Optional[ET.Element]) -> bool:
    """Whether a switch such as ``<w:b/>`` is on."""
    if element is None:
        return False
    return element.get(_W + "val") not in ("0", "false", "none", "off")


def _value(element: Optional[ET.Element]) -> str:
    return "" if element is None else element.get(_W + "val", "")


class _Styles:
    """Which styles are headings, and which number format a list has."""

    def __init__(self, styles, numbering):
        self.styles = {}
        for style in styles.iter(_W + "style") if styles is not None else ():
            self.styles[style.get(_W + "styleId")] = style
        self.lists, abstract = {}, {}
        if numbering is None:
            return
        for one in numbering.iter(_W + "abstractNum"):
            abstract[one.get(_W + "abstractNumId")] = {
                level.get(_W + "ilvl"): _value(level.find(_W + "numFmt"))
                for level in one.iter(_W + "lvl")
            }
        for one in numbering.iter(_W + "num"):
            kept = abstract.get(_value(one.find(_W + "abstractNumId")), {})
            self.lists[one.get(_W + "numId")] = kept

    def _chain(self, identifier: str):
        seen = set()
        while identifier in self.styles and identifier not in seen:
            seen.add(identifier)
            style = self.styles[identifier]
            yield style
            identifier = _value(style.find(_W + "basedOn"))

    def level(self, properties: Optional[ET.Element]) -> Optional[int]:
        """0 for a title, 1.. for a heading, ``None`` for text."""
        if properties is None:
            return None
        identifier = _value(properties.find(_W + "pStyle"))
        outline = properties.find(_W + "outlineLvl")
        for style in self._chain(identifier):
            name = _value(style.find(_W + "name")).lower()
            if name == "title":
                return 0
            if match := re.fullmatch(r"heading (\d)", name):
                return int(match[1])
            if outline is None:
                outline = style.find(f"{_W}pPr/{_W}outlineLvl")
        if outline is None and (match := re.fullmatch(r"Heading(\d)", identifier)):
            return int(match[1])
        level = _value(outline)
        return int(level) + 1 if level.isdigit() and int(level) < 9 else None

    def item(self, properties: Optional[ET.Element]) -> Optional[tuple]:
        if properties is None:
            return None
        found = properties.find(_W + "numPr")
        for style in self._chain(_value(properties.find(_W + "pStyle"))):
            if found is None:
                found = style.find(f"{_W}pPr/{_W}numPr")
        if found is None or _value(found.find(_W + "numId")) in ("", "0"):
            return None
        depth = _value(found.find(_W + "ilvl")) or "0"
        kind = self.lists.get(_value(found.find(_W + "numId")), {}).get(depth, "")
        if kind == "none":
            return None
        return ("itemize" if kind in ("bullet", "") else "enumerate", int(depth))


#: Large operators of Word's equations.
_SUMS = {"∑": r"\sum", "∏": r"\prod", "∫": r"\int", "⋃": r"\bigcup", "⋂": r"\bigcap"}
_GREEK = dict(
    zip(
        "αβγδεζηθικλμνξπρστυφχψωΓΔΘΛΞΠΣΦΨΩ",
        r"\alpha \beta \gamma \delta \varepsilon \zeta \eta \theta \iota \kappa \lambda "
        r"\mu \nu \xi \pi \rho \sigma \tau \upsilon \varphi \chi \psi \omega \Gamma "
        r"\Delta \Theta \Lambda \Xi \Pi \Sigma \Phi \Psi \Omega".split(),
    )
)
_MATH = {
    **{letter: name + " " for letter, name in _GREEK.items()},
    "−": "-",
    "±": r"\pm ",
    "×": r"\times ",
    "·": r"\cdot ",
    "≤": r"\leq ",
    "≥": r"\geq ",
    "≠": r"\neq ",
    "≈": r"\approx ",
    "∞": r"\infty ",
    "∂": r"\partial ",
    "→": r"\to ",
    "∈": r"\in ",
}


class _Reader:
    def __init__(self, folder: Path):
        self.folder = folder / "word"
        self.lost: dict = {}
        document = self._xml("document.xml")
        if document is None or document.find(_W + "body") is None:
            raise ZipRefused("word_broken")
        self.body = document.find(_W + "body")
        self.styles = _Styles(self._xml("styles.xml"), self._xml("numbering.xml"))
        self.targets = {}
        for one in self._xml("_rels/document.xml.rels") or ():
            if one.get("TargetMode") != "External":
                self.targets[one.get("Id")] = one.get("Target", "")
        self.notes = {}
        for kind in ("footnote", "endnote"):
            root = self._xml(f"{kind}s.xml")
            for one in root if root is not None else ():
                self.notes[kind, one.get(_W + "id")] = one
        self.text_width = self._text_width()
        self.pictures: list = []

    def _xml(self, name: str) -> Optional[ET.Element]:
        path = self.folder / name
        if not path.is_file():
            return None
        data = path.read_bytes()
        # Word writes UTF-8 and none of these: the last two can make a small file
        # unpack without end, and in UTF-16 (with its NUL bytes) they are not seen.
        if any(sign in data for sign in (b"\x00", b"<!DOCTYPE", b"<!ENTITY")):
            raise ZipRefused("word_broken")
        try:
            return ET.fromstring(data)
        except (ET.ParseError, ValueError, LookupError) as error:
            raise ZipRefused("word_broken") from error

    def _text_width(self) -> int:
        size = self.body.find(f"{_W}sectPr/{_W}pgSz")
        margins = self.body.find(f"{_W}sectPr/{_W}pgMar")
        try:
            return max(
                int(size.get(_W + "w"))
                - int(margins.get(_W + "left"))
                - int(margins.get(_W + "right")),
                1000,
            )
        except (AttributeError, TypeError, ValueError):
            return _TEXT_WIDTH

    def _lose(self, kind: str) -> None:
        self.lost[kind] = self.lost.get(kind, 0) + 1

    # ------------------------------------------------------------ paragraphs

    def blocks(self, parent: ET.Element) -> list:
        found: list = []
        for child in parent:
            if child.tag == _W + "p":
                found += self._paragraph(child)
            elif child.tag == _W + "tbl":
                found.append(self._table(child))
            elif child.tag == _W + "sdt":
                content = child.find(_W + "sdtContent")
                found += self.blocks(content) if content is not None else []
            elif child.tag in (
                _W + "ins",
                _W + "moveTo",
                _W + "customXml",
                _W + "smartTag",
            ):
                found += self.blocks(child)
        return found

    def _paragraph(self, element: ET.Element) -> list:
        properties = element.find(_W + "pPr")
        self.pictures, boxes = [], []
        tex = _joined(self._pieces(element, boxes))
        paragraph = Paragraph(tex, self.styles.level(properties), None, self.pictures)
        if paragraph.level is None:
            paragraph.item = self.styles.item(properties)
        found = [paragraph] if tex or paragraph.pictures else []
        for box in boxes:
            self._lose("text_boxes")
            found += self.blocks(box)
        return found

    def _pieces(self, parent: ET.Element, boxes: list) -> list:
        """``(text, formats)`` of everything in a paragraph."""
        found: list = []
        for child in parent:
            tag = child.tag
            if tag == _W + "r":
                found += self._run(child, boxes)
            elif tag in (_M + "oMath", _M + "oMathPara"):
                shown = r"\[{}\]" if tag == _M + "oMathPara" else "${}$"
                math = self._math(child).strip()
                if math:
                    found.append((shown.replace("{}", math), ()))
            elif tag == _W + "sdt":
                content = child.find(_W + "sdtContent")
                found += self._pieces(content, boxes) if content is not None else []
            elif tag == _W + "del":
                self._lose("changes")
            elif tag in (_W + "ins", _W + "moveTo"):
                # Moved text stands in "moveTo"; its old place is "moveFrom".
                self._lose("changes")
                found += self._pieces(child, boxes)
            elif tag in (
                _W + "hyperlink",
                _W + "smartTag",
                _W + "customXml",
                _W + "fldSimple",
            ):
                found += self._pieces(child, boxes)
        return found

    def _run(self, run: ET.Element, boxes: list) -> list:
        properties = run.find(_W + "rPr")
        formats = []
        if properties is not None:
            if _on(properties.find(_W + "vanish")):
                return []
            place = _value(properties.find(_W + "vertAlign"))
            if place in ("superscript", "subscript"):
                formats.append(f"text{place}")
            if _on(properties.find(_W + "b")):
                formats.append("textbf")
            if _on(properties.find(_W + "i")):
                formats.append("textit")
        found = []
        for child in run:
            found += self._run_part(child, tuple(formats), boxes)
        return found

    def _run_part(self, child: ET.Element, formats: tuple, boxes: list) -> list:
        tag = child.tag
        if tag == _W + "t":
            return [(escape(child.text or ""), formats)]
        if tag in (_W + "tab", _W + "ptab"):
            return [(" ", formats)]
        if tag in (_W + "br", _W + "cr"):
            return [] if child.get(_W + "type") else [(r"\\", ())]
        if tag == _W + "noBreakHyphen":
            return [("-", formats)]
        if tag == _W + "sym":
            self._lose("symbols")
            return []
        if tag in (_W + "footnoteReference", _W + "endnoteReference"):
            note = self.notes.get(
                (tag[len(_W) : -len("Reference")], child.get(_W + "id"))
            )
            kept, self.pictures = self.pictures, []
            blocks = self.blocks(note) if note is not None else []
            self.pictures = kept
            text = " ".join(b.tex for b in blocks if isinstance(b, Paragraph)).strip()
            return [(rf"\footnote{{{text}}}", ())] if text else []
        if tag == _MC + "AlternateContent":
            chosen = child.find(_MC + "Choice")
            found = []
            for part in chosen if chosen is not None else ():
                found += self._run_part(part, formats, boxes)
            return found
        if tag in (_W + "drawing", _W + "pict", _W + "object"):
            self._drawing(child, boxes)
        return []

    def _drawing(self, drawing: ET.Element, boxes: list) -> None:
        inside = list(drawing.iter(_W + "txbxContent"))
        boxes += inside
        extent = drawing.find(f".//{_WP}extent")
        try:
            width = int(extent.get("cx")) / _EMU_PER_TWIP / self.text_width
        except (AttributeError, TypeError, ValueError):
            width = 1.0
        found = [b.get(_R + "embed") for b in drawing.iter(_A + "blip")]
        found += [b.get(_R + "id") for b in drawing.iter(_V + "imagedata")]
        for identifier in found:
            target = self.targets.get(identifier, "")
            base = self.folder.parent if target.startswith("/") else self.folder
            path = (base / target.lstrip("/")).resolve()
            if target and path.is_relative_to(self.folder.parent) and path.is_file():
                self.pictures.append(Picture(path, min(max(width, 0.05), 1.0)))
            else:
                self._lose("pictures")
        if not found and not inside:
            self._lose("drawings")

    # ----------------------------------------------------------------- tables

    def _table(self, table: ET.Element) -> Table:
        rows = []
        for row in table.iter(_W + "tr"):
            cells = []
            for cell in row.findall(_W + "tc"):
                properties = cell.find(_W + "tcPr")
                span, goes_on = 1, False
                if properties is not None:
                    span = int(_value(properties.find(_W + "gridSpan")) or 1)
                    merged = properties.find(_W + "vMerge")
                    goes_on = merged is not None and _value(merged) != "restart"
                texts = []
                for block in self.blocks(cell):
                    if isinstance(block, Table):
                        self._lose("tables_in_tables")
                    else:
                        texts.append(block.tex)
                        for _ in block.pictures:
                            self._lose("pictures")
                text = " ".join(filter(None, texts)).replace(r"\\", " ")
                cells.append(("" if goes_on else text, span))
            if cells:
                rows.append(cells)
        return Table(rows)

    # -------------------------------------------------------------- equations

    def _math(self, element: Optional[ET.Element]) -> str:
        return "" if element is None else "".join(map(self._math_part, element))

    def _math_part(self, part: ET.Element) -> str:
        name = part.tag[len(_M) :] if part.tag.startswith(_M) else ""

        def of(child: str) -> str:
            return self._math(part.find(_M + child))

        if name == "r":
            text = "".join(t.text or "" for t in part.iter(_M + "t"))
            return "".join(_MATH.get(ch) or ESCAPES.get(ch, ch) for ch in text)
        if name == "f":
            return rf"\frac{{{of('num')}}}{{{of('den')}}}"
        if name == "sSup":
            return f"{{{of('e')}}}^{{{of('sup')}}}"
        if name == "sSub":
            return f"{{{of('e')}}}_{{{of('sub')}}}"
        if name == "sSubSup":
            return f"{{{of('e')}}}_{{{of('sub')}}}^{{{of('sup')}}}"
        if name == "rad":
            degree = of("deg")
            return rf"\sqrt{f'[{degree}]' if degree else ''}{{{of('e')}}}"
        if name == "nary":
            sign = part.find(f"{_M}naryPr/{_M}chr")
            sign = "∫" if sign is None else sign.get(_M + "val", "∫")
            sub, sup = of("sub"), of("sup")
            limits = (f"_{{{sub}}}" if sub else "") + (f"^{{{sup}}}" if sup else "")
            return f"{_SUMS.get(sign, sign)}{limits} {of('e')}"
        if name == "d":
            marks = []
            for which, usual in (("begChr", "("), ("endChr", ")")):
                mark = part.find(f"{_M}dPr/{_M}{which}")
                shown = usual if mark is None else mark.get(_M + "val", usual)
                marks.append({"{": r"\{", "}": r"\}", "": "."}.get(shown, shown))
            inside = ", ".join(self._math(e) for e in part.findall(_M + "e"))
            return rf"\left{marks[0]}{inside}\right{marks[1]}"
        if name == "oMath":
            return self._math(part)
        if name.endswith("Pr") or not name:
            return ""
        self._lose("equations")
        return "".join(
            _MATH.get(c) or ESCAPES.get(c, c)
            for t in part.iter(_M + "t")
            for c in t.text or ""
        )


def _joined(pieces: list) -> str:
    """The pieces in one text; neighbours of one format share its command."""
    merged: list = []
    for text, formats in pieces:
        if merged and merged[-1][1] == formats:
            merged[-1][0] += text
        else:
            merged.append([text, formats])
    found = []
    for text, formats in merged:
        inside = text.strip()
        if formats and inside:
            lead = text[: len(text) - len(text.lstrip())]
            tail = text[len(text.rstrip()) :]
            for name in reversed(formats):
                inside = rf"\{name}{{{inside}}}"
            text = lead + inside + tail
        found.append(text)
    return re.sub(r"^(?:\\\\|\s)+|(?:\\\\|\s)+$", "", "".join(found))


def read_word(source, folder: Path) -> WordDocument:
    """The Word document ``source``, unpacked below the empty ``folder``.

    Raises :class:`ZipRefused`: with a code of its own for a file that is no
    .docx (an old .doc, a document with a password).
    """
    folder = Path(folder).resolve()
    try:
        unpack(source, folder)
    except ZipRefused as refused:
        if refused.code == "zip_unpacks_too_large":
            raise
        raise ZipRefused("word_broken") from refused
    reader = _Reader(folder)
    if any(folder.joinpath("word").glob("comments.xml")):
        reader._lose("comments")
    return WordDocument(reader.blocks(reader.body), reader.lost)


# EOF
