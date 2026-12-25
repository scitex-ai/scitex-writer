"""``\\scitexfig`` in the supplement prints the supplement's figure, in a real PDF."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.skipif(
    shutil.which("pdflatex") is None or shutil.which("pdftotext") is None,
    reason="needs pdflatex and pdftotext",
)


def _between(text, start, end):
    return text[text.index(start) : text.index(end)]


def _text_of_supplement(tmp_path, macro, kind):
    """Typeset the macros as the shipped base.tex and formatting.tex define them."""
    for doc in ("01_manuscript", "02_supplementary"):
        folder = tmp_path / doc / "contents" / kind / "compiled/_placeable"
        folder.mkdir(parents=True)
        (folder / "03.tex").write_text(f"Printed from {doc[3:]}.\n")
    base = (ROOT / "02_supplementary/base.tex").read_text()
    settings = _between(base, "\\UseRawInputEncoding", "\\input{./00_shared/journal_name}")
    own = "\n".join(line for line in settings.splitlines() if "\\input{" not in line)
    shared = (ROOT / "00_shared/latex_styles/formatting.tex").read_text()
    macros = _between(shared, "%% --- Controlled inline figure", "%% --- Inline citation-ver")
    (tmp_path / "t.tex").write_text(
        f"\\documentclass{{article}}\n{own}\n{macros}\n"
        f"\\begin{{document}}\n{macro}{{03}}\n\\end{{document}}\n"
    )
    subprocess.run(
        ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "t.tex"],
        cwd=tmp_path, capture_output=True, check=True,
    )
    return subprocess.run(
        ["pdftotext", "t.pdf", "-"], cwd=tmp_path, capture_output=True, text=True, check=True
    ).stdout


def test_inline_figure_is_the_supplements_own(tmp_path):
    # Arrange
    macro = "\\scitexfig"
    # Act
    text = _text_of_supplement(tmp_path, macro, "figures")
    # Assert
    assert "Printed from supplementary." in text


def test_inline_table_is_the_supplements_own(tmp_path):
    # Arrange
    macro = "\\scitextab"
    # Act
    text = _text_of_supplement(tmp_path, macro, "tables")
    # Assert
    assert "Printed from supplementary." in text
