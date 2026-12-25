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
_SAID = "numbers in \\num, \\SI, \\qty and S columns are printed with three figures"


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


@pytest.mark.parametrize(
    "results",
    [
        "We saw \\num{12345} mice.",
        "They got \\SI{1234.5}{mg}.",
        "They got \\qty[per-mode=symbol]{1234.5}{\\mg}.",
        "\\begin{tabular}{@{}l S[table-format=2.3] r@{}} a & {1} & b \\\\ \\end{tabular}",
        "\\begin{tabular}{\\textwidth}{lS} a & 1 \\\\ \\end{tabular}",
    ],
)
def test_a_paper_whose_numbers_are_rounded_is_told(tmp_path, results):
    # Arrange
    expected = [_SAID, _STYLE, "scitex-writer update-project --yes"]
    # Act
    said = _compile(tmp_path, results)
    # Assert
    assert said.count(_SAID) == 1 and all(part in said for part in expected)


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
