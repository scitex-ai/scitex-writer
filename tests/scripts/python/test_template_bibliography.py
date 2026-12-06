#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: 00_shared/bib_files/bibliography.bib (the template bibliography)
#
# Dog-food 2026-12-06: the template shipped two invented DOIs
# (10.1234/example.2020, 10.1234/method.2019). Every new project inherited
# citations that the citation-trust check correctly flags as not real.

import re
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

from check_citations import extract_cited_keys, iter_bib_entries  # noqa: E402

_BIB = ROOT_DIR / "00_shared" / "bib_files" / "bibliography.bib"
_INIT = ROOT_DIR / "scripts" / "shell" / "initialize_contents.sh"
#: The template's references, each checked against CrossRef when it was added.
_VERIFIED_DOIS = {
    "Wilkinson2016FAIR": "10.1038/sdata.2016.18",
    "Virtanen2020SciPy": "10.1038/s41592-019-0686-2",
}


def _entries(text):
    return dict(iter_bib_entries(text))


def test_template_dois_are_the_verified_ones():
    # Arrange
    entries = _entries(_BIB.read_text())
    # Act
    dois = {key: fields.get("doi") for key, fields in entries.items()}
    # Assert
    assert dois == _VERIFIED_DOIS


def test_initialize_contents_writes_the_same_bibliography():
    # Arrange
    text = _INIT.read_text()
    # Act
    dois = {key: f.get("doi") for key, f in _entries(text).items()}
    # Assert
    assert dois == _VERIFIED_DOIS


def test_no_template_source_cites_a_key_missing_from_the_bibliography():
    # Arrange
    contents = ROOT_DIR / "01_manuscript" / "contents"
    tex = "\n".join(p.read_text() for p in sorted(contents.glob("*.tex")))
    # Act
    missing = extract_cited_keys(tex) - set(_entries(_BIB.read_text()))
    # Assert
    assert missing == set()


def test_no_placeholder_doi_prefix_remains_in_shipped_sources():
    # Arrange
    shipped = [_BIB, _INIT]
    # Act
    hits = [p.name for p in shipped if re.search(r"10\.1234/", p.read_text())]
    # Assert
    assert hits == []


# EOF
