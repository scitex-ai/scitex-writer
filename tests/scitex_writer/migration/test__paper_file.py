#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/migration/test__paper_file.py

"""Every kind of file that is offered can be brought in."""

import io
import sys
import zipfile
from pathlib import Path

import pytest

import scitex_writer
from scitex_writer.migration._paper_file import looks_like_paper, read_paper_file
from scitex_writer.migration._zip_files import ZipRefused

sys.path.insert(0, str(Path(__file__).parent))

from _word_file import japanese_paper

_MAIN = (
    "\\documentclass{article}\\title{Shade}\\begin{document}"
    "\\section{Introduction} See \\includegraphics{leaf.pdf}.\\end{document}"
)


def _zip(**files) -> io.BytesIO:
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, text in files.items():
            archive.writestr(name.replace("_", "."), text)
    stream.seek(0)
    return stream


def _refusal(read, *arguments) -> ZipRefused:
    """What ``read`` refuses with."""
    try:
        read(*arguments)
    except ZipRefused as refused:
        return refused
    raise AssertionError("not refused")


def test_a_host_learns_which_files_are_papers():
    # Arrange
    expected = (".zip", ".docx")
    # Act
    suffixes = scitex_writer.migration.PAPER_SUFFIXES
    # Assert
    assert suffixes == expected


@pytest.mark.parametrize("suffix", scitex_writer.migration.PAPER_SUFFIXES)
def test_every_suffix_that_is_offered_can_be_read(tmp_path, suffix):
    # Arrange
    source = {".zip": _zip(main_tex=_MAIN), ".docx": japanese_paper()}[suffix]
    # Act
    paper = read_paper_file(source, f"Paper{suffix.upper()}", tmp_path)
    # Assert
    assert paper.title


def test_a_single_tex_file_is_read(tmp_path):
    # Arrange
    source = io.BytesIO(_MAIN.encode())
    # Act
    paper = read_paper_file(source, "paper.tex", tmp_path)
    # Assert
    assert paper.title == "Shade"


def test_a_picture_that_is_already_in_the_project_is_not_missing(tmp_path):
    # Arrange
    project, folder = tmp_path / "project", tmp_path / "new"
    project.mkdir()
    folder.mkdir()
    (project / "leaf.pdf").touch()
    # Act
    paper = read_paper_file(io.BytesIO(_MAIN.encode()), "p.tex", folder, project)
    # Assert
    assert "picture_missing" not in [note.code for note in paper.notes]


def test_another_kind_of_file_is_refused(tmp_path):
    # Arrange
    source = io.BytesIO(b"%PDF")
    # Act
    refused = _refusal(read_paper_file, source, "paper.pdf", tmp_path)
    # Assert
    assert str(refused) == "Choose a .zip, .docx or .tex file."


def test_a_zip_of_data_is_not_offered_as_a_paper(tmp_path):
    # Arrange
    path = tmp_path / "data.zip"
    path.write_bytes(_zip(values_csv="1").getvalue())
    # Act
    offered = looks_like_paper(path)
    # Assert
    assert not offered


# EOF
