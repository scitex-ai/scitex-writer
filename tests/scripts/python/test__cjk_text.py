"""Japanese, Chinese and Korean letters: chosen by the text, printed for real."""

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts" / "python"))

from _cjk_text import (  # noqa: E402
    PROGRAM_MARKER,
    CjkNotPossible,
    language_of,
    prepare_cjk,
)

REAL = pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("latexmk", "xelatex", "pdftotext")),
    reason="latexmk, xelatex and pdftotext are needed",
)


def has_tex_file(name):
    if not shutil.which("kpsewhich"):
        return False
    return bool(subprocess.run(["kpsewhich", name], capture_output=True).stdout.strip())


# a paper that loads xeCJK itself; ctexhook.sty is in another Debian package
XECJK_WHOLE = pytest.mark.skipif(
    not (has_tex_file("xeCJK.sty") and has_tex_file("ctexhook.sty")),
    reason="xeCJK.sty and ctexhook.sty are needed (texlive-lang-chinese)",
)


def document(body, preamble="", class_line=r"\documentclass{article}"):
    return f"{class_line}\n{preamble}\n\\begin{{document}}\n{body}\n\\end{{document}}\n"


def bibliography(folder, author, title="Glass"):
    (folder / "refs.bib").write_text(
        f"@article{{a1,\n  author = {{{author}}},\n  title = {{{title}}},\n"
        "  journal = {J},\n  year = {2024}\n}\n\n"
        "@article{b1,\n  author = {鈴木, 一郎},\n  title = {別},\n  year = {2020}\n}\n",
        encoding="utf-8",
    )


@pytest.mark.parametrize(
    "body",
    [
        "Plain English, 5 µm, café, Šimić.",
        "Only mapped punctuation （a）、「b」。",
        "Text. % 日本語のメモ",
    ],
)
def test_a_paper_without_such_letters_is_returned_unchanged(body):
    # Arrange
    source = document(body)
    # Act
    prepared = prepare_cjk(source)
    # Assert
    assert prepared == source


@pytest.mark.parametrize("body", ["焼結した。", "연구", "研究", "ｱｲｳ", "Yamada (山田)"])
def test_such_letters_choose_xelatex(body):
    # Arrange
    source = document(body)
    # Act
    prepared = prepare_cjk(source)
    # Assert
    assert prepared.startswith(PROGRAM_MARKER)


def test_letters_in_a_title_macro_of_the_preamble_choose_xelatex():
    # Arrange
    source = document(r"\maketitle", r"\title{焼結}")
    # Act
    prepared = prepare_cjk(source)
    # Assert
    assert prepared.startswith(PROGRAM_MARKER)


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("焼結した", "ja"),
        ("山田太郎", "ja"),
        ("实验结果", "zh-hans"),
        ("연구 결과", "ko"),
        ("髙﨑辻𠮷", "ja"),
        ("脳骨直海の测", "ja"),
        ("脑骨直海实验结果说明书の", "zh-hans"),
        ("연구 결과를 보고한다 の", "ko"),
    ],
)
def test_the_font_follows_the_letters(text, language):
    # Arrange
    letters = text
    # Act
    found = language_of(letters)
    # Assert
    assert found == language


def test_a_cited_chinese_name_leaves_a_kanji_paper_japanese(tmp_path):
    # Arrange
    bibliography(tmp_path, "张, 伟说")
    source = document("測定結果 \\cite{a1}.\n\\bibliography{refs}")
    # Act
    prepared = prepare_cjk(source, tmp_path)
    # Assert
    assert "Noto Serif CJK JP" in prepared


def test_the_rest_of_the_paper_decides_for_one_section():
    # Arrange
    section = document("\\section{直海}")
    # Act
    prepared = prepare_cjk(section, beside="实验结果说明")
    # Assert
    assert "Noto Serif CJK SC" in prepared


