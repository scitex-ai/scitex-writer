#!/usr/bin/env python3
# File: tests/scripts/python/test_dark_mode_contrast_compile.py

r"""Every box and table of the template can be read in the dark PDF.

One document holds them all: the "Provenance marks" box with its badge, the
marks in the text, a striped table, the placeholder, the highlights, the
citation banner and the footer; a second one holds the revision letter's
boxes. Each is flattened with the real ``compile_tex_structure`` and typeset by
a real ``pdflatex``. The page is drawn, and the colour of each piece of text is
held against the colour that surrounds it there: at least 4.5 to 1 (WCAG AA).

``pdflatex`` runs from PATH, else inside the writer's texlive SIF; skipped when
neither exists.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_REPO / "scripts" / "python"))

from _citation_banner import build_banner_tex  # noqa: E402

_ENOUGH = 4.5

_CLEW = r"""\makeatletter
\definecolor{clewVerified}{HTML}{2DA44E}
\definecolor{clewSuspect}{HTML}{D29922}
\definecolor{clewUnverified}{HTML}{CF222E}
\definecolor{clewException}{HTML}{8250DF}
\definecolor{clewSentence}{HTML}{6E7781}
\def\clew@total{4}\def\clew@verified{1}\def\clew@allverified{0}
\def\clew@hassentences{1}
\def\clewExplainerBody{Underlined values in this manuscript are claims.}
\def\clewCitationSummary{2 citations, 1 checked against their source}
\def\clewAttributionText{Provenance marks provided by SciTeX Clew}
\def\clewAttributionURL{https://example.org/}
\@namedef{clew@meaning@verified}{matches its source.}
\@namedef{clew@meaning@suspect}{not confirmed.}
\@namedef{clew@meaning@failed}{differs from its source.}
\@namedef{clew@meaning@exception}{a hand-declared step.}
\def\claimof#1#2#3{\@namedef{clew@val@#1}{#1}\@namedef{clew@hex@#1}{#2}%
  \@namedef{clew@status@#1}{#3}}
\claimof{verifiedvalue}{2DA44E}{verified}
\claimof{suspectvalue}{D29922}{suspect}
\claimof{failedvalue}{CF222E}{failed}
\claimof{exceptionvalue}{8250DF}{exception}
\makeatother
\clewpresmarkerstrue
\clewpresbadgetrue
\clewpresintrotrue
\clewpresexplainertrue
\clewpressignaturetrue
"""

_MANUSCRIPT = r"""\UseRawInputEncoding
\input{./01_manuscript/contents/latex_styles/columns}
\input{./01_manuscript/contents/latex_styles/packages}
\input{./01_manuscript/contents/latex_styles/formatting}
\input{./01_manuscript/clew}
\begin{document}
\section{Marks}
\clewval{verifiedvalue}, \clewval{suspectvalue}, \clewval{failedvalue},
\clewval{exceptionvalue}.

\clewExplainer
\clewLegend
% The compile counts the claims itself and writes the counts over a \def.
\expandafter\def\csname clew@allverified\endcsname{1}\clewVerifiedBadge
\expandafter\def\csname clew@allverified\endcsname{0}%
\expandafter\def\csname clew@exceptions\endcsname{4}\clewVerifiedBadge

\section{Highlights}
% One word to a paragraph: at the end of a line TeX may break a word, and then the
% line's number in the margin is printed between its two pieces.
\placeholder{placeholderword}, \hlref{nowhere},

\hl{highlightword}, \ul{underword}, \st{struckword},

\greenhighlight{greenword},

\redhighlight{redword},

\ifdefined\darkredhighlight \darkgreenhighlight{greenword}, \darkredhighlight{redword},\fi

\REDSTARTS redstart\REDENDS{}
end, \GREENSTARTS greenstart\GREENENDS{} end.

\begin{table}[h]
\caption{A table caption.}
\begin{tabular}{lr}
\toprule
\textbf{Group} & \textbf{Value} \\
\midrule
plainrow & 1 \\
\rowcolor{lightgray}
stripedrow & 2 \\
\bottomrule
\end{tabular}
\end{table}
\end{document}
"""

_REVISION = r"""\UseRawInputEncoding
\input{./03_revision/contents/latex_styles/columns}
\input{./03_revision/contents/latex_styles/packages}
\input{./03_revision/contents/latex_styles/formatting}
\input{./03_revision/contents/latex_styles/commands}
\input{./03_revision/contents/latex_styles/commands_diff}
\begin{document}
\editorComment{editorword}
\resEditor{}
\authorText{authorword}
\revEditor{}
\revisionText{revisionword}
\revOneComment{reviewerword}
\revise{revisedword}
\hlurl{https://example.org/}
\end{document}
"""

_WORDS = {
    "01_manuscript": [
        "Provenance", "unverified", "Verified", "declared", "How", "suspect", "sentence",
        "citations,", "placeholderword", "highlightword", "underword", "struckword", "greenword", "redword",
        "plainrow", "stripedrow", "UNVERIFIED", "Compiled",
    ],
    "03_revision": ["editorword", "Response", "Revision", "revisedword", "example"],
}  # fmt: skip


def _runner(work: Path) -> list[str] | None:
    """argv prefix that runs a TeX tool in ``work``, or None."""
    if shutil.which("pdflatex"):
        return []
    for sif in (
        os.environ.get("STXW_TEXLIVE_APPTAINER_SIF"),
        str(Path.home() / ".scitex" / "writer" / "containers" / "texlive.sif"),
    ):
        if sif and Path(sif).is_file() and shutil.which("apptainer"):
            return ["apptainer", "exec", "--bind", str(work), "--pwd", str(work), sif]
    return None


def _project(root: Path, part: str, text: str) -> None:
    """The template's own styles around one document."""
    shutil.copytree(_REPO / "00_shared" / "latex_styles", root / "00_shared/latex_styles")
    styles = root / part / "contents" / "latex_styles"
    shutil.copytree(_REPO / part / "contents" / "latex_styles", styles)
    (root / part / "base.tex").write_text(text)
    (root / part / "clew.tex").write_text(_CLEW)
    if part == "01_manuscript":
        banner = root / ".scitex" / "writer" / ".citation_banner.tex"
        banner.parent.mkdir(parents=True)
        banner.write_text(build_banner_tex([("smith2020", "not found")], True))


def _printed(root: Path, part: str, text: str, theme: str) -> Path:
    """The PDF of ``text`` in ``theme``."""
    _project(root, part, text)
    runner = _runner(root)
    if runner is None:
        pytest.skip("no pdflatex on PATH and no texlive SIF + apptainer")
    flatten = [sys.executable, str(_REPO / "scripts/python/compile_tex_structure.py")]
    flat = subprocess.run(
        [*flatten, f"{part}/base.tex", "doc.tex"]
        + (["--dark-mode"] if theme == "dark" else []),
        cwd=root, capture_output=True, text=True, timeout=120,
    )  # fmt: skip
    assert flat.returncode == 0, flat.stdout + flat.stderr
    for _ in range(2):
        latex = subprocess.run(
            [*runner, "pdflatex", "-interaction=nonstopmode", "doc.tex"],
            cwd=root, capture_output=True, text=True, errors="replace", timeout=300,
        )  # fmt: skip
    errors = [line for line in latex.stdout.splitlines() if line.startswith("!")]
    assert not errors and (root / "doc.pdf").is_file(), latex.stdout[-3000:]
    return root / "doc.pdf"


def _luminance(rgb) -> float:
    linear = [
        c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        for c in (value / 255 for value in rgb)
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(one, other) -> float:
    light, dark = sorted((_luminance(one), _luminance(other)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def _texts(pdf: Path):
    """(text, contrast) of every piece of text, against what is drawn around it."""
    pymupdf = pytest.importorskip("pymupdf")
    with pymupdf.open(pdf) as document:
        for page in document:
            for block in page.get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    for span in line["spans"]:
                        if not span["text"].strip():
                            continue
                        ink = span["color"]
                        ink = (ink >> 16, ink >> 8 & 255, ink & 255)
                        drawn = page.get_pixmap(dpi=200, clip=span["bbox"], alpha=False)
                        # An icon fills its box: what it stands on is the rest.
                        around = Counter(
                            pixel
                            for pixel in zip(*[iter(drawn.samples)] * 3)
                            if sum(abs(a - b) for a, b in zip(pixel, ink)) > 30
                        ).most_common(1)
                        around = around[0][0] if around else ink
                        yield span["text"], round(_contrast(ink, around), 2)


def _letters(text: str) -> str:
    """Only the letters: TeX may print a word in pieces, with a hyphen, a gap or a
    line number between them, and which way depends on its version."""
    return "".join(filter(str.isalpha, text))


@pytest.fixture(scope="module")
def dark(tmp_path_factory):
    """The texts of a part's dark PDF with their contrast."""
    seen: dict[str, list] = {}

    def texts(part: str) -> list:
        if part not in seen:
            text = _MANUSCRIPT if part == "01_manuscript" else _REVISION
            root = tmp_path_factory.mktemp(part)
            seen[part] = list(_texts(_printed(root, part, text, "dark")))
        return seen[part]

    return texts


@pytest.mark.parametrize("part", _WORDS)
def test_every_box_is_in_the_document(dark, part):
    # Arrange
    texts = dark(part)
    # Act
    printed = _letters("".join(text for text, _contrast in texts))
    missing = [word for word in _WORDS[part] if _letters(word) not in printed]
    # Assert
    assert missing == [], printed


@pytest.mark.parametrize("part", _WORDS)
def test_every_text_stands_out_in_the_dark_pdf(dark, part):
    # Arrange
    texts = dark(part)
    # Act
    pale = [(text, contrast) for text, contrast in texts if contrast < _ENOUGH]
    # Assert
    assert pale == []


_PREVIEWED = r"""\documentclass{article}
\usepackage[table,svgnames]{xcolor}
\begin{document}
Bodyword.\footnote{Footword.}
\end{document}
"""


def _preview(root: Path, text: str) -> Path:
    """The PDF of ``text`` with the colours of the editor's quick preview, dark."""
    runner = _runner(root)
    if runner is None:
        pytest.skip("no pdflatex on PATH and no texlive SIF + apptainer")
    build = [sys.executable, str(_REPO / "scripts/python/tex_snippet2full.py")]
    build += ["--complete-document", "--color-mode", "dark", "--output", "doc.tex"]
    subprocess.run(
        [*build, "--body-text", text],
        cwd=root, check=True, capture_output=True, text=True, timeout=120,
    )  # fmt: skip
    latex = subprocess.run(
        [*runner, "pdflatex", "-interaction=nonstopmode", "doc.tex"],
        cwd=root, capture_output=True, text=True, errors="replace", timeout=300,
    )  # fmt: skip
    assert (root / "doc.pdf").is_file(), latex.stdout[-3000:]
    return root / "doc.pdf"


def test_footnote_and_page_number_stand_out_in_the_dark_preview(tmp_path):
    # Arrange
    pdf = _preview(tmp_path, _PREVIEWED)
    # Act
    contrast = {_letters(text) or text.strip(): value for text, value in _texts(pdf)}
    # Assert
    assert min(contrast[text] for text in ("Bodyword", "Footword", "1")) >= _ENOUGH
