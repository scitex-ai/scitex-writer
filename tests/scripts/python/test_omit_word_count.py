"""The manuscript flattener safely omits a generated word-count block."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
COUNT_DIR = "./01_manuscript/contents/wordcounts"
LEGACY_SUMMARY = (
    rf"\readwordcount{{{COUNT_DIR}/figure_count.txt}} figures, "
    rf"\readwordcount{{{COUNT_DIR}/table_count.txt}} tables, "
    rf"\readwordcount{{{COUNT_DIR}/abstract_count.txt}} words for abstract, and "
    rf"\readwordcount{{{COUNT_DIR}/imrd_count.txt}} words for main text"
)
LEGACY_BREAKDOWN = (
    "("
    + ",\n".join(
        rf"\readwordcount{{{COUNT_DIR}/{section}_count.txt}} for {section}"
        for section in ("introduction", "methods", "results", "discussion")
    )
    + ")"
)


def flatten(project, count_block, omit=True):
    manuscript = project / "01_manuscript"
    manuscript.mkdir(exist_ok=True)
    base = manuscript / "base.tex"
    base.write_text(
        "\\documentclass{article}\n\\begin{document}\n"
        "Before the count.\n"
        + count_block
        + "\nAfter the count.\n"
        + rf"See \readwordcount{{{COUNT_DIR}/figure_count.txt}} figures."
        + "\n\\end{document}\n"
    )
    output = manuscript / "manuscript.tex"
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/python/compile_tex_structure.py"),
            str(base),
            str(output),
            "--quiet",
        ],
        cwd=project,
        env={**os.environ, "SCITEX_WRITER_OMIT_WORD_COUNT": str(omit).lower()},
        capture_output=True,
        text=True,
        timeout=10,
    )
    return result, output.read_text() if output.exists() else ""


def test_omits_current_template_include(tmp_path):
    # Arrange
    relative = Path("01_manuscript/contents/wordcount.tex")
    include = tmp_path / relative
    include.parent.mkdir(parents=True)
    include.write_bytes((ROOT / relative).read_bytes())
    # Act
    result, tex = flatten(tmp_path, rf"\input{{./{relative.with_suffix('')}}}")
    # Assert
    assert (
        result.returncode,
        "abstract_count.txt" in tex,
        "Before the count." in tex and "After the count." in tex,
        f"See \\readwordcount{{{COUNT_DIR}/figure_count.txt}} figures." in tex,
    ) == (0, False, True, True), result.stderr


@pytest.mark.parametrize(
    "count_block",
    [
        "\\begin{wordcount}\n" + LEGACY_SUMMARY + "\n\\end{wordcount}",
        "\\noindent\\small\n" + LEGACY_SUMMARY + "\n\\normalsize",
        "\\noindent\\small\n"
        + LEGACY_SUMMARY
        + "\n"
        + LEGACY_BREAKDOWN
        + "\n\\normalsize",
    ],
)
def test_omits_older_generated_inline_layouts(tmp_path, count_block):
    # Arrange
    expected = (0, False)
    # Act
    result, tex = flatten(tmp_path, count_block)
    # Assert
    assert (result.returncode, "words for abstract" in tex) == expected, result.stderr


def test_omits_the_count_line_of_a_japanese_version(tmp_path):
    # Arrange: the copy a translation is built in gets a count line of its own
    (tmp_path / ".writer-language").write_text("ja")
    relative = Path("01_manuscript/contents/wordcount.tex")
    include = tmp_path / relative
    include.parent.mkdir(parents=True)
    include.write_bytes((ROOT / relative).read_bytes())
    # Act
    result, tex = flatten(tmp_path, rf"\input{{./{relative.with_suffix('')}}}")
    # Assert
    assert (result.returncode, "abstract_count.txt" in tex) == (0, False), result.stderr


def test_rejects_custom_word_count_without_discarding_author_text(tmp_path):
    # Arrange
    custom = (
        "\\noindent\\small\n"
        + LEGACY_SUMMARY
        + "\nA note written by the author.\n\\normalsize"
    )
    # Act
    result, tex = flatten(tmp_path, custom)
    # Assert
    assert (
        result.returncode,
        "cannot safely omit a custom word-count" in result.stderr,
        "abstract_count.txt" in result.stderr,
        tex,
    ) == (1, True, True, ""), result.stderr


def test_leaves_counts_in_place_when_available(tmp_path):
    # Arrange
    count_block = "\\noindent\\small\n" + LEGACY_SUMMARY + "\n\\normalsize"
    # Act
    result, tex = flatten(tmp_path, count_block, omit=False)
    # Assert
    assert (result.returncode, LEGACY_SUMMARY in tex) == (0, True), result.stderr


def test_a_literal_filename_is_not_a_word_count_layout(tmp_path):
    # Arrange
    prose = r"See the generated file \verb|abstract_count.txt|."

    # Act
    result, tex = flatten(tmp_path, prose)

    # Assert
    assert (result.returncode, prose in tex) == (0, True), result.stderr


def test_rejects_a_multiline_openin_for_a_stale_count(tmp_path):
    # Arrange
    count = "\\newread\\countfile\n\\openin\\countfile\n"
    count += f"=./{COUNT_DIR}/abstract_count.txt\\relax"

    # Act
    result, _ = flatten(tmp_path, count)

    # Assert
    assert (result.returncode, "cannot safely omit" in result.stderr) == (1, True)


def test_rejects_a_count_reader_added_by_the_author_preamble(tmp_path):
    # Arrange
    shared = tmp_path / "00_shared"
    shared.mkdir()
    (shared / "preamble.tex").write_text(
        rf"\newcommand{{\oldtotal}}{{\readwordcount{{./{COUNT_DIR}/abstract_count.txt}}}}"
        + "\n"
    )

    # Act
    result, _ = flatten(tmp_path, r"\oldtotal")

    # Assert
    assert (result.returncode, "cannot safely omit" in result.stderr) == (1, True)