@pytest.mark.parametrize(
    "preamble",
    [
        "\\usepackage{xeCJK}\n\\setCJKmainfont{Mine}",
        "\\usepackage{fontspec}\n\\newfontfamily\\jp{Mine}",
    ],
)
def test_a_font_of_the_authors_own_is_kept(preamble):
    # Arrange
    source = document("焼結した。", preamble)
    # Act
    prepared = prepare_cjk(source)
    # Assert
    assert prepared == f"{PROGRAM_MARKER}\n{source}"


def test_a_cited_reference_chooses_xelatex(tmp_path):
    # Arrange
    bibliography(tmp_path, "山田, 太郎")
    source = document("Seen \\cite{a1}.\n\\bibliography{refs}")
    # Act
    prepared = prepare_cjk(source, tmp_path)
    # Assert
    assert prepared.startswith(PROGRAM_MARKER)


def test_a_reference_that_is_not_cited_changes_nothing(tmp_path):
    # Arrange
    bibliography(tmp_path, "Smith, J.")
    source = document("Seen \\cite{a1}.\n\\bibliography{refs}")
    # Act
    prepared = prepare_cjk(source, tmp_path)
    # Assert
    assert prepared == source


def test_a_name_in_such_letters_stays_whole_for_bibtex(tmp_path):
    # Arrange
    bibliography(tmp_path, "山田, 太郎 and Smith, John")
    source = document("Seen \\cite{a1}.\n\\bibliography{refs}")
    # Act
    prepare_cjk(source, tmp_path, document_dir=tmp_path / "01_manuscript")
    # Assert
    printed = (tmp_path / "01_manuscript/logs/refs_printed.bib").read_text("utf-8")
    assert "author = {{山田 太郎} and Smith, John}" in printed


def test_the_authors_own_reference_file_is_not_changed(tmp_path):
    # Arrange
    bibliography(tmp_path, "山田, 太郎")
    before = (tmp_path / "refs.bib").read_bytes()
    source = document("Seen \\cite{a1}.\n\\bibliography{refs}")
    # Act
    prepare_cjk(source, tmp_path, document_dir=tmp_path / "01_manuscript")
    # Assert
    assert (tmp_path / "refs.bib").read_bytes() == before


def test_a_paper_with_its_own_set_up_is_left_alone():
    # Arrange
    source = document(
        "\\begin{CJK}{UTF8}{min}焼結\\end{CJK}", "\\usepackage{CJKutf8}"
    )
    # Act
    prepared = prepare_cjk(source)
    # Assert
    assert prepared == source


def refusal(source, root=Path(".")):
    """The sentence of the refusal; empty when the paper is accepted."""
    try:
        prepare_cjk(source, root)
    except CjkNotPossible as refused:
        return str(refused)
    return ""


@pytest.mark.parametrize("option", ["pdflatex", "sn-nature,pdftex"])
def test_a_template_for_pdflatex_only_is_refused_with_the_place(option):
    # Arrange
    source = document(
        "% File: ./01_manuscript/contents/introduction.tex\n焼結した",
        class_line=f"\\documentclass[{option}]{{sn-jnl}}",
    )
    # Act
    said = refusal(source)
    # Assert
    assert (
        "'sn-jnl' accepts only pdfLaTeX, which cannot print Japanese" in said
        and "01_manuscript/contents/introduction.tex" in said
    )


def test_a_class_file_that_requires_pdftex_is_refused(tmp_path):
    # Arrange
    (tmp_path / "journal.cls").write_text("\\RequirePackage{iftex}\n\\RequirePDFTeX\n")
    source = document("焼結", class_line="\\documentclass{journal}")
    # Act
    said = refusal(source, tmp_path)
    # Assert
    assert "'journal'" in said


def test_a_line_end_between_two_such_letters_prints_no_space():
    # Arrange
    source = document("粉末を\n焼結した。\nThe end")
    # Act
    prepared = prepare_cjk(source)
    # Assert
    assert "粉末を%\n焼結した。\nThe end" in prepared


