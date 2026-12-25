#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_compile/test__project_images.py

r"""``\includegraphics{figures/x.pdf}`` finds the picture in the project's main folder."""

import pytest

from scitex_writer._compile._project_images import link_project_pictures, pictures
from scitex_writer._compile.content import project_pictures

_LINKS = "01_manuscript/contents/figures/compiled/from_project"


@pytest.fixture
def workspace(tmp_path):
    place = tmp_path / "project" / ".scitex" / "writer"
    place.mkdir(parents=True)
    figures = tmp_path / "project" / "figures"
    figures.mkdir()
    (figures / "leaf.pdf").write_bytes(b"%PDF")
    return place


def _linked(text, workspace, refuse=lambda path: False):
    return link_project_pictures(text, workspace, _LINKS, refuse)


def test_the_picture_is_named_by_a_link_in_the_writer_folder(workspace):
    # Arrange
    text = r"\includegraphics[width=5cm]{figures/leaf.pdf}"
    # Act
    linked = _linked(text, workspace)
    # Assert
    assert linked == rf"\includegraphics[width=5cm]{{{_LINKS}/figures/leaf.pdf}}"


def test_the_link_leads_to_the_picture(workspace):
    # Arrange
    link = workspace / _LINKS / "figures" / "leaf.pdf"
    # Act
    _linked(r"\includegraphics{figures/leaf.pdf}", workspace)
    # Assert
    assert link.read_bytes() == b"%PDF"


def test_a_name_without_an_ending_is_found(workspace):
    # Arrange
    text = r"\includegraphics{figures/leaf}"
    # Act
    linked = _linked(text, workspace)
    # Assert
    assert linked.endswith("figures/leaf.pdf}")


def test_a_picture_of_the_writer_folder_comes_first(workspace):
    # Arrange
    (workspace / "figures").mkdir()
    (workspace / "figures" / "leaf.pdf").write_bytes(b"%PDF own")
    text = r"\includegraphics{figures/leaf.pdf}"
    # Act
    linked = _linked(text, workspace)
    # Assert
    assert linked == text


def test_a_picture_that_may_not_be_read_is_left_as_written(workspace):
    # Arrange
    text = r"\includegraphics{figures/leaf.pdf}"
    # Act
    linked = _linked(text, workspace, refuse=lambda path: True)
    # Assert
    assert linked == text


@pytest.mark.parametrize(
    "text",
    [
        r"\includegraphics{../figures/leaf.pdf}",
        r"\includegraphics{/etc/leaf.pdf}",
        r"\includegraphics{\folder/leaf.pdf}",
        r"% \includegraphics{figures/leaf.pdf}",
    ],
)
def test_other_names_are_not_looked_for(text):
    # Arrange
    nothing = []
    # Act
    found = list(pictures(text))
    # Assert
    assert found == nothing


def test_a_preview_finds_the_picture_of_the_project(workspace):
    # Arrange
    text = r"\includegraphics{figures/leaf}"
    # Act
    found = project_pictures(text, str(workspace))
    # Assert
    assert list(found) == ["figures/leaf.pdf"]


# EOF
