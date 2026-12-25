#!/usr/bin/env python3
# File: tests/scitex_writer/rounding/test__number_against_siunitx.py

"""What the report says is printed is what siunitx prints in a real PDF."""

import shutil
import sys
from pathlib import Path

import pytest

from scitex_writer import rounding

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _against_siunitx as real  # noqa: E402


@pytest.mark.skipif(
    real.runner(Path.cwd()) is None or not shutil.which("pdftotext"),
    reason="needs pdflatex (or the texlive SIF) and pdftotext",
)
def test_the_report_agrees_with_the_pdf(tmp_path):
    # Arrange
    project = real.project(tmp_path / "paper")
    shown = real.in_the_pdf(project)
    # Act
    report = rounding.printed_numbers(project)
    # Assert
    assert real.disagreements(shown, report) == []


# EOF
