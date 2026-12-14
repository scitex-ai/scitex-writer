#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_mcp/handlers/test__sentence_claims.py
# Test file for: src/scitex_writer/_mcp/handlers/_sentence_claims.py

r"""Finding ``\sclaim`` calls and their supports in LaTeX sources (pure)."""

import shutil
from pathlib import Path

import pytest

from scitex_writer._mcp.handlers._claim_supports import normalize_supports
from scitex_writer._mcp.handlers._sentence_claims import (
    automatic_supports,
    problems,
    scan_citations,
    scan_project,
    scan_text,
    sentence_claim_specs,
)

_FILE = Path("results.tex")


def test_the_three_arguments_are_read_with_nested_braces():
    # Arrange
    text = "\\sclaim{c}{a}{Hence {\\bf bold} \\vclaim{x} holds.}\n"
    # Act
    (claim,) = scan_text(text, _FILE)
    # Assert
    assert (claim.claim_id, claim.text) == ("c", "Hence {\\bf bold} \\vclaim{x} holds.")


def test_supports_are_listed_then_automatic_each_once():
    # Arrange
    text = "\\sclaim{c}{ x , y }{A \\vclaim{x} and \\clewval{z} \\citep[p.~3]{k1,k2}.}"
    # Act
    (claim,) = scan_text(text, _FILE)
    # Assert
    assert claim.supports == ["x", "y", "z", "cite:k1", "cite:k2"]


def test_cite_variants_and_styled_vclaims_are_found():
    # Arrange
    text = "\\vclaim[apa]{s} \\citet{a} \\cite*{b} \\clewcite{c}"
    # Act
    found = automatic_supports(text)
    # Assert
    assert found == ["s", "cite:a", "cite:b", "cite:c"]


def test_a_commented_sclaim_is_ignored():
    # Arrange
    text = "% \\sclaim{c}{a}{Not here.}\nText with 50\\% and \\sclaim{d}{a}{Here.}\n"
    # Act
    ids = [c.claim_id for c in scan_text(text, _FILE)]
    # Assert
    assert ids == ["d"]


def test_the_line_is_the_line_of_the_call():
    # Arrange
    text = "a\nb\n\\sclaim{c}{a}\n  {Spans\n two lines.}\n"
    # Act
    (claim,) = scan_text(text, _FILE)
    # Assert
    assert (claim.line, claim.text) == (3, "Spans two lines.")


def test_a_longer_macro_name_is_not_an_sclaim():
    # Arrange
    text = "\\sclaimx{c}{a}{b}"
    # Act
    found = scan_text(text, _FILE)
    # Assert
    assert found == []


def test_an_sclaim_resting_on_nothing_is_a_problem():
    # Arrange
    claims = scan_text("\\sclaim{bare}{}{A plain sentence.}", _FILE)
    # Act
    found = problems(claims)
    # Assert
    assert len(found) == 1 and "\\sclaim{bare} rests on nothing" in found[0]


def test_an_sclaim_with_only_automatic_supports_is_not_a_problem():
    # Arrange
    claims = scan_text("\\sclaim{c}{}{As \\cite{k} showed.}", _FILE)
    # Act
    found = problems(claims)
    # Assert
    assert found == []


def test_one_id_for_two_sentences_is_a_problem():
    # Arrange
    claims = scan_text("\\sclaim{c}{a}{One.} \\sclaim{c}{a}{Two.}", _FILE)
    # Act
    found = problems(claims)
    # Assert
    assert len(found) == 1 and "also used for a different sentence" in found[0]


def test_specs_leave_out_unregistrable_calls():
    # Arrange
    claims = scan_text("\\sclaim{bare}{}{No.} \\sclaim{ok}{a}{Yes.}", _FILE)
    # Act
    specs = sentence_claim_specs(claims)
    # Assert
    assert [(s["claim_id"], s["claim_type"], s["supports"]) for s in specs] == [
        ("ok", "sentence", ["a"])
    ]


def test_scan_project_reads_the_contents_directories(tmp_path):
    # Arrange
    contents = tmp_path / "01_manuscript" / "contents"
    contents.mkdir(parents=True)
    (contents / "results.tex").write_text("\\sclaim{c}{a}{Yes.}\n", encoding="utf-8")
    # Act
    ids = [c.claim_id for c in scan_project(tmp_path)]
    # Assert
    assert ids == ["c"]


