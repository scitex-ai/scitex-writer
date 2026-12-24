"""Which program a document is compiled with: read from its own marker line."""

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[5]
MODULE = ROOT / "scripts/shell/modules/latex_program.src"


@pytest.mark.parametrize(
    ("first_line", "needs"),
    [
        ("% !TeX program = xelatex", True),
        ("%!TEX program=xelatex", True),
        ("% !TeX program = pdflatex", False),
        ("\\documentclass{article}", False),
    ],
)
def test_the_marker_line_chooses_xelatex(tmp_path, first_line, needs):
    # Arrange
    source = tmp_path / "paper.tex"
    source.write_text(f"{first_line}\ntext\n")
    # Act
    result = subprocess.run(
        ["bash", "-c", 'source "$1"; stxw_needs_xelatex "$2"', "bash", MODULE, source]
    )
    # Assert
    assert (result.returncode == 0) is needs


def test_the_diff_of_two_versions_uses_the_same_rule(tmp_path):
    # Arrange
    from scitex_writer._utils._latexmk import asks_for_xelatex

    source = tmp_path / "diff.tex"
    source.write_text("%DIF PREAMBLE\n% !TeX program = xelatex\n")
    # Act
    asked = asks_for_xelatex(source)
    # Assert
    assert asked


# EOF
