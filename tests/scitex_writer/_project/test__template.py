#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_project/test__template.py

"""A new project is a copy of the template the package carries.

Every new paper used to clone the template from GitHub. In an outage of
2026-12-24 no project could be made. The copy needs no network, and it is the
very tree a clone gives: bytes, modes and links.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scitex_writer._project import _template
from scitex_writer._project._create import clone_writer_project

ROOT = Path(__file__).resolve().parents[3]
CHECKOUT = pytest.mark.skipif(
    shutil.which("git") is None or not (ROOT / ".git").exists(),
    reason="needs a git checkout",
)
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
GIT += ["-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]
STRATEGIES = ["none", "parent", "child"]
#: No remote of any kind for Git, and no way out for anything else.
NO_NETWORK = {
    "GIT_ALLOW_PROTOCOL": "none",
    **{
        name: "http://127.0.0.1:9"
        for name in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY")
    },
}


def _tree(project: Path) -> dict:
    """Every path of ``project`` with its link target, or its mode and bytes."""
    found = {}
    for path in sorted(project.rglob("*")):
        rel = path.relative_to(project)
        if rel.parts[0] == ".git" or (path.is_dir() and not path.is_symlink()):
            continue
        if path.is_symlink():
            found[rel.as_posix()] = os.readlink(path)
        else:
            found[rel.as_posix()] = (path.stat().st_mode & 0o777, path.read_bytes())
    return found


def _committed(project: Path) -> str:
    """What Git holds of ``project``, modes and links included; "" without it."""
    if not (project / ".git").exists():
        return ""
    return subprocess.run(
        ["git", "ls-files", "-s"],
        cwd=project,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


@pytest.fixture
def repository(tmp_path) -> Path:
    """The template of this checkout as a repository to clone."""
    repo = tmp_path / "template"
    repo.mkdir()
    for entry in _template.tracked_entries(ROOT):
        target = repo / entry.path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / entry.path, target, follow_symlinks=False)
        if not entry.target:
            target.chmod(0o755 if entry.mode == _template.SCRIPT else 0o644)
    for args in (
        ["init", "-q", "-b", "develop"],
        ["add", "-A", "-f"],
        ["commit", "-qm", "template"],
    ):
        subprocess.run([*GIT, *args], cwd=repo, check=True, capture_output=True)
    return repo


@CHECKOUT
def test_the_list_is_what_git_tracks():
    # Arrange
    tracked = _template.tracked_entries(ROOT)
    # Act
    listed = _template.template_entries()
    # Assert
    assert listed == tracked, "run scitex_writer._project._template.write_list()"


@CHECKOUT
@pytest.mark.parametrize("strategy", STRATEGIES)
def test_the_copy_is_the_tree_a_clone_gives(tmp_path, repository, strategy):
    # Arrange
    cloned, copied = tmp_path / "cloned", tmp_path / "copied"
    clone_writer_project(
        str(cloned), strategy, branch="develop", template_url=str(repository)
    )
    # Act
    clone_writer_project(str(copied), strategy)
    # Assert
    assert (_tree(copied), _committed(copied)) == (_tree(cloned), _committed(cloned))


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_a_project_is_made_without_a_network(tmp_path, strategy):
    # Arrange
    script = (
        "import sys; from scitex_writer import Writer; "
        "Writer(sys.argv[1], git_strategy=sys.argv[2])"
    )
    env = {**os.environ, **NO_NETWORK}
    env.pop("SCITEX_WRITER_TEMPLATE_URL", None)
    # Act
    made = subprocess.run(
        [sys.executable, "-c", script, str(tmp_path / "paper"), strategy],
        env=env,
        capture_output=True,
        text=True,
    )
    # Assert
    assert (made.returncode, (tmp_path / "paper/01_manuscript/base.tex").is_file()) == (
        0,
        True,
    ), made.stderr[-2000:]


def test_a_named_tag_is_still_cloned(tmp_path, repository):
    # Arrange
    subprocess.run([*GIT, "tag", "v0.0.1"], cwd=repository, check=True)
    title = repository / "00_shared" / "title.tex"
    title.write_text("LATER\n")
    subprocess.run([*GIT, "commit", "-qam", "later"], cwd=repository, check=True)
    # Act
    clone_writer_project(
        str(tmp_path / "paper"), "none", tag="v0.0.1", template_url=str(repository)
    )
    # Assert
    assert "LATER" not in (tmp_path / "paper/00_shared/title.tex").read_text()


# EOF
