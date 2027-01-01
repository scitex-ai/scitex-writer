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
from scitex_writer._project._workspace_files import (
    VERSION_STAMP_RELPATH,
    WORKSPACE_CONFIG,
    WORKSPACE_GITIGNORE,
    write_workspace_config,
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
        ".github/workflows/ci.yml",
        ".envrc",
        ".env.example",
        "LICENSE",
        "Makefile",
    ):
        _write(work, rel)
    # The repository's own developer ignore list and its committed (stale)
    # provenance stamp -- the two files that describe the repo, not a project.
    _write(work, ".gitignore", "**/*.png\n**/*.csv\n**/*.jpg\n**/*.pdf\n*old*\n")
    _write(
        work,
        "00_shared/scitex_writer_version.tex",
        "\\def\\ScitexWriterVersion{2.13.4}\n",
    )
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

    def test_settings_of_a_shell_are_not_copied(self, template, tmp_path):
        # Arrange
        project = _create(template, tmp_path)
        # Act
        settings = [path.name for path in project.rglob(".env*")]
        # Assert
        assert settings == []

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


class TestParentStrategy:
    """``--git-strategy parent``: the enclosing repository tracks the files."""

    def _create_in_parent(self, template, tmp_path) -> tuple[Path, Path]:
        parent = tmp_path / "research"
        parent.mkdir()
        _git("init", "-b", "main", cwd=parent)
        project = parent / ".scitex" / "writer"
        assert clone_writer_project(str(project), "parent", template_url=str(template))
        return parent, project

    def test_no_nested_repository_is_left(self, template, tmp_path):
        # Arrange
        _, project = self._create_in_parent(template, tmp_path)
        # Act
        nested = os.path.lexists(project / ".git")
        # Assert
        assert nested is False

    def test_only_the_manuscript_workspace_is_copied(self, template, tmp_path):
        # Arrange
        _, project = self._create_in_parent(template, tmp_path)
        # Act
        repo_only = (
            ".github",
            "src",
            "tests",
            "docs",
            "scripts",
            "LICENSE",
            "Makefile",
        )
        present = {p for p in repo_only if os.path.lexists(project / p)}
        # Assert
        assert present == set()

    def test_parent_tracks_workspace_files_not_a_gitlink(self, template, tmp_path):
        # Arrange
        parent, _ = self._create_in_parent(template, tmp_path)
        _git("add", "-A", cwd=parent)
        # Act
        tracked = _tracked(parent)
        # Assert
        assert ".scitex/writer/01_manuscript/base.tex" in tracked


def _check_ignore(project: Path, rel: str) -> int:
    """``git check-ignore`` exit code: 0 = ignored, 1 = not ignored."""
    return subprocess.run(
        ["git", "check-ignore", "-q", "--no-index", rel], cwd=project
    ).returncode


class TestWorkspaceConfig:
    """New projects start with the provenance marks on (operator 2026-12-07)."""

    def test_new_project_turns_provenance_marks_on(self, template, tmp_path):
        # Arrange
        project = _create(template, tmp_path)
        # Act
        lines = (project / "config.yaml").read_text().splitlines()
        # Assert
        assert "clew_presentation: on" in lines

    def test_existing_config_is_never_replaced(self, tmp_path):
        # Arrange
        (tmp_path / "config.yaml").write_text("clew_presentation: off\n")
        # Act
        write_workspace_config(tmp_path)
        # Assert
        assert (tmp_path / "config.yaml").read_text() == "clew_presentation: off\n"

    def test_written_config_is_the_documented_default(self, tmp_path):
        # Arrange
        target = tmp_path / "config.yaml"
        # Act
        write_workspace_config(tmp_path)
        # Assert
        assert target.read_text() == WORKSPACE_CONFIG


class TestWorkspaceGitignore:
    """Media the figure/table gates require must be trackable (dog-food 2026-12-06)."""

    def test_template_repository_gitignore_is_replaced(self, template, tmp_path):
        # Arrange
        project = _create(template, tmp_path)
        # Act
        text = (project / ".gitignore").read_text()
        # Assert
        assert text == WORKSPACE_GITIGNORE

    @pytest.mark.parametrize(
        "rel",
        [
            "01_manuscript/contents/figures/caption_and_media/01_threshold.png",
            "01_manuscript/contents/figures/caption_and_media/02_scatter.jpg",
            "01_manuscript/contents/figures/caption_and_media/03_panel.pdf",
            "01_manuscript/contents/tables/caption_and_media/01_results.csv",
        ],
    )
    def test_figure_and_table_media_are_not_ignored(self, template, tmp_path, rel):
        # Arrange
        project = _create(template, tmp_path)
        _write(project, rel)
        # Act
        code = _check_ignore(project, rel)
        # Assert
        assert code == 1

    def test_latex_build_byproducts_are_ignored(self, template, tmp_path):
        # Arrange
        project = _create(template, tmp_path)
        # Act
        code = _check_ignore(project, "01_manuscript/manuscript.aux")
        # Assert
        assert code == 0


class TestVersionStamp:
    """The project is born stamped with the installed version, not the template's."""

    def test_stamp_names_the_installed_version(self, template, tmp_path):
        # Arrange
        from scitex_writer._mcp.handlers._version_truth import stamp_version

        project = _create(template, tmp_path)
        # Act
        text = (project / VERSION_STAMP_RELPATH).read_text()
        # Assert
        assert f"\\def\\ScitexWriterVersion{{{stamp_version()}}}" in text

    def test_stale_template_version_is_gone(self, template, tmp_path):
        # Arrange
        project = _create(template, tmp_path)
        # Act
        text = (project / VERSION_STAMP_RELPATH).read_text()
        # Assert
        assert "2.13.4" not in text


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


def test_a_workspace_with_text_is_completed_from_the_given_template(template, tmp_path):
    # Arrange: what a project template ships, the text without the scaffold.
    from scitex_writer import ensure_workspace

    project = tmp_path / "project"
    _write(project, ".scitex/writer/01_manuscript/contents/abstract.tex")
    expected = (tmp_path / "template-work/01_manuscript/base.tex").read_text()
    # Act
    workspace = ensure_workspace(
        project, git_strategy="parent", branch="develop", template_url=str(template)
    )
    # Assert
    assert (workspace / "01_manuscript/base.tex").read_text() == expected



# EOF
