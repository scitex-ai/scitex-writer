"""Greek letters and signs typed as text: read back from PDFs that are made."""

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts" / "python"))

from _cjk_text import prepare_cjk  # noqa: E402
from _symbol_text import SYMBOLS, prepare_symbols  # noqa: E402

REAL = pytest.mark.skipif(
    not all(shutil.which(t) for t in ("latexmk", "pdflatex", "xelatex", "pdftotext")),
    reason="latexmk, pdflatex, xelatex and pdftotext are needed",
)

#: What a medical or scientific text holds; every one must be printed.
CHARACTERS = "αβγδεθκλμρστφχωΔΣΩ≤≥≠≈±−×÷°²³½µ" + "→←↑↓∞‰′¹⁻₂∑√∈∼≡∝⋅∆"
PACKAGES = (
    "\\usepackage[T1]{fontenc}\n\\usepackage[utf8]{inputenc}\n"
    "\\usepackage{lmodern}\n\\input{glyphtounicode}\\pdfgentounicode=1\n"
    "\\usepackage{amsmath,amssymb}\n"
)
JAPANESE = PACKAGES.replace("\\input{glyphtounicode}\\pdfgentounicode=1\n", "")
#: One paper for each way the engine sets text.
PAPERS = ("english", "japanese-xecjk", "japanese-fontspec")


def document(body, preamble=""):
    return (
        f"\\documentclass{{article}}\n{preamble}\n"
        f"\\begin{{document}}\n{body}\n\\end{{document}}\n"
    )


def prepared(paper, body, preamble=""):
    """The source the engine compiles for ``body`` in one kind of ``paper``."""
    if paper == "english":
        return prepare_symbols(document(body, PACKAGES + preamble))
    source = prepare_cjk(document(f"日本語の論文。\n\n{body}", JAPANESE + preamble))
    if paper == "japanese-fontspec":
        source = source.replace(
            "\\IfFileExists{xeCJK.sty}", "\\IfFileExists{absent.sty}"
        )
    return prepare_symbols(source)


def compiled(folder, source):
    """(text of the PDF, log) of a real compile of ``source``."""
    (folder / "paper.tex").write_text(source, encoding="utf-8")
    program = "-pdfxe" if "program = xelatex" in source else "-pdf"
    subprocess.run(
        ["latexmk", "-norc", program, "-interaction=nonstopmode", "paper.tex"],
        cwd=folder,
        capture_output=True,
        timeout=240,
    )
    text = subprocess.run(
        ["pdftotext", "-raw", "paper.pdf", "-"], cwd=folder, capture_output=True
    ).stdout.decode()
    return text, (folder / "paper.log").read_text("utf-8", errors="replace")


def cells(characters=CHARACTERS):
    """One marked cell for each character, so that a lost one is named."""
    return "\n".join(f"\\mbox{{x{i}:{c};}}" for i, c in enumerate(characters))


def lost(text, characters=CHARACTERS):
    """The characters whose cell in ``text`` does not hold them."""
    held = dict(re.findall(r"x(\d+):(.*?);", re.sub(r"\s", "", text)))
    return [c for i, c in enumerate(characters) if held.get(str(i)) != c]


@pytest.mark.parametrize(
    "body", ["Plain English.", "Text. % ρ", r"$\rho \le 5$", "é ü"]
)
def test_a_paper_without_such_characters_is_returned_unchanged(body):
    # Arrange
    source = document(body)
    # Act
    result = prepare_symbols(source)
    # Assert
    assert result == source


@pytest.mark.parametrize(
    "line", [r"\newunicodechar{ρ}{r}", r"\DeclareUnicodeCharacter{03C1}{r}"]
)
def test_a_character_the_author_declared_is_left_to_the_author(line):
    # Arrange
    source = document("ρ", line)
    # Act
    result = prepare_symbols(source)
    # Assert
    assert result == source


def test_a_second_run_adds_nothing():
    # Arrange
    once = prepare_symbols(document("ρ"))
    # Act
    twice = prepare_symbols(once)
    # Assert
    assert twice == once


def test_the_capital_of_a_letter_is_ready_for_a_heading():
    # Arrange
    source = document("The ρ value.", PACKAGES)
    # Act
    result = prepare_symbols(source)
    # Assert
    assert "\\stxw@symother{03A1}{Ρ}" in result


def test_a_cited_reference_counts_as_text(tmp_path):
    # Arrange
    (tmp_path / "refs.bib").write_text(
        "@article{a1,\n  title = {β-amyloid},\n  year = {2024}\n}\n", encoding="utf-8"
    )
    source = document("Seen \\cite{a1}.\n\\bibliography{refs}")
    # Act
    result = prepare_symbols(source, tmp_path)
    # Assert
    assert r"\stxw@symuse{03B2}{β}{beta}{\beta}" in result