def compiled(folder, source, block=None):
    """(exit code, text of the PDF, log) of a real compile of ``source``."""
    prepared = prepare_cjk(source, folder)
    if block:
        prepared = block(prepared)
    (folder / "paper.tex").write_text(prepared, encoding="utf-8")
    result = subprocess.run(
        ["latexmk", "-norc", "-pdfxe", "-interaction=nonstopmode", "paper.tex"],
        cwd=folder,
        capture_output=True,
        timeout=240,
    )
    text = ""
    if (folder / "paper.pdf").is_file():
        text = subprocess.run(
            ["pdftotext", "-layout", "paper.pdf", "-"], cwd=folder, capture_output=True
        ).stdout.decode()
    log = (folder / "paper.log").read_text("utf-8", errors="replace")
    return result.returncode, text, log


def lost(log):
    """The characters that TeX says it did not print; a selector is none."""
    return set(re.findall(r"Missing character: There is no (\S+)", log)) - {"\U000e0100"}


def as_it_is(prepared):
    return prepared


def without_xecjk(prepared):
    """The way of a machine that has no xeCJK.sty."""
    return prepared.replace("\\IfFileExists{xeCJK.sty}", "\\IfFileExists{absent.sty}")


BOTH_WAYS = pytest.mark.parametrize("way", [as_it_is, without_xecjk])
WORDS = {
    "ja": "脳の骨直海辻𠮷髙﨑葛\U000e0100城～①㎎㎡℃「」—―…ｱ々〆ヶＡＢ１２Ⅲⅲ☆◎◆♪〒か\u3099",
    "zh-hans": "脑骨直海实验结果“引号”——……《书名》，①Ⅲ☆℃",
    "ko": "연구 결과를 보고한다 “인용” ①Ⅲ☆℃",
}
EVERYWHERE = r"""\title{T1 @ T2}\author{A1 @ A2}\maketitle
\section{H1 @ H2}
@ {\bfseries @} {\itshape @} {\sffamily @} {\ttfamily @} {\bfseries\itshape @}
\begin{table}[h]\caption{C1 @ C2}\begin{tabular}{l}@\end{tabular}\end{table}
\cite{a1}
\bibliographystyle{plain}\bibliography{refs}"""


@REAL
@BOTH_WAYS
@pytest.mark.parametrize("language", sorted(WORDS))
def test_no_character_is_lost_at_any_place_of_a_paper(tmp_path, language, way):
    # Arrange
    words = WORDS[language]
    bibliography(tmp_path, "Smith, J.", title=f"{{{words}}}")
    source = document(EVERYWHERE.replace("@", words))
    # Act
    _, _, log = compiled(tmp_path, source, block=way)
    # Assert
    assert lost(log) == set()


def workspace(folder):
    for name in ("00_shared", "01_manuscript", "02_supplementary", "03_revision"):
        shutil.copytree(ROOT / name, folder / name, symlinks=True)
    # The template's figures are made by a step of the compile that this skips.
    for collected in folder.glob("*/contents/*/compiled/FINAL.tex"):
        collected.write_text("\n")
    return folder


@REAL
@pytest.mark.parametrize(
    ("folder", "section", "name"),
    [
        ("01_manuscript", "results.tex", "manuscript"),
        ("02_supplementary", "results.tex", "supplementary"),
        ("03_revision", "introduction.tex", "revision"),
    ],
)
def test_no_document_of_a_paper_loses_a_character(tmp_path, folder, section, name):
    # Arrange
    paper = workspace(tmp_path)
    (paper / folder / "contents" / section).write_text(WORDS["ja"], encoding="utf-8")
    script = ROOT / "scripts" / "python" / "compile_tex_structure.py"
    source = f"{folder}/{name}.tex"
    subprocess.run(
        [sys.executable, str(script), f"{folder}/base.tex", source, "-q"], cwd=paper
    )
    # Act
    subprocess.run(
        ["xelatex", "-interaction=nonstopmode", source], cwd=paper, capture_output=True
    )
    # Assert
    log = (paper / f"{name}.log").read_text("utf-8", errors="replace")
    assert ("Output written" in log, lost(log)) == (True, set())