def test_supports_given_as_a_comma_string_are_split():
    # Arrange
    given = "auc, cite:Smith2020,auc"
    # Act
    entries = normalize_supports(given)
    # Assert
    assert entries == ["auc", "cite:Smith2020"]


def test_a_non_string_support_is_refused():
    # Arrange
    given = ["auc", 3]
    # Act
    try:
        normalize_supports(given)
        raised = False
    except TypeError:
        raised = True
    # Assert
    assert raised


def test_a_style_file_defining_a_cite_macro_cites_nothing(tmp_path):
    # Arrange: a revision's style file defines \clewcite around \cite{#1}.
    contents = tmp_path / "03_revision" / "contents"
    (contents / "latex_styles").mkdir(parents=True)
    (contents / "latex_styles" / "marks.tex").write_text(
        "\\NewDocumentCommand \\clewcite { m } {\n  \\cite {#1}\n}\n",
        encoding="utf-8",
    )
    (contents / "intro.tex").write_text("As shown~\\cite{Doe2020}.\n", encoding="utf-8")
    # Act
    keys = [c.key for c in scan_citations(tmp_path)]
    # Assert
    assert keys == ["Doe2020"]


def test_a_macro_parameter_is_never_a_cite_key(tmp_path):
    # Arrange
    contents = tmp_path / "01_manuscript" / "contents"
    contents.mkdir(parents=True)
    (contents / "macros.tex").write_text(
        "\\newcommand{\\mycite}[1]{\\citep{#1}}\nSee~\\citep{Roe2021}.\n",
        encoding="utf-8",
    )
    # Act
    keys = [c.key for c in scan_citations(tmp_path)]
    # Assert
    assert keys == ["Roe2021"]


# ---------------------------------------------------------------------------
# The writer's own style files, copied into every document and workspace
# layout, never yield cite keys, sentence claims or claim call sites.
# ---------------------------------------------------------------------------

_REPO = Path(__file__).resolve().parents[4]
_DOCS = ("01_manuscript", "02_supplementary", "03_revision")
#: A plain project, and a writer workspace nested in its project.
_LAYOUTS = (".", ".scitex/writer")


def _workspace_with_style_copies(tmp_path, layout):
    """Each document holds a REAL copy of the template's style files (as an
    older project or a nested workspace does), plus one real citation."""
    ws = tmp_path / layout
    for doc in _DOCS:
        contents = ws / doc / "contents"
        shutil.copytree(_REPO / "00_shared" / "latex_styles", contents / "latex_styles")
        (contents / "intro.tex").write_text(
            "As shown~\\cite{Doe2020}.\n", encoding="utf-8"
        )
    return ws


@pytest.mark.parametrize("layout", _LAYOUTS)
def test_style_copies_in_every_document_cite_nothing(tmp_path, layout):
    # Arrange
    ws = _workspace_with_style_copies(tmp_path, layout)
    # Act
    keys = sorted(c.key for c in scan_citations(ws))
    # Assert: the revision's (and every other) clew_presentation.tex copy
    # yields neither `m` nor `#1`
    assert keys == ["Doe2020"]


@pytest.mark.parametrize("layout", _LAYOUTS)
def test_style_copies_in_every_document_hold_no_sentence_claim(tmp_path, layout):
    # Arrange
    ws = _workspace_with_style_copies(tmp_path, layout)
    # Act
    claims = scan_project(ws)
    # Assert
    assert claims == []


@pytest.mark.parametrize("layout", _LAYOUTS)
def test_style_copies_in_every_document_hold_no_claim_call_site(tmp_path, layout):
    # Arrange
    from scitex_writer._mcp.handlers._claim_locate import index_call_sites

    ws = _workspace_with_style_copies(tmp_path, layout)
    # Act
    in_styles = [
        cid for cid, (tex, _) in index_call_sites(ws).items()
        if "latex_styles" in tex.parts
    ]  # fmt: skip
    # Assert
    assert in_styles == []


def test_a_revision_style_copy_is_never_a_citation_location(tmp_path):
    # Arrange: the NeuroVista case (a nested workspace's revision copy)
    ws = _workspace_with_style_copies(tmp_path, ".scitex/writer")
    # Act
    files = {c.file.relative_to(ws).as_posix() for c in scan_citations(ws)}
    # Assert
    assert files == {"01_manuscript/contents/intro.tex"}


# EOF
