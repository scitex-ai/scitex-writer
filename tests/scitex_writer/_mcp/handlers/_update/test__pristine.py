#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_mcp/handlers/_update/test__pristine.py

"""update-project refreshes a wordcount.tex the author never edited.

The word-count line's nouns live in the project's own
``01_manuscript/contents/wordcount.tex`` (user content), so the singular/plural
fix reached only new projects. A file byte-identical to an earlier shipped
default is template text and gets the current default; an edited file is the
author's and stays. No mocks: real files in a sandbox project, the repository
itself as the template source.
"""

from pathlib import Path

from scitex_writer._mcp.handlers._update._pristine import (
    refresh_pristine_contents,
)

_REPO_ROOT = Path(__file__).resolve().parents[5]
_REL = "01_manuscript/contents/wordcount.tex"

#: The default shipped from 2026-11-22 (f41abe20) until the plural fix.
_OLD_DEFAULT = '%% -*- coding: utf-8 -*-\n%% File: 01_manuscript/contents/wordcount.tex\n\\noindent\\small\n\\readwordcount{./01_manuscript/contents/wordcounts/figure_count.txt} figures,\n\\scitextabletotal{} tables,\n\\readwordcount{./01_manuscript/contents/wordcounts/abstract_count.txt} words for abstract, and\n\\readwordcount{./01_manuscript/contents/wordcounts/imrd_count.txt} words for main text\n(\\readwordcount{./01_manuscript/contents/wordcounts/introduction_count.txt} for introduction,\n\\readwordcount{./01_manuscript/contents/wordcounts/methods_count.txt} for methods,\n\\readwordcount{./01_manuscript/contents/wordcounts/results_count.txt} for results,\n\\readwordcount{./01_manuscript/contents/wordcounts/discussion_count.txt} for discussion)\n\\normalsize\n\n%%%% EOF'

#: The default shipped from the plural fix until the Japanese line.
_ENGLISH_ONLY_DEFAULT = '%% -*- coding: utf-8 -*-\n%% File: 01_manuscript/contents/wordcount.tex\n\\noindent\\small\n\\readwordcountnoun{./01_manuscript/contents/wordcounts/figure_count.txt}{figure}{figures},\n\\scitextabletotalnoun{table}{tables},\n\\readwordcountnoun{./01_manuscript/contents/wordcounts/abstract_count.txt}{word}{words} for abstract, and\n\\readwordcountnoun{./01_manuscript/contents/wordcounts/imrd_count.txt}{word}{words} for main text\n(\\readwordcount{./01_manuscript/contents/wordcounts/introduction_count.txt} for introduction,\n\\readwordcount{./01_manuscript/contents/wordcounts/methods_count.txt} for methods,\n\\readwordcount{./01_manuscript/contents/wordcounts/results_count.txt} for results,\n\\readwordcount{./01_manuscript/contents/wordcounts/discussion_count.txt} for discussion)\n\\normalsize\n\n%%%% EOF'


def _project(tmp_path: Path, text: str) -> Path:
    project = tmp_path / "paper"
    target = project / _REL
    target.parent.mkdir(parents=True)
    target.write_text(text, encoding="utf-8")
    return project


def test_unedited_old_default_gets_the_current_default(tmp_path):
    # Arrange
    project = _project(tmp_path, _OLD_DEFAULT)
    # Act
    refresh_pristine_contents(_REPO_ROOT, project, tmp_path / "bak", dry_run=False)
    # Assert
    assert (project / _REL).read_bytes() == (_REPO_ROOT / _REL).read_bytes()


def test_the_english_only_default_gets_the_current_default(tmp_path):
    # Arrange
    project = _project(tmp_path, _ENGLISH_ONLY_DEFAULT)
    # Act
    refresh_pristine_contents(_REPO_ROOT, project, tmp_path / "bak", dry_run=False)
    # Assert
    assert "\\scitexcountline" in (project / _REL).read_text(encoding="utf-8")


def test_an_edited_english_only_line_is_left_alone(tmp_path):
    # Arrange
    edited = _ENGLISH_ONLY_DEFAULT.replace("for main text", "in total")
    project = _project(tmp_path, edited)
    # Act
    refresh_pristine_contents(_REPO_ROOT, project, tmp_path / "bak", dry_run=False)
    # Assert
    assert (project / _REL).read_text(encoding="utf-8") == edited


def test_refreshed_file_is_backed_up_first(tmp_path):
    # Arrange
    project = _project(tmp_path, _OLD_DEFAULT)
    # Act
    refresh_pristine_contents(_REPO_ROOT, project, tmp_path / "bak", dry_run=False)
    # Assert
    assert (tmp_path / "bak" / _REL).read_text(encoding="utf-8") == _OLD_DEFAULT


def test_edited_file_is_left_alone(tmp_path):
    # Arrange
    edited = _OLD_DEFAULT.replace("figures,", "panels,")
    project = _project(tmp_path, edited)
    # Act
    refresh_pristine_contents(_REPO_ROOT, project, tmp_path / "bak", dry_run=False)
    # Assert
    assert (project / _REL).read_text(encoding="utf-8") == edited


def test_dry_run_reports_without_writing(tmp_path):
    # Arrange
    project = _project(tmp_path, _OLD_DEFAULT)
    # Act
    reported = refresh_pristine_contents(
        _REPO_ROOT, project, tmp_path / "bak", dry_run=True
    )
    # Assert
    assert (reported, (project / _REL).read_text(encoding="utf-8")) == (
        [_REL],
        _OLD_DEFAULT,
    )


def test_current_default_needs_no_refresh(tmp_path):
    # Arrange
    project = _project(tmp_path, (_REPO_ROOT / _REL).read_text(encoding="utf-8"))
    # Act
    reported = refresh_pristine_contents(
        _REPO_ROOT, project, tmp_path / "bak", dry_run=False
    )
    # Assert
    assert reported == []


# EOF