def test_a_section_preview_has_the_font_of_its_paper(tmp_path):
    # Arrange
    paper = workspace(tmp_path)
    contents = paper / "01_manuscript" / "contents"
    (contents / "methods.tex").write_text("实验结果说明", encoding="utf-8")
    made = tmp_path / "preview.tex"
    script = ROOT / "scripts" / "python" / "tex_snippet2full.py"
    # Act
    subprocess.run(
        [sys.executable, str(script), "--body-text", "直海", "--output", str(made)]
        + ["--project-root", str(paper), "--document", "01_manuscript"],
        check=True,
    )
    # Assert
    assert "Noto Serif CJK SC" in made.read_text("utf-8")


@REAL
@BOTH_WAYS
def test_a_sign_beside_japanese_words_of_an_english_paper_is_printed(tmp_path, way):
    # Arrange
    source = document("Most of this paper is English, with ① 脳 ― and Ⅲ.")
    # Act
    _, _, log = compiled(tmp_path, source, block=way)
    # Assert
    assert lost(log) == set()


@REAL
@pytest.mark.parametrize(
    "package", [pytest.param("xeCJK", marks=XECJK_WHOLE), "fontspec"]
)
def test_a_package_without_a_font_gets_one_with_japanese_letters(tmp_path, package):
    # Arrange: xeCJK alone takes a Chinese font, fontspec alone Latin letters
    source = document("脳の骨を直す。", f"\\usepackage{{{package}}}")
    # Act
    _, text, _ = compiled(tmp_path, source)
    # Assert
    assert "脳の骨を直す。" in "".join(text.split())


@REAL
def test_a_main_font_that_has_the_letters_is_used_for_them(tmp_path):
    # Arrange
    preamble = "\\usepackage{fontspec}\n\\setmainfont{Noto Sans CJK JP}"
    # Act
    compiled(tmp_path, document("脳の骨を直す。", preamble))
    fonts = subprocess.run(
        ["pdffonts", "paper.pdf"], cwd=tmp_path, capture_output=True, text=True
    ).stdout
    # Assert
    assert ("NotoSansCJK" in fonts, "NotoSerifCJK" in fonts) == (True, False)


@REAL
def test_a_letter_that_the_authors_font_lacks_is_named_in_the_log(tmp_path):
    # Arrange
    preamble = (
        "\\usepackage{fontspec}\n\\newfontfamily\\jp{lmroman10-regular.otf}"
    )
    # Act
    _, _, log = compiled(tmp_path, document("{\\jp 脳}", preamble))
    # Assert
    assert lost(log) == {"脳"}


@REAL
def test_every_letter_is_in_the_pdf(tmp_path):
    # Arrange
    sentence = "試料は800℃で2時間焼結し、強度（MPa）を測定した。"
    # Act
    _, text, _ = compiled(tmp_path, document(f"We sintered it. {sentence} The end."))
    # Assert
    assert sentence in "".join(text.split()) and "We sintered it." in text


@REAL
def test_a_long_paragraph_breaks_inside_the_margins(tmp_path):
    # Arrange
    body = "湿度の高い環境では、ガラスの強度が時間とともに低下することが知られている。" * 12
    # Act
    _, _, log = compiled(tmp_path, document(body))
    # Assert
    assert "Overfull" not in log


@REAL
def test_a_server_without_a_font_makes_no_pdf_and_says_why(tmp_path):
    # Arrange: the same document, looking for fonts that no machine has
    def no_fonts(text):
        return text.replace("IfFontExistsTF{", "IfFontExistsTF{absent ")

    # Act
    code, text, log = compiled(tmp_path, document("焼結した。"), block=no_fonts)
    # Assert
    assert (code != 0, text, "packages are missing on this server" in log) == (
        True,
        "",
        True,
    )


# EOF
