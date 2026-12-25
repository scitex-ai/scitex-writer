#!/usr/bin/env python3
# File: tests/scripts/python/test__rounded_numbers.py

r"""A project that still rounds its numbers is told so by the compile."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[3]
_OLD = "\\sisetup{round-mode=figures,round-precision=3}"
_STYLE = "00_shared/latex_styles/packages.tex"
_SAID = "This PDF shows numbers differently from your text"


def _compile(tmp_path, results, line=_OLD, preamble=""):
    """Flatten the template with this line in its packages.tex; its messages."""
    for part in ("00_shared", "01_manuscript"):
        shutil.copytree(_REPO / part, tmp_path / part, symlinks=True)
    style = tmp_path / _STYLE
    text = style.read_text(encoding="utf-8")
    current = "\n\\sisetup{round-mode=none}\n"
    assert text.count(current) == 1
    style.write_text(text.replace(current, f"\n{line}\n"), encoding="utf-8")
    (tmp_path / "00_shared/preamble.tex").write_text(preamble, encoding="utf-8")
    (tmp_path / "01_manuscript/contents/results.tex").write_text(
        f"\\section{{Results}}\n{results}\n", encoding="utf-8"
    )
    before = style.read_bytes()
    done = subprocess.run(
        [sys.executable, str(_REPO / "scripts/python/compile_tex_structure.py"),
         "01_manuscript/base.tex", "01_manuscript/manuscript.tex", "--quiet"],
        cwd=tmp_path, capture_output=True, text=True,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    assert style.read_bytes() == before
    return done.stderr


def test_a_changed_number_is_named_with_the_repair(tmp_path):
    # Arrange
    results = "We saw \\num{12345} mice."
    # Act
    said = _compile(tmp_path, results)
    # Assert
    expected = [
        _SAID, "contents/results.tex:2  12345 is printed as 12 300",
        f"{_STYLE} is of an older writer", "scitex-writer update-project --yes",
    ]  # fmt: skip
    assert [part for part in expected if part not in said] == []


def test_ten_numbers_are_named_and_all_are_in_a_file(tmp_path):
    # Arrange
    results = "\n".join(f"\\num{{{number}}}" for number in range(12341, 12356))
    # Act
    said = _compile(tmp_path, results)
    # Assert
    everything = (tmp_path / "01_manuscript/logs/printed_numbers.txt").read_text()
    named = [text.count(" is printed as ") for text in (said, everything)]
    assert (named, "and 5 more" in said, "check-printed-numbers" in said) == (
        [10, 15], True, True,
    )  # fmt: skip


def test_added_zeros_alone_are_one_line(tmp_path):
    # Arrange
    results = "\\num{5} and \\num{7}"
    # Act
    said = _compile(tmp_path, results)
    # Assert
    (line,) = [line for line in said.splitlines() if "WARN: 2 number(s)" in line]
    assert "(5 as 5.00)" in line and _SAID not in said


def test_a_comma_for_thousands_is_named_in_a_new_project(tmp_path):
    # Arrange
    current = "\\sisetup{round-mode=none}"
    # Act
    said = _compile(tmp_path, "\\num{1,234}", line=current)
    # Assert
    assert (
        "1,234 is printed as 1.234: siunitx reads the comma as a decimal point. "
        "Write \\num{1234}." in said
    ) and "older writer" not in said


@pytest.mark.parametrize(
    "case",
    [
        {"results": "We saw 12345 mice, 5 with STEMI."},
        {"results": "Done. % \\num{12345}"},
        {"results": "\\begin{tabular}{lp{3cm}} S & \\textbf{S} \\\\ \\end{tabular}"},
        {"results": "\\num{12345}", "line": "\\sisetup{round-mode=none}"},
        {"results": "\\num{12345}", "preamble": "\\sisetup{round-mode=none}\n"},
    ],
    ids=["no command", "comment", "other table", "current file", "own choice"],
)
def test_another_paper_is_not(tmp_path, case):
    # Arrange
    unwanted = _SAID
    # Act
    said = _compile(tmp_path, **case)
    # Assert
    assert unwanted not in said


# EOF
