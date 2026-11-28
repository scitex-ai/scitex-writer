#!/usr/bin/env python3
"""The writer template source is configurable, so a clone needs no network.

``clone_writer_project`` clones from, in order: the ``template_url`` argument,
``$SCITEX_WRITER_TEMPLATE_URL``, then the public GitHub template. These tests
build a real local bare repository with real ``git`` and clone from it.
"""

import os
import subprocess
from pathlib import Path

import pytest

from scitex_writer._project._create import (
    TEMPLATE_REPO_URL,
    TEMPLATE_URL_ENV,
    clone_writer_project,
    resolve_template_url,
)

MARKER = "local-template-marker"


def _git(*args, cwd):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
        cwd=str(cwd),
        check=True,
        capture_output=True,
    )


@pytest.fixture
def local_template(tmp_path) -> Path:
    """A bare repository with a ``develop`` branch holding one marker file."""
    work = tmp_path / "template-work"
    work.mkdir()
    _git("init", "-b", "develop", cwd=work)
    (work / "README.md").write_text(MARKER)
    _git("add", "README.md", cwd=work)
    _git("commit", "-m", "template", cwd=work)
    bare = tmp_path / "template.git"
    _git("clone", "--bare", str(work), str(bare), cwd=tmp_path)
    return bare


@pytest.fixture
def template_env(local_template):
    """Point ``$SCITEX_WRITER_TEMPLATE_URL`` at the local template."""
    saved = os.environ.get(TEMPLATE_URL_ENV)
    os.environ[TEMPLATE_URL_ENV] = str(local_template)
    try:
        yield local_template
    finally:
        if saved is None:
            os.environ.pop(TEMPLATE_URL_ENV, None)
        else:
            os.environ[TEMPLATE_URL_ENV] = saved


@pytest.fixture
def no_template_env():
    saved = os.environ.pop(TEMPLATE_URL_ENV, None)
    try:
        yield
    finally:
        if saved is not None:
            os.environ[TEMPLATE_URL_ENV] = saved


class TestResolveTemplateUrl:
    def test_defaults_to_public_template(self, no_template_env):
        # Arrange
        explicit = None
        # Act
        url = resolve_template_url(explicit)
        # Assert
        assert url == TEMPLATE_REPO_URL

    def test_environment_overrides_default(self, template_env):
        # Arrange
        explicit = None
        # Act
        url = resolve_template_url(explicit)
        # Assert
        assert url == str(template_env)

    def test_argument_overrides_environment(self, template_env):
        # Arrange
        explicit = "/srv/mirror/scitex-writer.git"
        # Act
        url = resolve_template_url(explicit)
        # Assert
        assert url == explicit


class TestCloneFromLocalTemplate:
    def test_clone_from_argument_materializes_template(
        self, tmp_path, local_template, no_template_env
    ):
        # Arrange
        target = tmp_path / "paper"
        # Act
        clone_writer_project(str(target), None, template_url=str(local_template))
        # Assert
        assert (target / "README.md").read_text() == MARKER

    def test_clone_from_environment_materializes_template(self, tmp_path, template_env):
        # Arrange
        target = tmp_path / "paper"
        # Act
        clone_writer_project(str(target), None)
        # Assert
        assert (target / "README.md").read_text() == MARKER

    def test_unreachable_template_reports_failure(self, tmp_path, no_template_env):
        # Arrange
        target = tmp_path / "paper"
        # Act
        ok = clone_writer_project(
            str(target), None, template_url=str(tmp_path / "missing.git")
        )
        # Assert
        assert ok is False
