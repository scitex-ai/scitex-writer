#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/test_bib_keeps_the_rest.py

"""Removing or merging entries changes nothing else in the author's .bib file."""

import pytest

from scitex_writer import bib

_CUSTOM = """% Reviews
@article{A1,
  title = {One {Nested} title},
  doi = {10.1/one}
}
% read this one again
 @article{B2, title = {Two}}

@comment{jabref-meta: x}


@article{C3, title = {Three}}
"""


@pytest.fixture
def files(tmp_path):
    folder = tmp_path / "00_shared" / "bib_files"
    folder.mkdir(parents=True)
    (folder / "custom.bib").write_text(_CUSTOM, encoding="utf-8")
    return tmp_path, folder


def test_only_the_named_entry_is_removed(files):
    # Arrange
    project, folder = files
    start, end = _CUSTOM.index("@article{A1"), _CUSTOM.index("% read")
    # Act
    bib.remove(str(project), "A1")
    # Assert
    left = (folder / "custom.bib").read_text(encoding="utf-8")
    assert left == _CUSTOM[:start] + _CUSTOM[end:]


def test_an_entry_without_an_end_is_not_removed(files):
    # Arrange
    project, folder = files
    broken = "@article{D4, title = {Four}\n" + _CUSTOM
    (folder / "custom.bib").write_text(broken, encoding="utf-8")
    # Act
    result = bib.remove(str(project), "D4")
    # Assert
    kept = (folder / "custom.bib").read_text(encoding="utf-8") == broken
    assert (result["success"], kept) == (False, True)


_CORRECTED = "% corrected by hand\n@article{A1,\n  title = {One},\n  doi = {10.1/right}\n}\n"


def test_a_corrected_entry_and_its_comment_stay(files):
    # Arrange
    project, folder = files
    (folder / "bibliography.bib").write_text(_CORRECTED, encoding="utf-8")
    # Act
    bib.merge(str(project))
    # Assert
    merged = (folder / "bibliography.bib").read_text(encoding="utf-8")
    assert merged.startswith(_CORRECTED) and "10.1/one" not in merged


def test_the_difference_is_reported(files):
    # Arrange
    project, folder = files
    (folder / "bibliography.bib").write_text(_CORRECTED, encoding="utf-8")
    # Act
    result = bib.merge(str(project))
    # Assert
    assert result["differs"] == [{"key": "A1", "file": "custom.bib"}]


def test_a_second_merge_changes_nothing(files):
    # Arrange
    project, folder = files
    count = bib.merge(str(project))["entry_count"]
    first = (folder / "bibliography.bib").read_bytes()
    # Act
    result = bib.merge(str(project))
    # Assert
    same = (folder / "bibliography.bib").read_bytes() == first
    assert (same, result["differs"], result["entry_count"]) == (True, [], count)


# EOF
