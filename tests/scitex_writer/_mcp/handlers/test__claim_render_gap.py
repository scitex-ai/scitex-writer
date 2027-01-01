#!/usr/bin/env python3
# File: tests/scitex_writer/_mcp/handlers/test__claim_render_gap.py

"""A linked number in a Japanese sentence keeps the small gaps beside it.

xeCJK puts a gap between a Japanese letter and a Latin one. The position marks
of a number stood between the two, and the gap was lost. Measured with a real
XeLaTeX run: the sentence with marks is as wide as the plain one.
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from scitex_writer._mcp.handlers._claim_render import claims_rendered_tex

pytestmark = pytest.mark.timeout(240)

TEX = Path(__file__).parents[4] / "scripts/tex"
CLAIMS = {"mean": {"type": "value", "value": 0.21, "context": ""}}
DOCUMENT = r"""\documentclass{article}
\usepackage{xeCJK}
\setCJKmainfont{%(font)s}
\usepackage{hyperref}
\input{claims_rendered.tex}
\input{noclaim.tex}
\newcommand{\widthof}[1]{\setbox0\hbox{#1}\typeout{WIDTH \the\wd0}}
\begin{document}
\widthof{%(plain)s}
\widthof{%(marked)s}
\widthof{%(marked)s}
\end{document}
"""
SENTENCES = {
    "inside a sentence": "平均{}の差",
    "at its start": "{}の差",
    "at its end": "平均{}",
    "after a full stop": "平均。{}の差",
    "beside spaces": "平均 {} の差",
    "in an English one": "Mean {} g",
}


def _font():
    """A Japanese font of this machine, by its file."""
    if not shutil.which("fc-match"):
        return None
    said = subprocess.run(
        ["fc-match", "-f", "%{family[0]}|%{lang}", "serif:lang=ja"],
        capture_output=True,
        text=True,
    ).stdout
    family, _, languages = said.partition("|")
    return family if "ja" in languages.split("|") else None


def _has_xecjk():
    if not (shutil.which("xelatex") and shutil.which("kpsewhich")):
        return False
    found = subprocess.run(["kpsewhich", "xeCJK.sty"], capture_output=True, text=True)
    return bool(found.stdout.strip())


@pytest.fixture(scope="module")
def font():
    if not _has_xecjk():
        pytest.skip("needs xelatex and xeCJK.sty")
    return _font() or pytest.skip("needs a Japanese font")


def _widths(folder, font, sentence, number):
    """Points: the plain sentence, the marked one, and the marked one again."""
    (folder / "claims_rendered.tex").write_text(claims_rendered_tex(CLAIMS, "test"))
    shutil.copy(TEX / "noclaim.tex", folder)
    words = {"plain": sentence.format("0.21"), "marked": sentence.format(number)}
    (folder / "paper.tex").write_text(
        DOCUMENT % {"font": font, **words}, encoding="utf-8"
    )
    done = subprocess.run(
        ["xelatex", "-interaction=nonstopmode", "-halt-on-error", "paper.tex"],
        cwd=folder,
        capture_output=True,
        text=True,
        errors="replace",
    )
    assert done.returncode == 0, done.stdout[-1500:]
    return [float(w) for w in re.findall(r"WIDTH ([\d.]+)pt", done.stdout)]


@pytest.mark.parametrize("number", [r"\vclaim{mean}", r"\noclaim{0.21}"])
@pytest.mark.parametrize("place", SENTENCES)
def test_sentence_with_a_marked_number_is_as_wide_as_the_plain_one(
    tmp_path, font, place, number
):
    # Arrange
    sentence = SENTENCES[place]
    # Act
    plain, *marked = _widths(tmp_path, font, sentence, number)
    # Assert
    assert marked == pytest.approx([plain, plain], abs=0.02)


# EOF
