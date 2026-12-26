#!/usr/bin/env python3
"""The version of the paper, read back from real PDFs."""

import re
import shutil
import subprocess

import pytest

from scitex_writer._mcp.handlers._paper_version import paper_version_tex
from scitex_writer._mcp.handlers._version_truth import version_stamp_tex

pymupdf = pytest.importorskip("pymupdf")
pytestmark = pytest.mark.skipif(
    shutil.which("pdflatex") is None, reason="pdflatex not installed"
)

LINE = re.compile(r"Draft v0\.7, \d{4}-\d\d-\d\d \d\d:\d\d( \(supplement\))?")


def _words(folder, name="manuscript", version="0.7", options="", kind="article"):
    """The words of every page, with their places."""
    folder.mkdir(exist_ok=True)
    body = "\n".join(rf"\section{{Part {i}}} Text.\clearpage" for i in (1, 2, 3))
    stamp = version_stamp_tex("9.8.7") + paper_version_tex(version)
    (folder / f"{name}.tex").write_text(
        rf"\documentclass[{options}]{{{kind}}}\usepackage{{xcolor}}\usepackage{{hyperref}}"
        "\n" + stamp + r"\begin{document}" + body + r"\end{document}"
    )
    for _ in range(2):
        done = subprocess.run(
            ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", f"{name}.tex"],
            cwd=folder,
            capture_output=True,
            text=True,
        )
        assert done.returncode == 0, done.stdout[-2000:]
    with pymupdf.open(str(folder / f"{name}.pdf")) as pdf:
        return [page.get_text("words") for page in pdf]


def _texts(pages):
    return [" ".join(word[4] for word in page) for page in pages]


@pytest.mark.parametrize("options", ["", "twoside", "a4paper,12pt"])
def test_every_page_has_the_line(tmp_path, options):
    # Arrange
    pages = _words(tmp_path, options=options)
    # Act
    found = [len(LINE.findall(text)) for text in _texts(pages)]
    # Assert
    assert found == [1, 1, 1]


def test_the_supplement_says_so(tmp_path):
    # Arrange
    pages = _words(tmp_path, name="supplementary")
    # Act
    found = [LINE.search(text).group(1) for text in _texts(pages)]
    # Assert
    assert found == [" (supplement)"] * 3


def test_the_line_is_level_with_the_page_number(tmp_path):
    # Arrange
    page = _words(tmp_path)[1]
    draft = next(word for word in page if word[4] == "Draft")
    number = max((word for word in page if word[4] == "2"), key=lambda word: word[3])
    # Act
    apart = abs(draft[3] - number[3])
    # Assert
    assert apart < 2


def test_no_other_word_moves(tmp_path):
    # Arrange
    with_line, without = _words(tmp_path / "a"), _words(tmp_path / "b", version=None)
    # Act
    left = [
        [w[:5] for w in page if not re.match(r"Draft|v0\.7|\d{4}-|\d\d:", w[4])]
        for page in with_line
    ]
    # Assert
    assert left == [[w[:5] for w in page] for page in without]


# EOF
