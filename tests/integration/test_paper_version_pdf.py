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

LINE_WORD = re.compile(r"Draft|v0\.7,|\d{4}-\d\d-\d\d|\d\d:\d\d|\(supplement\)")
LINE = re.compile(r"Draft v0\.7, \d{4}-\d\d-\d\d \d\d:\d\d( \(supplement\))?")


def _words(folder, name="manuscript", version="0.7", options="", kind="article", more="", front=""):
    """The words of every page, with their places."""
    folder.mkdir(exist_ok=True)
    body = "\n".join(rf"\section{{Part {i}}} Text.\clearpage" for i in (1, 2, 3))
    stamp = version_stamp_tex("9.8.7") + paper_version_tex(version)
    (folder / f"{name}.tex").write_text(
        rf"\documentclass[{options}]{{{kind}}}\usepackage{{xcolor}}\usepackage{{hyperref}}{more}"
        "\n" + stamp + r"\begin{document}" + front + body + r"\end{document}"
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


def _touching(page):
    """The other words that the line runs into."""
    start = next(i for i, word in enumerate(page) if word[4] == "Draft")
    line = pymupdf.Rect(page[start][:4])
    own = [w for w in page if abs(w[3] - line.y1) < 0.5 and LINE_WORD.fullmatch(w[4])]
    for word in own:
        line |= pymupdf.Rect(word[:4])
    return [w[4] for w in page if w not in own and line.intersects(pymupdf.Rect(w[:4]))]


TITLE = (
    r"\begin{frontmatter}\title{A title}\author{A\corref{a}}\author{B\corref{b}}"
    r"\cortext[a]{Corresponding author. Email: a@example.org}"
    r"\cortext[b]{Corresponding author. Email: b@example.org}"
    r"\begin{abstract}" + "Some words of an abstract. " * 70 + r"\end{abstract}\end{frontmatter}"
)


@pytest.mark.parametrize("name", ["manuscript", "supplementary"])
def test_the_line_runs_into_nothing_on_a_title_page_with_addresses(tmp_path, name):
    # Arrange
    pages = _words(tmp_path, name=name, kind="elsarticle", options="preprint,review,12pt", front=TITLE)
    # Act
    found = [_touching(page) for page in pages]
    # Assert
    assert found == [[]] * len(pages)


def test_the_line_stays_on_the_paper_with_narrow_margins(tmp_path):
    # Arrange
    narrow = r"\usepackage[a4paper,margin=12mm,footskip=8mm]{geometry}"
    pages = _words(tmp_path, more=narrow)
    # Act
    lowest = max(word[3] for page in pages for word in page if word[4] == "Draft")
    # Assert
    assert 800 < lowest < 842 - 9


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
