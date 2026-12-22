#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_utils/test__latexdiff.py

r"""Tests for the ONE latexdiff backend + the diff-document signature block.

Real ``latexdiff`` runs on real ``.tex`` files under ``tmp_path``, and the signed
diff is compiled by a real ``pdflatex`` -- a diff document that does not compile
is not a diff document. No mocks.
"""

import os
import shutil
import subprocess

import pytest

from scitex_writer._utils import _latexdiff

_OLD = (
    "\\documentclass{article}\n\\begin{document}\nHello old world.\n\\end{document}\n"
)
_NEW = (
    "\\documentclass{article}\n\\begin{document}\n"
    "Hello brand new world.\n\\end{document}\n"
)


@pytest.fixture
def empty_path(tmp_path):
    """Point PATH at an EMPTY directory, so no binary resolves (real env seam)."""
    previous = os.environ.get("PATH", "")
    (tmp_path / "empty-bin").mkdir()
    os.environ["PATH"] = str(tmp_path / "empty-bin")
    try:
        yield os.environ["PATH"]
    finally:
        os.environ["PATH"] = previous


@pytest.fixture
def diffed(tmp_path):
    """A real latexdiff output of _OLD -> _NEW; return its path."""
    old = tmp_path / "old.tex"
    new = tmp_path / "new.tex"
    old.write_text(_OLD, encoding="utf-8")
    new.write_text(_NEW, encoding="utf-8")
    return _latexdiff.run_latexdiff(old, new, tmp_path / "diff.tex")


needs_latexdiff = pytest.mark.skipif(
    shutil.which("latexdiff") is None, reason="latexdiff not installed"
)


@needs_latexdiff
def test_labels_replace_file_paths_in_the_header(tmp_path):
    # Arrange: the old side is a temp-style path that must not reach the header.
    old = tmp_path / "tmpabc123.tex"
    new = tmp_path / "new.tex"
    old.write_text(_OLD, encoding="utf-8")
    new.write_text(_NEW, encoding="utf-8")
    # Act
    diff = _latexdiff.run_latexdiff(
        old,
        new,
        tmp_path / "diff.tex",
        old_label="abc1234:01_manuscript/manuscript.tex",
        new_label="def5678:01_manuscript/manuscript.tex",
    )
    # Assert
    assert str(tmp_path) not in diff.read_text(encoding="utf-8")


@needs_latexdiff
class TestRunLatexdiff:
    def test_diff_marks_added_text(self, diffed):
        # Arrange
        text = diffed.read_text(encoding="utf-8")
        # Act
        marked = "\\DIFadd" in text
        # Assert
        assert marked is True

    def test_diff_marks_deleted_text(self, diffed):
        # Arrange
        text = diffed.read_text(encoding="utf-8")
        # Act
        marked = "\\DIFdel" in text
        # Assert
        assert marked is True

    def test_diff_is_a_standalone_document(self, diffed):
        # Arrange
        text = diffed.read_text(encoding="utf-8")
        # Act
        standalone = _latexdiff.BEGIN_DOCUMENT in text
        # Assert
        assert standalone is True

    def test_empty_input_fails_loud(self, tmp_path):
        # Arrange
        old = tmp_path / "old.tex"
        new = tmp_path / "new.tex"
        old.write_text("", encoding="utf-8")
        new.write_text("", encoding="utf-8")
        # Act
        # Assert
        with pytest.raises(_latexdiff.LatexdiffFailedError, match="EMPTY document"):
            _latexdiff.run_latexdiff(old, new, tmp_path / "diff.tex")

    def test_fragment_input_yields_no_compilable_document(self, tmp_path):
        # Arrange -- latexdiff HAPPILY diffs bare fragments; the resulting file is
        # not a document, and the signature stage is what refuses it (below).
        old = tmp_path / "old.tex"
        new = tmp_path / "new.tex"
        old.write_text("just a fragment\n", encoding="utf-8")
        new.write_text("another fragment\n", encoding="utf-8")
        # Act
        diff = _latexdiff.run_latexdiff(old, new, tmp_path / "diff.tex")
        # Assert
        assert _latexdiff.BEGIN_DOCUMENT not in diff.read_text(encoding="utf-8")


def _diff_text(tmp_path, old, new):
    (tmp_path / "old.tex").write_text(old, encoding="utf-8")
    (tmp_path / "new.tex").write_text(new, encoding="utf-8")
    diff = _latexdiff.run_latexdiff(
        tmp_path / "old.tex", tmp_path / "new.tex", tmp_path / "diff.tex"
    )
    return diff.read_text(encoding="utf-8")


