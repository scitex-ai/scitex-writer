#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_project/test__create_default_template_ref.py

"""A new project's template comes from the INSTALLED release, not from develop.

``create-project`` and ``update-project`` used to clone the template's
``develop`` branch, so a pip-installed 2.51.8 created workspaces from whatever
develop held that day -- styles and base.tex the installed engine had never
been released with. The default is now the tag of the installed version,
``v{__version__}``; develop is used only by a development install (or a
template that lacks the tag), and says so.

Every clone here is from a local template repository, never the network.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from scitex_writer._project._create import (
    DEFAULT_TEMPLATE_BRANCH,
    clone_writer_project,
    default_template_ref,
)

_GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
_GIT += ["-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]


def _git(repo: Path, *args: str) -> None:
    subprocess.run(_GIT + list(args), cwd=repo, check=True, capture_output=True)


def _template(tmp_path: Path, *, tag: str | None) -> Path:
    """A template repo whose ``develop`` and ``tag`` hold different titles."""
    repo = tmp_path / "template"
    (repo / "00_shared").mkdir(parents=True)
    (repo / "config").mkdir()
    (repo / "config" / "config_manuscript.yaml").write_text("x: 1\n")
    title = repo / "00_shared" / "title.tex"
    _git(tmp_path, "init", "-q", "-b", DEFAULT_TEMPLATE_BRANCH, str(repo))
    title.write_text("RELEASE\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "release")
    if tag:
        _git(repo, "tag", tag)
    title.write_text("DEVELOP\n")
    _git(repo, "commit", "-qam", "develop moves on")
    return repo


def _installed_tag() -> str:
    return default_template_ref()[0]


def test_a_release_version_clones_its_own_tag():
    # Arrange
    version = "2.51.9"
    # Act
    ref = default_template_ref(version, editable=False)
    # Assert
    assert ref == ("v2.51.9", None)


@pytest.mark.parametrize("version", ["2.52.0.dev3", "2.52.0rc1", "0.0.0+local"])
def test_a_development_version_clones_develop_and_says_so(version):
    # Arrange
    # Act
    ref, warning = default_template_ref(version, editable=False)
    # Assert
    assert (ref, version in (warning or "")) == (DEFAULT_TEMPLATE_BRANCH, True)


def test_an_editable_install_clones_develop_whatever_its_version_says():
    # Arrange
    version = "2.45.3"
    # Act
    ref = default_template_ref(version, editable=True)[0]
    # Assert
    assert ref == DEFAULT_TEMPLATE_BRANCH


def test_a_new_project_gets_the_template_of_the_installed_release(tmp_path):
    # Arrange
    tag = _installed_tag()
    template = _template(tmp_path, tag=tag if tag.startswith("v") else None)
    project = tmp_path / "project"
    # Act
    ok = clone_writer_project(str(project), "none", template_url=str(template))
    # Assert
    expected = "RELEASE" if tag.startswith("v") else "DEVELOP"
    assert (ok, (project / "00_shared" / "title.tex").read_text().strip()) == (
        True,
        expected,
    )


def test_a_template_without_the_release_tag_falls_back_to_develop(tmp_path):
    # Arrange
    template = _template(tmp_path, tag=None)
    project = tmp_path / "project"
    # Act
    ok = clone_writer_project(str(project), "none", template_url=str(template))
    # Assert
    assert (ok, (project / "00_shared" / "title.tex").read_text().strip()) == (
        True,
        "DEVELOP",
    )


def test_an_explicit_tag_still_wins(tmp_path):
    # Arrange
    template = _template(tmp_path, tag="v0.0.1")
    project = tmp_path / "project"
    # Act
    ok = clone_writer_project(
        str(project), "none", tag="v0.0.1", template_url=str(template)
    )
    # Assert
    assert (ok, (project / "00_shared" / "title.tex").read_text().strip()) == (
        True,
        "RELEASE",
    )


@pytest.fixture
def template_url_env(tmp_path):
    """``$SCITEX_WRITER_TEMPLATE_URL`` -> a local template tagged like the install."""
    tag = _installed_tag()
    template = _template(tmp_path, tag=tag if tag.startswith("v") else None)
    key = "SCITEX_WRITER_TEMPLATE_URL"
    saved = os.environ.get(key)
    os.environ[key] = str(template)
    try:
        yield tag
    finally:
        if saved is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = saved


def test_update_source_clones_the_installed_release(template_url_env):
    # Arrange
    from scitex_writer._mcp.handlers._update._source import _clone_from_github

    tag = template_url_env
    # Act
    source, is_temp = _clone_from_github(None, None)
    title = (source / "00_shared" / "title.tex").read_text().strip()
    # Assert
    expected = "RELEASE" if tag.startswith("v") else "DEVELOP"
    assert (is_temp, title) == (True, expected)


# EOF
