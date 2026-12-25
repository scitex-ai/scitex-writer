#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/migration/test__paper.py

"""A paper is read from its files, and what does not come along is said."""

import pytest

from scitex_writer.migration._paper import MAX_TEXT, read_paper
from scitex_writer.migration._zip_files import ZipRefused

_MAIN = r"""\documentclass[11pt]{article}
\usepackage{graphicx}
\graphicspath{{img/}}
\title{Shade {\em and} leaves\thanks{Preprint.}}
\author{A. Visitor}
\begin{document}
\maketitle
\begin{abstract}Leaves were long.\end{abstract}
\section{Introduction}
Known \cite{baker}.
\input{parts/results}
\bibliographystyle{plainnat}
\bibliography{refs}
\end{document}
"""


def _write(root, files):
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


@pytest.fixture
def paper(tmp_path):
    return read_paper(
        _write(
            tmp_path,
            {
                "main.tex": _MAIN,
                "parts/results.tex": "\\section{Results}\n\\includegraphics{leaf}",
                "refs.bib": "@misc{baker, title={B}}",
                "img/leaf.png": "png",
                "img/lost.eps": "eps",
            },
        )
    )


def _codes(paper) -> list:
    return [note.code for note in paper.notes]


def test_the_title_is_read_whole(paper):
    # Arrange
    expected = r"Shade {\em and} leaves"
    # Act
    title = paper.title
    # Assert
    assert title == expected


def test_the_abstract_is_read(paper):
    # Arrange
    expected = "Leaves were long."
    # Act
    abstract = paper.abstract
    # Assert
    assert abstract == expected


def test_a_section_in_a_file_of_its_own_is_read(paper):
    # Arrange
    name = "results"
    # Act
    text = paper.sections.texts[name]
    # Assert
    assert text.startswith(r"\section{Results}")


def test_a_picture_is_named_by_its_path_in_the_zip(paper):
    # Arrange
    name = "results"
    # Act
    text = paper.sections.texts[name]
    # Assert
    assert r"\includegraphics{img/leaf.png}" in text


def test_the_bibliography_comes_along(paper):
    # Arrange
    expected = {"refs.bib": "@misc{baker, title={B}}"}
    # Act
    found = paper.bibliographies
    # Assert
    assert found == expected


def test_what_does_not_come_along_is_said(paper):
    # Arrange
    expected = ["layout", "title_note", "reference_style"]
    # Act
    codes = _codes(paper)
    # Assert
    assert codes == expected


def test_references_written_in_the_text_become_a_bib_file(tmp_path):
    # Arrange
    body = (
        "\\documentclass{article}\\begin{document}\\section{A}\\cite{x}\n"
        "\\begin{thebibliography}{9}\\bibitem{x} A. One. \\newblock A book."
        "\\end{thebibliography}\\end{document}"
    )
    # Act
    paper = read_paper(_write(tmp_path, {"main.tex": body}))
    # Assert
    assert paper.bibliographies["references_of_the_paper.bib"] == (
        "@misc{x,\n  key = {x},\n  note = {A. One. A book.}\n}\n"
    )


def test_missing_files_are_named(tmp_path):
    # Arrange
    body = (
        "\\documentclass{article}\\begin{document}\\input{gone}"
        "\\includegraphics{nofile.png}\\bibliography{nobib}\\end{document}"
    )
    # Act
    notes = {n.code: n.names for n in read_paper(_write(tmp_path, {"m.tex": body})).notes}
    # Assert
    assert (notes["input_missing"], notes["picture_missing"], notes["bib_missing"]) == (
        "gone",
        "nofile.png",
        "nobib",
    )


def test_a_picture_latex_cannot_print_is_named(tmp_path):
    # Arrange
    body = (
        "\\documentclass{article}\\begin{document}"
        "\\includegraphics{leaf}\\end{document}"
    )
    # Act
    paper = read_paper(_write(tmp_path, {"main.tex": body, "leaf.eps": "eps"}))
    # Assert
    assert "picture_format" in _codes(paper)


def test_a_file_outside_the_zip_is_never_read(tmp_path):
    # Arrange
    root = tmp_path / "zip"
    (tmp_path / "secret.tex").write_text("SECRET")
    body = "\\documentclass{article}\\begin{document}\\input{../secret}\\end{document}"
    # Act
    paper = read_paper(_write(root, {"main.tex": body}))
    # Assert
    assert "SECRET" not in str(paper.sections.texts)


def test_a_folder_without_a_paper_is_refused(tmp_path):
    # Arrange
    root = _write(tmp_path, {"notes.tex": "No class here."})
    # Act
    with pytest.raises(ZipRefused) as refused:
        read_paper(root)
    # Assert
    assert refused.value.code == "no_paper"


def test_files_that_multiply_the_text_are_refused(tmp_path):
    # Arrange
    files = {"main.tex": "\\documentclass{article}\\begin{document}\\input{f0}\\end{document}"}
    for n in range(9):
        files[f"f{n}.tex"] = f"\\input{{f{n + 1}}}" * 10
    files["f9.tex"] = "x" * (MAX_TEXT // 1000)
    # Act
    with pytest.raises(ZipRefused) as refused:
        read_paper(_write(tmp_path, files))
    # Assert
    assert refused.value.code == "text_too_large"


# EOF
