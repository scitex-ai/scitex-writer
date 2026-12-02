#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/integration/test_version_stamp_pdf.py

"""The compile stamp, read back from a real PDF.

Compiles a three-page document that inputs the REAL stamp the compile writes
(``version_stamp_tex``) from its preamble, the way ``packages.tex`` does, and
reads the result with PyMuPDF: the Info dictionary must name both versions, the
footer must sit on the last page only, and drawing the footer must not change
the page count.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from scitex_writer._mcp.handlers._version_truth import (
    compiled_with_text,
    version_stamp_tex,
)

pymupdf = pytest.importorskip("pymupdf")

pytestmark = pytest.mark.skipif(
    shutil.which("pdflatex") is None, reason="pdflatex not installed"
)

WRITER, SCITEX = "9.8.7", "1.2.3"
BODY = "\n\n".join(
    f"\\section{{Part {i}}}\nSome text for part {i}.\\clearpage" for i in range(1, 4)
)


def _compile(workdir: Path, stamp: str, passes: int = 2) -> Path:
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / "scitex_writer_version.tex").write_text(stamp, encoding="utf-8")
    (workdir / "doc.tex").write_text(
        "\\documentclass{article}\n"
        "\\usepackage{xcolor}\n"
        "\\usepackage{hyperref}\n"
        "\\input{scitex_writer_version.tex}\n"
        "\\begin{document}\n" + BODY + "\n\\end{document}\n",
        encoding="utf-8",
    )
    for _ in range(passes):
        proc = subprocess.run(
            ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "doc.tex"],
            cwd=workdir,
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            pytest.fail(f"pdflatex failed:\n{proc.stdout[-3000:]}")
    return workdir / "doc.pdf"


def _pages_text(pdf: Path) -> list[str]:
    with pymupdf.open(str(pdf)) as doc:
        return [" ".join(page.get_text().split()) for page in doc]


def _metadata(pdf: Path) -> dict:
    with pymupdf.open(str(pdf)) as doc:
        return dict(doc.metadata)


def _page_count(pdf: Path) -> int:
    with pymupdf.open(str(pdf)) as doc:
        return doc.page_count


@pytest.fixture(scope="module")
def stamped_pdf(tmp_path_factory) -> Path:
    return _compile(
        tmp_path_factory.mktemp("on"), version_stamp_tex(WRITER, scitex_version=SCITEX)
    )


@pytest.fixture(scope="module")
def unstamped_footer_pdf(tmp_path_factory) -> Path:
    return _compile(
        tmp_path_factory.mktemp("off"),
        version_stamp_tex(WRITER, scitex_version=SCITEX, footer=False),
    )


def test_creator_names_writer_and_scitex(stamped_pdf):
    # Arrange
    pdf = stamped_pdf
    # Act
    creator = _metadata(pdf)["creator"]
    # Assert
    assert creator == f"SciTeX Writer v{WRITER} (scitex v{SCITEX})"


def test_producer_names_writer(stamped_pdf):
    # Arrange
    pdf = stamped_pdf
    # Act
    producer = _metadata(pdf)["producer"]
    # Assert
    assert producer == f"SciTeX Writer v{WRITER}"


def test_footer_is_on_the_last_page_only(stamped_pdf):
    # Arrange
    needle = f"Compiled with SciTeX Writer v{WRITER}"
    # Act
    found = [needle in text for text in _pages_text(stamped_pdf)]
    # Assert
    assert found == [False, False, True]


def test_footer_text_names_both_versions(stamped_pdf):
    # Arrange
    expected = " ".join(compiled_with_text(WRITER, SCITEX).split())
    # Act
    last_page = _pages_text(stamped_pdf)[-1]
    # Assert
    assert expected in last_page


def test_footer_does_not_change_the_page_count(stamped_pdf, unstamped_footer_pdf):
    # Arrange
    with_footer = _page_count(stamped_pdf)
    # Act
    without_footer = _page_count(unstamped_footer_pdf)
    # Assert
    assert with_footer == without_footer


def test_footer_off_draws_nothing(unstamped_footer_pdf):
    # Arrange
    pages = _pages_text(unstamped_footer_pdf)
    # Act
    drawn = [text for text in pages if "Compiled with" in text]
    # Assert
    assert drawn == []


def test_metadata_is_written_when_the_footer_is_off(unstamped_footer_pdf):
    # Arrange
    pdf = unstamped_footer_pdf
    # Act
    producer = _metadata(pdf)["producer"]
    # Assert
    assert producer == f"SciTeX Writer v{WRITER}"


# EOF
