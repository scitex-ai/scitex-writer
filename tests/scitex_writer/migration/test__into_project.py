#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/migration/test__into_project.py

"""A paper goes into a project; what was there is kept, or nothing changes."""

import pytest

from scitex_writer._utils._workspace_files import WorkspaceFiles
from scitex_writer.migration._into_project import (
    ProjectChanged,
    bring_in,
    plan_import,
)
from scitex_writer.migration._paper import Paper
from scitex_writer.migration._paper_authors import Authors
from scitex_writer.migration._paper_sections import Sections

_INTRO = "01_manuscript/contents/introduction.tex"
_FIGURES = "01_manuscript/contents/figures/caption_and_media"


@pytest.fixture
def project(tmp_path):
    """``<project>/.scitex/writer`` with a text somebody wrote."""
    top = tmp_path / "project"
    workspace = top / ".scitex" / "writer"
    (workspace / _FIGURES).mkdir(parents=True)
    (workspace / _INTRO).write_text("My own words.")
    (workspace / _FIGURES / "01_old.tex").write_text("Old caption")
    (workspace / "00_shared" / "bib_files").mkdir(parents=True)
    (workspace / "00_shared" / "bib_files" / "bibliography.bib").write_text("@misc{a}")
    return top


@pytest.fixture
def files(project):
    return WorkspaceFiles(project / ".scitex" / "writer")


@pytest.fixture
def paper(tmp_path):
    picture = tmp_path / "leaf.pdf"
    picture.write_bytes(b"%PDF")
    return Paper(
        main="main.tex",
        title="Shade",
        authors=Authors(r"\author{A. Visitor}", ["A. Visitor"]),
        abstract="Long leaves.",
        sections=Sections(texts={"introduction": r"\section{Introduction} New."}),
        bibliographies={"refs.bib": "@misc{b}"},
        files={"figures/leaf.pdf": picture},
    )


def _fails(kind, *arguments) -> bool:
    """Whether the import stops with an error of this kind."""
    try:
        bring_in(*arguments)
    except kind:
        return True
    return False


def test_the_plan_names_what_is_replaced(files, paper):
    # Arrange
    expected = [_INTRO]
    # Act
    plan = plan_import(files, paper)
    # Assert
    assert plan.replaced == expected


def test_the_plan_names_what_is_taken_out(files, paper):
    # Arrange
    expected = [f"{_FIGURES}/01_old.tex", "00_shared/bib_files/bibliography.bib"]
    # Act
    plan = plan_import(files, paper)
    # Assert
    assert plan.taken_out == expected


def test_planning_changes_nothing(files, paper, project):
    # Arrange
    before = sorted(project.rglob("*"))
    # Act
    plan_import(files, paper)
    # Assert
    assert sorted(project.rglob("*")) == before


def test_the_text_of_the_paper_is_in_the_editor(files, paper):
    # Arrange
    expected = r"\section{Introduction} New."
    # Act
    bring_in(files, paper)
    # Assert
    assert expected in files.read_text(_INTRO)


def test_a_picture_is_in_the_main_folder_of_the_project(files, paper, project):
    # Arrange
    place = project / "figures" / "leaf.pdf"
    # Act
    bring_in(files, paper)
    # Assert
    assert place.read_bytes() == b"%PDF"


def test_the_replaced_text_is_kept(files, paper):
    # Arrange
    plan = plan_import(files, paper)
    # Act
    _plan, kept = bring_in(files, paper, plan.version)
    # Assert
    assert files.read_text(f"{kept}/writer/{_INTRO}") == "My own words."


def test_the_zip_is_kept(files, paper):
    # Arrange
    original = b"the zip"
    # Act
    _plan, kept = bring_in(files, paper, original=original)
    # Assert
    assert files.read_bytes(f"{kept}/imported.zip") == original


def test_a_text_changed_after_the_plan_is_not_replaced(files, paper):
    # Arrange
    plan = plan_import(files, paper)
    files.write_text(_INTRO, "Newer words.")
    # Act
    refused = _fails(ProjectChanged, files, paper, plan.version)
    # Assert
    assert (refused, files.read_text(_INTRO)) == (True, "Newer words.")


def test_a_failed_import_puts_everything_back(files, paper, project):
    # Arrange: the texts can be written, the picture cannot.
    folder = project / "figures"
    folder.mkdir()
    folder.chmod(0o500)
    # Act
    failed = _fails(OSError, files, paper)
    folder.chmod(0o700)
    # Assert
    assert (failed, files.read_text(_INTRO)) == (True, "My own words.")


def test_a_link_among_the_figures_goes_and_its_picture_stays(files, paper, project):
    # Arrange
    picture = project / "plot.png"
    picture.write_bytes(b"png")
    link = files.workspace / _FIGURES / "02_plot.png"
    link.symlink_to(picture)
    # Act
    bring_in(files, paper)
    # Assert
    assert (link.is_symlink(), picture.read_bytes()) == (False, b"png")


def test_a_journal_somebody_named_stays(files, paper):
    # Arrange
    files.write_text("00_shared/journal_name.tex", r"\journal{Botany}")
    # Act
    plan = plan_import(files, paper)
    # Assert
    assert "00_shared/journal_name.tex" not in plan.replaced


# EOF