@needs_latexdiff
def test_a_begin_document_in_a_comment_does_not_end_the_preamble(tmp_path):
    # Arrange: SciTeX's own preamble says "overridable before \begin{document}"
    commented = "{article}\n%% set this before \\begin{document} (see docs)\n\\newcommand{\\x}{1}\n"
    old, new = (t.replace("{article}\n", commented) for t in (_OLD, _NEW))
    # Act
    text = _diff_text(tmp_path, old, new)
    # Assert
    assert text.index("\\newcommand{\\x}") < text.index(_latexdiff.BEGIN_DOCUMENT)


def test_an_escaped_percent_is_not_a_comment():
    # Arrange
    line = "\\newcommand{\\p}{5\\%}\\begin{document}"
    # Act
    kept = _latexdiff._hide_commented_begin(line)
    # Assert
    assert kept == line


@needs_latexdiff
def test_the_name_of_an_added_float_guard_is_not_marked_up(tmp_path):
    # Arrange: the guard around an end-block figure appears in the new version
    guard = "\\ifcsname scitexfigplaced@01\\endcsname\\else\nA figure.\n\\fi\n\\end{document}"
    new = _NEW.replace("\\end{document}", guard)
    # Act
    text = _diff_text(tmp_path, _OLD, new)
    # Assert
    assert "\\ifcsname scitexfigplaced@01\\endcsname" in text


def _with_claim(value, sentence):
    """A document that defines claim ``n_runs`` as ``value`` and holds ``sentence``."""
    return (
        "\\documentclass{article}\n\\makeatletter\n"
        "\\@namedef{v@claim@id@n_runs}{nruns}\n"
        "\\@namedef{v@claim@nruns@nature}{\\ifx\\a\\b\\hypertarget{x}{%s}\\else %s\\fi}\n"
        "\\makeatother\n\\begin{document}\n%s\n\\end{document}\n"
    ) % (value, value, sentence)


@needs_latexdiff
def test_an_edit_inside_a_registered_sentence_is_marked(tmp_path):
    # Arrange
    old = _with_claim("12", "\\sclaim{s}{n_runs}{Recall was high in every run.}")
    new = old.replace("every run", "most runs")
    # Act
    text = _diff_text(tmp_path, old, new)
    # Assert
    assert "\\DIFdel{every run}" in text


@needs_latexdiff
def test_registered_sentences_carry_no_underline_of_their_own(tmp_path):
    # Arrange: a long addition in an underlined sentence could not be broken
    doc = _with_claim("12", "\\sclaim{s}{n_runs}{Recall was high.}")
    # Act
    preamble = _diff_text(tmp_path, doc, doc).split(_latexdiff.BEGIN_DOCUMENT)[0]
    # Assert
    assert "\\renewcommand{\\sclaim}[3]{#3}" in preamble


@needs_latexdiff
def test_a_changed_value_of_the_same_claim_is_marked(tmp_path):
    # Arrange: the sentence is identical; only the claim's value moved
    sentence = "We made \\vclaim{n_runs} runs."
    # Act
    text = _diff_text(tmp_path, _with_claim("12", sentence), _with_claim("15", sentence))
    # Assert
    assert "\\DIFdel{12" in text and "\\DIFadd{\\vclaim{n_runs}" in text


@needs_latexdiff
def test_an_unchanged_value_is_not_marked(tmp_path):
    # Arrange
    doc = _with_claim("12", "We made \\vclaim{n_runs} runs.")
    # Act
    body = _diff_text(tmp_path, doc, doc).split(_latexdiff.BEGIN_DOCUMENT)[1]
    # Assert
    assert "\\DIF" not in body


@needs_latexdiff
def test_the_bibliography_can_be_found_from_the_output_directory(tmp_path):
    # Arrange: the supplement names its bibliography with a leading "./"
    bib = "\\bibliography{./02_supplementary/contents/bibliography}\n\\end{document}"
    old, new = (t.replace("\\end{document}", bib) for t in (_OLD, _NEW))
    # Act
    text = _diff_text(tmp_path, old, new)
    # Assert
    assert "\\bibliography{02_supplementary/contents/bibliography}" in text


def _tall_table(rows):
    lines = "".join(f"row {i} & {i} \\\\\n" for i in range(rows))
    return (
        "\\documentclass{article}\n\\usepackage{graphicx}\n\\begin{document}\n"
        "\\begin{table}\n\\caption{T}\n\\begin{tabular}{ll}\n"
        + lines
        + "\\end{tabular}\n\\end{table}\n\\end{document}\n"
    )


