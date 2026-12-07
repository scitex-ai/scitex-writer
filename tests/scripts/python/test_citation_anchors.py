#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: scripts/python/_citation_anchors.py
#
# The anchors file says where each citation mark is printed: hyperref makes
# every \cite mark a link to the named destination "cite.<key>". The fixture
# is a real PDF written with pypdf carrying such link annotations (both the
# /A /GoTo form pdfTeX writes and a direct /Dest), no LaTeX needed.

import sys
from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject,
    DictionaryObject,
    FloatObject,
    NameObject,
    TextStringObject,
)

ROOT_DIR = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

from _citation_anchors import build_citations  # noqa: E402


def _link(rect, dest, *, goto=True):
    link = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Link"),
            NameObject("/Rect"): ArrayObject(FloatObject(v) for v in rect),
        }
    )
    if goto:
        link[NameObject("/A")] = DictionaryObject(
            {
                NameObject("/S"): NameObject("/GoTo"),
                NameObject("/D"): TextStringObject(dest),
            }
        )
    else:
        link[NameObject("/Dest")] = TextStringObject(dest)
    return link


@pytest.fixture
def pdf(tmp_path):
    writer = PdfWriter()
    for _ in range(2):
        writer.add_blank_page(width=612, height=792)
    pages = writer.pages
    pages[0][NameObject("/Annots")] = ArrayObject(
        [
            writer._add_object(_link([100, 700, 120, 710], "cite.good2013")),
            writer._add_object(_link([50, 50, 60, 60], "section.1")),
        ]
    )
    pages[1][NameObject("/Annots")] = ArrayObject(
        [
            writer._add_object(
                _link([130, 600, 110, 590], "cite.good2013", goto=False)
            ),
            writer._add_object(_link([200, 500, 240, 510], "cite.nodoi2020")),
        ]
    )
    path = tmp_path / "manuscript.pdf"
    with path.open("wb") as stream:
        writer.write(stream)
    return path


def test_every_cited_key_gets_an_anchor(pdf):
    # Arrange
    # Act
    citations = build_citations(pdf)
    # Assert
    assert sorted(citations) == ["good2013", "nodoi2020"]


def test_anchor_is_the_first_mark_in_page_order(pdf):
    # Arrange
    # Act
    anchor = build_citations(pdf)["good2013"]
    # Assert
    assert (anchor["kind"], anchor["page"], anchor["bbox"]) == (
        "citation",
        1,
        [100.0, 700.0, 120.0, 710.0],
    )


def test_every_mark_is_an_occurrence_with_a_normalised_box(pdf):
    # Arrange
    # Act
    occurrences = build_citations(pdf)["good2013"]["occurrences"]
    # Assert
    assert occurrences == [
        {"page": 1, "bbox": [100.0, 700.0, 120.0, 710.0]},
        {"page": 2, "bbox": [110.0, 590.0, 130.0, 600.0]},
    ]


def test_unreadable_pdf_has_no_citation_anchors(tmp_path):
    # Arrange
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"not a pdf")
    # Act
    citations = build_citations(broken)
    # Assert
    assert citations == {}


# EOF
