"""Headings at the end, footnotes and link frames, in a real PDF.

The block under test is the one of the shipped ``base.tex`` and the shipped
``formatting.tex``; the figure list comes from the real shell assembler.
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

pymupdf = pytest.importorskip("pymupdf")

ROOT = Path(__file__).resolve().parents[2]
FIGURES = ROOT / "scripts/shell/modules/process_figures_modules"

pytestmark = pytest.mark.skipif(
    shutil.which("pdflatex") is None or shutil.which("pdftotext") is None,
    reason="needs pdflatex and pdftotext",
)


def _end_block(kind):
    """The part of the shipped base.tex that prints the figures or tables."""
    text = (ROOT / "01_manuscript/base.tex").read_text()
    start = text.index(f"\\def\\scitexend{kind}")
    line = f"\\input{{./01_manuscript/contents/{kind}/compiled/FINAL}}"
    return text[start : text.index(line) + len(line)]


def _figure_list(tmp_path):
    folder = tmp_path / "01_manuscript/contents/figures"
    compiled, media = folder / "compiled", folder / "caption_and_media"
    jpg = media / "jpg_for_compilation"
    for d in (compiled, jpg):
        d.mkdir(parents=True)
    (compiled / "01_Test.tex").write_text("% fig\n")
    (media / "01_Test.tex").write_text("\\caption{\\textbf{A title.}\\\\ Text.}\n")
    Image.new("RGB", (40, 30), "blue").save(jpg / "01_Test.jpg")
    script = (
        f'export SCITEX_WRITER_FIGURE_COMPILED_DIR="{compiled}";'
        f'export SCITEX_WRITER_FIGURE_COMPILED_FILE="{compiled}/FINAL.tex";'
        f'export SCITEX_WRITER_FIGURE_CAPTION_MEDIA_DIR="{media}";'
        f'export SCITEX_WRITER_FIGURE_JPG_DIR="{jpg}";'
        f"source '{FIGURES}/00_common.src'; source '{FIGURES}/04_compilation.src';"
        "compile_figure_tex_files"
    )
    subprocess.run(["bash", "-c", script], capture_output=True, check=True)


def _pages(tmp_path, body, preamble=""):
    (tmp_path / "t.tex").write_text(
        "\\documentclass{article}\\usepackage{graphicx,hyperref}\\pagestyle{empty}\n"
        "\\newcommand{\\scitexfig}[1]{\\expandafter\\gdef"
        "\\csname scitexfigplaced@#1\\endcsname{}"
        "\\input{./01_manuscript/contents/figures/compiled/_placeable/#1}}\n"
        f"{preamble}\n\\begin{{document}}\nBody text.\n{body}\n\\end{{document}}\n"
    )
    return _pages_of(tmp_path)


def _pages_of(tmp_path):
    """Typeset t.tex; the text of each page."""
    run = subprocess.run(
        ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "t.tex"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        errors="replace",
    )
    assert run.returncode == 0, run.stdout[-1500:]
    out = subprocess.run(
        ["pdftotext", "-layout", "t.pdf", "-"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    return out.stdout.split("\f")[:-1]


def test_no_heading_when_every_figure_is_in_the_text(tmp_path):
    # Arrange
    _figure_list(tmp_path)
    # Act
    pages = _pages(tmp_path, "\\scitexfig{01}\n" + _end_block("figures"))
    # Assert
    assert not any(re.search(r"^\s*Figures\s*$", p, re.M) for p in pages)


def test_no_empty_page_when_every_figure_is_in_the_text(tmp_path):
    # Arrange
    _figure_list(tmp_path)
    # Act
    pages = _pages(tmp_path, "\\scitexfig{01}\n" + _end_block("figures"))
    # Assert
    assert all("Body text." in p or "A title." in p for p in pages)


def test_heading_once_when_a_figure_follows(tmp_path):
    # Arrange
    _figure_list(tmp_path)
    # Act
    pages = _pages(tmp_path, _end_block("figures"))
    # Assert
    assert len(re.findall(r"^\s*Figures\s*$", "\n".join(pages), re.M)) == 1


def test_a_base_file_without_the_heading_macro_still_compiles(tmp_path):
    # Arrange
    _figure_list(tmp_path)
    final = "\\input{./01_manuscript/contents/figures/compiled/FINAL}"
    # Act
    pages = _pages(tmp_path, final)
    # Assert
    assert "A title." in "\n".join(pages)


def _first_page_with_a_footnote_near_its_end(tmp_path, penalty):
    text = "Line of text.\\par\n" * 40 + "Last\\footnote{" + "Many words here. " * 60 + "END} line."
    pages = _pages(tmp_path, text, penalty)
    return [p for p in pages if "Many words" in p]


def test_a_footnote_stays_on_one_page(tmp_path):
    # Arrange
    style = (ROOT / "00_shared/latex_styles/formatting.tex").read_text()
    penalty = re.search(r"^\\interfootnotelinepenalty=\d+$", style, re.M)[0]
    # Act
    pages = _first_page_with_a_footnote_near_its_end(tmp_path, penalty)
    # Assert
    assert len(pages) == 1


def test_the_same_footnote_is_split_without_the_setting(tmp_path):
    # Arrange
    penalty = ""
    # Act
    pages = _first_page_with_a_footnote_near_its_end(tmp_path, penalty)
    # Assert
    assert len(pages) == 2


def _link_frames(tmp_path, preamble):
    _pages(tmp_path, "\\section{One}\\label{one} See~\\ref{one}.", preamble)
    _pages(tmp_path, "\\section{One}\\label{one} See~\\ref{one}.", preamble)
    pdf = pymupdf.open(tmp_path / "t.pdf")
    links = [link["xref"] for page in pdf for link in page.get_links()]
    assert links, "the reference is no link: the test would prove nothing"
    # a link without /Border has a frame one point wide; "[0 0 0]" has none
    borders = [pdf.xref_get_key(xref, "Border")[1].strip("[]").split() for xref in links]
    return [b for b in borders if b[2:3] != ["0"]]


def test_links_have_no_frame(tmp_path):
    # Arrange
    style = (ROOT / "00_shared/latex_styles/packages.tex").read_text()
    setting = re.search(r"^\\hypersetup\{hidelinks\}", style, re.M)[0]
    # Act
    frames = _link_frames(tmp_path, setting)
    # Assert
    assert frames == []


def test_links_have_a_frame_without_the_setting(tmp_path):
    # Arrange
    setting = ""
    # Act
    frames = _link_frames(tmp_path, setting)
    # Assert
    assert len(frames) == 1


PLACE = {"figures": "\\scitexfig{01}", "tables": "\\scitextab{01}"}
CONTENT = {"figures": "A title.", "tables": "TABLE-ROW"}


def _table_list(tmp_path):
    compiled = tmp_path / "01_manuscript/contents/tables/compiled"
    compiled.mkdir(parents=True)
    (compiled / "01_demo.tex").write_text("TABLE-ROW\\par\n")
    script = (
        'export SCITEX_WRITER_TABLE_COMPILED_DIR="./01_manuscript/contents/tables/compiled";'
        f'export SCITEX_WRITER_TABLE_COMPILED_FILE="{compiled}/FINAL.tex";'
        "echo_info() { :; }; echo_success() { :; }; echo_warning() { :; };"
        f"source '{ROOT}/scripts/shell/modules/process_tables_modules/04_gather.src';"
        "gather_table_tex_files"
    )
    subprocess.run(["bash", "-c", script], cwd=tmp_path, capture_output=True, check=True)


def _document(tmp_path, kind, placed):
    """01_manuscript/base.tex with one figure or table: in the text, or left to the end."""
    (_figure_list if kind == "figures" else _table_list)(tmp_path)
    macro, name = PLACE[kind].split("{")[0], kind[:3]
    (tmp_path / "01_manuscript/base.tex").write_text(
        "\\documentclass{article}\\usepackage{graphicx,hyperref}\\pagestyle{empty}\n"
        f"\\newcommand{{{macro}}}[1]{{\\expandafter\\gdef\\csname scitex{name}placed@#1\\endcsname{{}}"
        f"\\input{{./01_manuscript/contents/{kind}/compiled/_placeable/#1}}}}\n"
        f"\\begin{{document}}\nBody text.\n{PLACE[kind] if placed else ''}\n{_end_block(kind)}\n\\end{{document}}\n"
    )


def _joined(tmp_path):
    """The pages when the engine joins all files into one, as every compile does."""
    code = (
        "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]);"
        "from _expand_inputs import expand_inputs;"
        "Path('t.tex').write_text(expand_inputs(Path('01_manuscript/base.tex')))"
    )
    subprocess.run([sys.executable, "-c", code, str(ROOT / "scripts/python")], cwd=tmp_path, check=True)
    return _pages_of(tmp_path)


def _read_by_tex(tmp_path):
    """The pages when TeX itself reads the files."""
    shutil.copyfile(tmp_path / "01_manuscript/base.tex", tmp_path / "t.tex")
    return _pages_of(tmp_path)


def _lines(pages):
    """The printed lines of each page: a new paragraph shows, the width of a space does not."""
    return [[" ".join(line.split()) for line in p.splitlines() if line.strip()] for p in pages]


CASES = [(k, p) for k in ("figures", "tables") for p in (False, True)]


@pytest.mark.parametrize(("kind", "placed"), CASES)
def test_joined_files_give_the_pages_that_tex_gives(tmp_path, kind, placed):
    # Arrange
    _document(tmp_path, kind, placed)
    expected = _lines(_read_by_tex(tmp_path))
    # Act
    lines = _lines(_joined(tmp_path))
    # Assert
    assert lines == expected


SENTENCES = [
    "The accuracy was \\input{./value} percent, higher than before.",
    "The accuracy was \\input{./value}.",
    "The accuracy (\\input{./value}) was higher than before.",
    "The accuracy was \\input{./value}\nand higher than before.",
    "\\input{./value} percent was the accuracy.",
    "From \\input{./value} to \\input{./other} percent.",
]


@pytest.mark.parametrize("value", ["93", "93\n", "93%\n", "93\n\n"], ids=["no-end", "end", "comment-end", "empty-line"])
@pytest.mark.parametrize("sentence", SENTENCES)
def test_a_file_in_a_sentence_reads_as_in_tex(tmp_path, sentence, value):
    # Arrange
    (tmp_path / "01_manuscript").mkdir()
    (tmp_path / "value.tex").write_text(value)
    (tmp_path / "other.tex").write_text("95\n")
    (tmp_path / "01_manuscript/base.tex").write_text(
        "\\documentclass{article}\\pagestyle{empty}\\begin{document}\n"
        f"First paragraph.\n\n{sentence}\n\nLast paragraph.\n\\end{{document}}\n"
    )
    expected = _lines(_read_by_tex(tmp_path))
    # Act
    lines = _lines(_joined(tmp_path))
    # Assert
    assert lines == expected


@pytest.mark.parametrize(("kind", "placed"), CASES)
def test_the_heading_stands_only_before_something(tmp_path, kind, placed):
    # Arrange
    _document(tmp_path, kind, placed)
    # Act
    text = "\n".join(_joined(tmp_path))
    # Assert
    assert len(re.findall(rf"^\s*{kind.capitalize()}\s*$", text, re.M)) == (0 if placed else 1)


@pytest.mark.parametrize(("kind", "placed"), CASES)
def test_each_figure_or_table_is_printed_once(tmp_path, kind, placed):
    # Arrange
    _document(tmp_path, kind, placed)
    # Act
    text = "\n".join(_joined(tmp_path))
    # Assert
    assert text.count(CONTENT[kind]) == 1
