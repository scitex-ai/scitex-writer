#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test__project_bibs.py

"""The .bib an author puts in the project's main folder reaches the merge."""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

import pytest  # noqa: E402

pytest.importorskip("bibtexparser")

from merge_bibliographies import merge_bibtex_files  # noqa: E402

from _project_bibs import project_bib_files  # noqa: E402


@pytest.fixture
def bib_dir(tmp_path):
    (tmp_path / "references.bib").write_text(
        "@article{baker2016, title={Leaves}, year={2016}}\n"
    )
    folder = tmp_path / ".scitex" / "writer" / "00_shared" / "bib_files"
    folder.mkdir(parents=True)
    return folder


def test_the_file_in_the_main_folder_is_found(bib_dir, tmp_path):
    # Arrange
    expected = [tmp_path / "references.bib"]
    # Act
    found = project_bib_files(bib_dir)
    # Assert
    assert found == expected


def test_a_folder_that_is_no_writer_project_has_none(tmp_path):
    # Arrange
    (tmp_path / "references.bib").write_text("@misc{a}")
    # Act
    found = project_bib_files(tmp_path / "bibs")
    # Assert
    assert found == []


def test_its_entry_is_in_the_merged_bibliography(bib_dir):
    # Arrange
    merged = bib_dir / "bibliography.bib"
    # Act
    merge_bibtex_files(bib_dir, verbose=False, include_output=True)
    # Assert
    assert "baker2016" in merged.read_text()


# EOF
