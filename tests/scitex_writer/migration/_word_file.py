#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/migration/_word_file.py

"""Small Word files for the tests, made as Word makes them: a ZIP of XML."""

import io
import zipfile
from xml.sax.saxutils import escape

_NAMESPACES = (
    'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" '
    'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"'
)
_RELATIONS = (
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId9" Type="image" Target="media/image1.png"/></Relationships>'
)


def run(text, properties=""):
    return (
        f"<w:r><w:rPr>{properties}</w:rPr>"
        f'<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'
    )


def paragraph(content="", style=""):
    if not content.startswith("<"):
        content = run(content)
    properties = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{properties}{content}</w:p>"


def table(*rows):
    def cell(text):
        return f"<w:tc>{paragraph(text)}</w:tc>"

    return (
        "<w:tbl>"
        + "".join(f"<w:tr>{''.join(map(cell, row))}</w:tr>" for row in rows)
        + "</w:tbl>"
    )


PICTURE = (
    '<w:r><w:drawing><wp:inline><wp:extent cx="2879725" cy="100"/>'
    '<a:blip r:embed="rId9"/></wp:inline></w:drawing></w:r>'
)


def word_file(*blocks) -> io.BytesIO:
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr(
            "word/document.xml",
            f'<?xml version="1.0" encoding="UTF-8"?><w:document {_NAMESPACES}>'
            f"<w:body>{''.join(blocks)}</w:body></w:document>",
        )
        archive.writestr("word/_rels/document.xml.rels", _RELATIONS)
        archive.writestr("word/media/image1.png", b"\x89PNG")
    stream.seek(0)
    return stream


def japanese_paper() -> io.BytesIO:
    """An invented paper: names in one line, a table, typed references."""
    return word_file(
        paragraph("睡眠と反応時間の関連：予備的研究", "Title"),
        paragraph("例示 一郎¹、見本 二郎²　¹架空大学 医学部　²見本病院"),
        paragraph("要旨", "Heading1"),
        paragraph("睡眠が短いほど反応は遅かった。"),
        paragraph("緒言", "Heading1"),
        paragraph("睡眠は反応に影響する [1]。装置は簡便である [2]。"),
        paragraph("方法", "Heading1"),
        paragraph("成人 30 名を対象とした。"),
        paragraph("結果", "Heading1"),
        paragraph("表 1 に値を示す。相関がみられた（ρ = −0.41、p < 0.05）。"),
        paragraph("考察", "Heading1"),
        paragraph("例数が少ない。"),
        paragraph("表 1　睡眠と反応時間（平均 ± 標準偏差）"),
        table(["", "短い群", "長い群"], ["反応（ms）", "312 ± 20", "287 ± 18"]),
        paragraph("文献", "Heading1"),
        paragraph("1. 例示 一郎. 睡眠（架空の文献）. 架空誌 2020; 1: 1-5."),
        paragraph("2. 見本 二郎. 装置（架空の文献）. 架空誌 2021; 2: 10-14."),
    )


# EOF
