#!/usr/bin/env python3
# File: tests/scripts/python/test__reference_list.py

r"""A PDF without its references is no success, and a correct paper passes.

The first tests read what LaTeX writes to its files; the last ones compile
small documents with real pdflatex and BibTeX. Made-up references.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts" / "python"
sys.path.insert(0, str(_SCRIPTS))

from _reference_list import references_not_printed  # noqa: E402

BIB = "\\bibdata{refs}\n"
LEE = "\\bibcite{Lee2021}{{1}{2021}{{Lee}}{{}}}\n"
BIBLATEX = "\\abx@aux@refcontext{nty/global//global/global}\n\\abx@aux@cite{0}{Lee2021}\n"


@pytest.mark.parametrize(
    "aux, bbl, answer",
    [
        ("\\citation{Lee2021}\n" + BIB + LEE, "", (1, [])),
        ("\\citation{lee2021}\n" + BIB + LEE, "", (1, [])),
        ("\\citation{Lee2021}\n" + BIB, "", (1, ["Lee2021"])),
        ("\\citation{Lee2021,Roe2019}\n" + BIB + LEE, "", (2, ["Roe2019"])),
        ("\\citation{*}\n" + BIB + LEE, "", (1, [])),
        ("\\citation{*}\n" + BIB, "", (1, ["*"])),
        ("\\relax\n" + BIB, "", (0, [])),
        ("\\citation{Lee2021}\n", "", (0, [])),
        ("\\citation{Lee2021}\n" + LEE, "", (1, [])),
        ("\\citation{REVTEX42Control}\n\\citation{Lee2021}\n" + BIB + LEE, "", (1, [])),
        (BIBLATEX, "\\entry{Lee2021}{article}{}", (1, [])),
        (BIBLATEX, "", (1, ["Lee2021"])),
    ],
    ids=[
        "printed", "key in other case", "empty list", "one of two", "nocite all",
        "nocite all, empty", "a bibliography but no citation",
        "a letter that cites without a list", "list written by hand",
        "a setting of REVTeX", "biblatex", "biblatex, empty",
    ],
)  # fmt: skip
def test_the_references_that_are_not_printed(aux, bbl, answer):
    # Arrange
    text = aux
    # Act
    found = references_not_printed(text, bbl)
    # Assert
    assert found == answer


def test_a_citation_without_number_is_not_printed():
    # Arrange
    key = "AVeryLongKeyOfAMadeUpReferenceThatBreaksTheLineOfTheLog2021"
    said = f"Package natbib Warning: Citation `{key}' on page 1 undefined on input line 9."
    log = said[:79] + "\n" + said[79:]
    # Act
    found = references_not_printed(
        f"\\citation{{{key}}}\n" + LEE.replace("Lee2021", key), "", log
    )
    # Assert
    assert found == (1, [key])


def _gate(folder, **settings):
    """The gate every engine passes after a compile, on ``folder/m.*``."""
    return subprocess.run(
        [sys.executable, str(_SCRIPTS / "check_compile_artifacts.py"), str(folder),
         "--compiled-tex", str(folder / "m.tex"), "--tex-log", str(folder / "m.log")],
        capture_output=True, text=True, env={"HOME": str(folder), "PATH": "", **settings},
    )  # fmt: skip


def _written(folder, aux):
    (folder / "m.tex").write_text("\\begin{document}\\cite{Lee2021}\\end{document}")
    (folder / "m.log").write_text("Output written on m.pdf (1 page)\n")
    (folder / "m.aux").write_text(aux, encoding="utf-8")
    return folder


@pytest.mark.parametrize(
    "aux, settings, code",
    [
        ("\\citation{Lee2021,Roe2019}\n" + BIB, {}, 1),
        ("\\citation{Lee2021,Roe2019}\n" + BIB + LEE, {}, 0),
        ("\\citation{Lee2021}\n" + BIB, {"SCITEX_WRITER_DRAFT_MODE": "true"}, 0),
    ],
    ids=["empty list", "one of two printed", "draft: one pass, no list yet"],
)
def test_a_pdf_without_its_references_is_no_success(tmp_path, aux, settings, code):
    # Arrange
    folder = _written(tmp_path, aux)
    # Act
    process = _gate(folder, **settings)
    # Assert
    assert process.returncode == code


def test_a_single_reference_that_is_not_printed_is_named(tmp_path):
    # Arrange
    folder = _written(tmp_path, "\\citation{Lee2021,Roe2019}\n" + BIB + LEE)
    # Act
    process = _gate(folder)
    # Assert
    assert "1 of 2 cited references are not printed, there is a [?]" in process.stdout


_REFS = "".join(
    f"@article{{{key}, title={{T}}, author={{{name}}}, journal={{J}}, year=2021}}\n"
    for key, name in (("Lee2021", "Lee, Ann"), ("Roe2019", "Roe, Jo"))
)
_LIST = r"\bibliographystyle{plain}\bibliography{refs}"


def _compiled(folder, body):
    """``body`` as every engine compiles it: a pass, BibTeX, two passes."""
    text = r"\documentclass{article}%s\begin{document}Text. %s\end{document}"
    head, _, rest = body.rpartition("@@")
    (folder / "m.tex").write_text(text % (head, rest))
    (folder / "refs.bib").write_text(_REFS)
    tex = ["pdflatex", "-interaction=nonstopmode", "m.tex"]
    for command in (tex, ["bibtex", "m"], tex, tex):
        subprocess.run(command, cwd=folder, env=dict(os.environ), capture_output=True)
    return folder


needs_tex = pytest.mark.skipif(
    not (shutil.which("pdflatex") and shutil.which("bibtex")),
    reason="needs pdflatex and bibtex",
)

CORRECT = {
    "no citation": "",
    "a bibliography but no citation": _LIST,
    "cited": r"\cite{Lee2021}" + _LIST,
    "natbib": r"\usepackage{natbib}@@\citep[see][p. 2]{Lee2021} \citet{Roe2019}" + _LIST,
    "nocite all": r"\nocite{*}" + _LIST,
    "cited through an own command": r"\newcommand{\see}[1]{\cite{#1}}@@\see{Lee2021}" + _LIST,
    "a command that is only shown": r"\verb|\cite{key}|" + _LIST,
    "list by hand": r"\cite{a}\begin{thebibliography}{9}\bibitem{a}A.\end{thebibliography}",
}


@needs_tex
@pytest.mark.parametrize("body", CORRECT.values(), ids=CORRECT.keys())
def test_a_correct_paper_passes(tmp_path, body):
    # Arrange
    folder = _compiled(tmp_path, body)
    # Act
    process = _gate(folder)
    # Assert
    assert (process.returncode, "[?]" in process.stdout) == (0, False), process.stdout


@needs_tex
def test_a_later_compile_with_an_old_list_passes(tmp_path):
    # Arrange
    _compiled(tmp_path, CORRECT["cited"])
    folder = _compiled(tmp_path, CORRECT["natbib"])
    # Act
    process = _gate(folder)
    # Assert
    assert (process.returncode, "[?]" in process.stdout) == (0, False), process.stdout


@needs_tex
def test_a_real_paper_without_its_list_is_no_success(tmp_path):
    # Arrange
    folder = _compiled(tmp_path, r"\cite{Lee2021}\bibliographystyle{plain}\bibliography{lost}")
    # Act
    process = _gate(folder)
    # Assert
    assert process.returncode == 1, process.stdout


# EOF
