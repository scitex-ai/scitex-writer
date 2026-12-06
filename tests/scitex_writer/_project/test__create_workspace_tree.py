#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_project/test__create_workspace_tree.py

"""A new project gets the workspace tree of the template, not the whole repo.

The template is the scitex-writer repository itself. A whole clone put the
package source, tests, docs and tooling (~45 MB) into every project, plus an
absolute symlink into the template author's home directory. These tests build
a real local template repository with that shape and create projects from it
with real ``git``.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from scitex_writer._project._create import (
    WORKSPACE_TEMPLATE_DIRS,
    clone_writer_project,
    drop_escaping_links,
)


def _git(*args, cwd):
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.org",
            # Hermetic: no machine-wide hooks rewrite the template commit.
            "-c",
            "core.hooksPath=/dev/null",
            *args,
        ],
        cwd=str(cwd),
        check=True,
        capture_output=True,
    )


def _write(root: Path, rel: str, text: str = "x") -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


@pytest.fixture
def template(tmp_path) -> Path:
    """A bare template repository shaped like scitex-writer (develop branch)."""
    work = tmp_path / "template-work"
    work.mkdir()
    _git("init", "-b", "develop", cwd=work)
    for rel in (
        "00_shared/title.tex",
        "00_shared/latex_styles/packages.tex",
        "01_manuscript/base.tex",
        "02_supplementary/base.tex",
        "03_revision/base.tex",
        "config/config_manuscript.yaml",
        "config/load_config.sh",
        "compile.sh",
        "scripts/shell/compile_manuscript.sh",
        "scripts/build_docs.py",
        "src/scitex_writer/__init__.py",
        "tests/test_x.py",
        "docs/index.rst",
        "README.md",
        ".gitignore",
    ):
        _write(work, rel)
    (work / "01_manuscript" / "contents").mkdir(parents=True)
    os.symlink(
        "../../00_shared/latex_styles", work / "01_manuscript/contents/latex_styles"
    )
    (work / "00_shared" / "scholar").mkdir()
    os.symlink(
        "/home/someone/.scitex/scholar/library", work / "00_shared/scholar/library"
    )
    _git("add", "-A", cwd=work)
    _git("commit", "-m", "template", cwd=work)
    bare = tmp_path / "template.git"
    _git("clone", "--bare", str(work), str(bare), cwd=tmp_path)
    return bare


def _create(template: Path, tmp_path: Path, strategy="child") -> Path:
    project = tmp_path / "paper"
    assert clone_writer_project(str(project), strategy, template_url=str(template))
    return project


def _tracked(project: Path) -> set[str]:
    out = subprocess.run(
        ["git", "ls-files"], cwd=project, capture_output=True, text=True, check=True
    )
    return set(out.stdout.split())


class TestWorkspaceTree:
    def test_package_source_tests_and_tooling_are_not_copied(self, template, tmp_path):
        # Arrange
        project = _create(template, tmp_path)
        # Act
        present = {
            p
            for p in ("src", "tests", "docs", "scripts", "compile.sh")
            if (project / p).exists()
        }
        # Assert
        assert present == set()

    def test_the_manuscript_tree_and_config_are_copied(self, template, tmp_path):
        # Arrange
        project = _create(template, tmp_path)
        # Act
        missing = [d for d in WORKSPACE_TEMPLATE_DIRS if not (project / d).is_dir()]
        # Assert
        assert (missing, (project / "01_manuscript" / "base.tex").is_file()) == (
            [],
            True,
        )

    def test_the_engine_config_script_is_not_copied(self, template, tmp_path):
        # Arrange
        project = _create(template, tmp_path)
        # Act
        config = sorted(p.name for p in (project / "config").iterdir())
        # Assert
        assert config == ["config_manuscript.yaml"]

    def test_absolute_symlinks_are_dropped(self, template, tmp_path):
        # Arrange
        project = _create(template, tmp_path)
        # Act
        link = project / "00_shared" / "scholar" / "library"
        # Assert
        assert not os.path.lexists(link)

    def test_links_inside_the_workspace_are_kept(self, template, tmp_path):
        # Arrange
        project = _create(template, tmp_path)
        # Act
        link = project / "01_manuscript" / "contents" / "latex_styles"
        # Assert
        assert os.readlink(link) == "../../00_shared/latex_styles"

    def test_child_repository_commits_only_the_workspace(self, template, tmp_path):
        # Arrange
        project = _create(template, tmp_path)
        # Act
        tracked = _tracked(project)
        # Assert
        assert not any(p.startswith(("src/", "tests/", "scripts/")) for p in tracked)

    def test_origin_strategy_keeps_the_whole_template(self, template, tmp_path):
        # Arrange: "origin" is for working ON the template.
        project = _create(template, tmp_path, strategy="origin")
        # Act
        present = (project / "src").is_dir() and (project / "tests").is_dir()
        # Assert
        assert present


class TestDropEscapingLinks:
    def test_link_climbing_out_of_the_workspace_is_dropped(self, tmp_path):
        # Arrange
        ws = tmp_path / "ws"
        (ws / "a").mkdir(parents=True)
        os.symlink("../../outside", ws / "a" / "escape")
        # Act
        removed = drop_escaping_links(ws)
        # Assert
        assert removed == [ws / "a" / "escape"]


class TestScriptsLiveInTheEngine:
    def test_a_workspace_without_scripts_passes_the_scripts_check(self, tmp_path):
        # Arrange: since 2.49 the compile scripts ship in the package.
        from scitex_writer._utils._verify_tree_structure import (
            _validate_scripts_structure,
        )

        workspace = tmp_path / "ws"
        workspace.mkdir()
        # Act
        valid = _validate_scripts_structure(workspace)
        # Assert
        assert valid is True


# EOF
