"""A "Tables"/"Figures" heading is printed only when there is something under it."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[3]
_CASES = [
    (doc, name)
    for doc in ("01_manuscript", "02_supplementary")
    for name in ("Tables", "Figures")
]


def _heading_block(doc: str, name: str) -> str:
    """The template's lines from the heading macro up to the input of the list."""
    text = (_REPO_ROOT / doc / "base.tex").read_text()
    final = rf"\input{{./{doc}/contents/{name.lower()}/compiled/FINAL}}"
    start = text.index(rf"\def\scitexend{name.lower()}")
    return text[start : text.index(final) + len(final)]


def _headings(tmp_path: Path, doc: str, name: str, empty: bool) -> int:
    """Compile the block; return how many headings TeX wrote to the outline."""
    if shutil.which("pdflatex") is None:
        pytest.skip("pdflatex is not installed")
    compiled = tmp_path / doc / "contents" / name.lower() / "compiled"
    compiled.mkdir(parents=True)
    # what the pipeline writes: nothing, or the call of the heading macro and the float
    entry = rf"\csname scitexend{name.lower()}\endcsname content" + "\n"
    (compiled / "FINAL.tex").write_text("%% none\n" if empty else entry * 2)
    (tmp_path / "t.tex").write_text(
        "\\documentclass{article}\\usepackage{hyperref}\\begin{document}\n"
        + _heading_block(doc, name)
        + "\n\\end{document}\n"
    )
    subprocess.run(
        ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "t.tex"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    return len(re.findall(rf"newlabel{{{name.lower()}}}", (tmp_path / "t.aux").read_text()))


@pytest.mark.parametrize("doc, name", _CASES)
def test_no_heading_without_tables_or_figures(tmp_path, doc, name):
    # Arrange
    empty = True
    # Act
    n = _headings(tmp_path, doc, name, empty)
    # Assert
    assert n == 0


@pytest.mark.parametrize("doc, name", _CASES)
def test_heading_when_there_are_tables_or_figures(tmp_path, doc, name):
    # Arrange
    empty = False
    # Act
    n = _headings(tmp_path, doc, name, empty)
    # Assert
    assert n == 1