@needs_latexdiff
@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not installed")
def test_a_table_taller_than_the_page_is_scaled_to_fit(tmp_path):
    # Arrange: 80 rows do not fit one page, and a float cannot break
    _diff_text(tmp_path, _tall_table(79), _tall_table(80))
    # Act
    log = subprocess.run(
        ["pdflatex", "-interaction=nonstopmode", "diff.tex"],
        cwd=tmp_path, capture_output=True, text=True, check=False,
    ).stdout  # fmt: skip
    # Assert
    assert "Output written" in log and "Float too large" not in log


@needs_latexdiff
def test_a_table_whose_last_row_changed_is_boxed(tmp_path):
    # Arrange: latexdiff writes its mark in front of \end{tabular}
    old, new = _tall_table(3), _tall_table(4)
    # Act
    text = _diff_text(tmp_path, old, new)
    # Assert
    assert "\\end{tabular}%\n\\end{lrbox}\\scitexdifffit" in text


def test_a_table_inside_a_cell_is_not_boxed_on_its_own():
    # Arrange
    inner = "\\begin{tabular}{l}b\\end{tabular}"
    body = "\\begin{tabular}{l}a " + inner + "\\end{tabular}"
    # Act
    spans = _latexdiff._outer_tables(body)
    # Assert
    assert spans == [(0, len(body))]


@needs_latexdiff
def test_without_graphicx_tables_are_left_alone(tmp_path):
    # Arrange
    doc = _tall_table(3).replace("\\usepackage{graphicx}\n", "")
    # Act
    text = _diff_text(tmp_path, doc, doc)
    # Assert
    assert "scitexdifffit" not in text


@needs_latexdiff
def test_a_table_is_boxed_so_that_it_can_be_scaled(tmp_path):
    # Arrange
    doc = _tall_table(3)
    # Act
    text = _diff_text(tmp_path, doc, doc)
    # Assert
    assert "\\end{tabular}%\n\\end{lrbox}\\scitexdifffit" in text


@needs_latexdiff
class TestAddSignature:
    def test_signature_records_the_compared_versions(self, diffed):
        # Arrange
        _latexdiff.add_signature(diffed, "aaaaaaa", "bbbbbbb", doc_type="manuscript")
        # Act
        text = diffed.read_text(encoding="utf-8")
        # Assert
        assert "%% Comparison: vaaaaaaa → vbbbbbbb" in text

    def test_signature_lands_before_begin_document(self, diffed):
        # Arrange
        _latexdiff.add_signature(diffed, "aaaaaaa", "bbbbbbb")
        text = diffed.read_text(encoding="utf-8")
        # Act
        signature_first = text.index("\\fancypagestyle{diffstyle}") < text.index(
            _latexdiff.BEGIN_DOCUMENT
        )
        # Assert
        assert signature_first is True

    def test_typeset_header_uses_math_arrow_not_unicode(self, diffed):
        # Arrange
        _latexdiff.add_signature(diffed, "aaaaaaa", "bbbbbbb")
        text = diffed.read_text(encoding="utf-8")
        # Act
        header = [ln for ln in text.splitlines() if "\\fancyhead[L]" in ln][0]
        # Assert
        assert "$\\rightarrow$" in header

    def test_signature_records_the_document_type(self, diffed):
        # Arrange
        _latexdiff.add_signature(diffed, "aaaaaaa", "bbbbbbb", doc_type="supplementary")
        # Act
        text = diffed.read_text(encoding="utf-8")
        # Assert
        assert "%% Document: supplementary" in text

    def test_fragment_without_begin_document_fails_loud(self, tmp_path):
        # Arrange
        fragment = tmp_path / "fragment.tex"
        fragment.write_text("\\section{Nope}\n", encoding="utf-8")
        # Act
        # Assert
        with pytest.raises(_latexdiff.LatexdiffFailedError, match="not a standalone"):
            _latexdiff.add_signature(fragment, "a", "b")


class TestFailLoud:
    def test_missing_latexdiff_raises_install_hint(self, empty_path):
        # Arrange
        # (``empty_path`` points PATH at an empty dir for the duration.)
        # Act
        # Assert
        with pytest.raises(
            _latexdiff.LatexdiffUnavailableError, match="apt-get install latexdiff"
        ):
            _latexdiff.require_latexdiff()


@pytest.mark.skipif(
    shutil.which("latexdiff") is None or shutil.which("pdflatex") is None,
    reason="latexdiff and pdflatex are both required",
)
class TestRealCompile:
    def test_signed_diff_document_compiles_to_pdf(self, tmp_path, diffed):
        # Arrange
        _latexdiff.add_signature(diffed, "aaaaaaa", "bbbbbbb", author="Tester")
        # Act
        subprocess.run(
            ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", diffed.name],
            cwd=tmp_path,
            capture_output=True,
            check=True,
        )
        # Assert
        assert (tmp_path / "diff.pdf").exists()