@REAL
@pytest.mark.parametrize("paper", PAPERS)
@pytest.mark.parametrize(
    "place",
    ["%s", "\\textbf{%s}", "\\textit{%s}", "\\texttt{%s}", "\\textsf{%s}"],
    ids=["body", "bold", "italic", "mono", "sans"],
)
def test_every_character_is_in_the_pdf(tmp_path, paper, place):
    # Arrange
    source = prepared(paper, place % cells())
    # Act
    text, _ = compiled(tmp_path, source)
    # Assert
    assert lost(text) == []


@REAL
@pytest.mark.parametrize("paper", PAPERS)
@pytest.mark.parametrize(
    "place",
    [
        "\\begin{abstract}%s\\end{abstract}",
        "\\begin{table}\\caption{%s}\\end{table}",
        "\\begin{tabular}{p{9cm}}%s\\end{tabular}",
        "\\section{%s}",
        "\\title{%s}\\author{A}\\maketitle",
    ],
    ids=["abstract", "caption", "table-cell", "heading", "title"],
)
def test_the_result_of_a_study_is_in_the_pdf_at_every_place(tmp_path, paper, place):
    # Arrange
    source = prepared(paper, place % cells("ρ−≤β²µ"))
    # Act
    text, _ = compiled(tmp_path, source)
    # Assert
    assert lost(text, "ρ−≤β²µ") == []


@REAL
@pytest.mark.parametrize("paper", PAPERS[1:])
def test_a_character_beside_a_japanese_letter_is_in_the_pdf(tmp_path, paper):
    # Arrange
    sentence = "相関は負（ρ=−0.52、χ²=7.8、p≤0.01）。とβ波とΔ値"
    # Act
    text, _ = compiled(tmp_path, prepared(paper, sentence))
    # Assert
    assert sentence in re.sub(r"\s", "", text)


@REAL
@pytest.mark.parametrize("paper", PAPERS)
def test_a_title_set_in_the_preamble_is_printed(tmp_path, paper):
    # Arrange
    title = "\\title{Effect\n  %s}\\author{A}\n" % cells("ρβ")
    # Act
    text, _ = compiled(tmp_path, prepared(paper, "\\maketitle", title))
    # Assert
    assert lost(text, "ρβ") == []


@REAL
@pytest.mark.parametrize("paper", PAPERS)
def test_a_character_inside_a_formula_prints_as_its_command_does(tmp_path, paper):
    # Arrange
    typed, written = tmp_path / "typed", tmp_path / "written"
    pages = []
    formulas = (
        "$ρ ≤ 5 ± 2 × α² ÷ Δ$ ρ",
        "$\\rho \\le 5 \\pm 2 \\times \\alpha{}^2 \\div \\Delta$ ρ",
    )
    # Act
    for folder, body in zip((typed, written), formulas):
        folder.mkdir()
        compiled(folder, prepared(paper, body))
        pages.append(picture(folder))
    # Assert
    assert pages[0] == pages[1]


def picture(folder):
    """The first page of the PDF, pixel by pixel."""
    return subprocess.run(
        ["pdftoppm", "-r", "150", "-f", "1", "-l", "1", "paper.pdf"],
        cwd=folder,
        capture_output=True,
    ).stdout


@REAL
def test_what_prints_today_prints_the_same(tmp_path):
    # Arrange
    body = "5 ± 1 µm, 10² × 3°, ½ (AV) $\\rho \\pm \\alpha^2 \\ne \\mu$ \\'e é § … “q”"
    before, after = tmp_path / "before", tmp_path / "after"
    # Act
    for folder, source in (
        (before, document(body, PACKAGES)),
        (after, prepared("english", body)),
    ):
        folder.mkdir()
        compiled(folder, source)
    # Assert
    assert picture(before) == picture(after)


@REAL
@pytest.mark.parametrize("paper", PAPERS)
def test_labels_contents_and_bookmarks_take_the_characters(tmp_path, paper):
    # Arrange
    body = (
        "\\tableofcontents\n\\section{The ρ value}\\label{sec:ρ}\n"
        "See x0:\\ref{sec:ρ}; and \\MakeUppercase{x1:ρ;}"
    )
    # Act
    _, log = compiled(tmp_path, prepared(paper, body, "\\usepackage{hyperref}\n"))
    # Assert
    assert re.findall(r"(?m)^!.*|.*undefined.*|Missing character.*", log) == []


@REAL
@pytest.mark.parametrize("paper", PAPERS)
def test_every_character_of_the_table_compiles(tmp_path, paper):
    # Arrange
    everything = [c for c in SYMBOLS if not c.isspace()]
    body = "\n\n".join(
        cells(everything[i : i + 20]) for i in range(0, len(everything), 20)
    )
    # Act
    _, log = compiled(tmp_path, prepared(paper, body))
    # Assert
    assert re.findall(r"(?m)^!.*|Missing character.*", log) == []


# EOF
