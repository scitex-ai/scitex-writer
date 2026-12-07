#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/ci/test_check_version_not_behind_tags.py

"""develop's pyproject version may not fall behind the newest release tag."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "ci"))

import check_version_not_behind_tags as c  # noqa: E402

_GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
_GIT += ["-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]


def test_a_version_behind_the_newest_tag_fails():
    # Arrange
    tags = ["v2.45.3", "v2.51.9"]
    # Act
    code, _ = c.check("2.45.3", tags)
    # Assert
    assert code == 1


def test_the_released_version_passes():
    # Arrange
    tags = ["v2.51.8", "v2.51.9"]
    # Act
    code, _ = c.check("2.51.9", tags)
    # Assert
    assert code == 0


def test_tags_compare_numerically_not_as_text():
    # Arrange
    tags = ["v2.51.9", "v2.51.10"]
    # Act
    code, _ = c.check("2.51.9", tags)
    # Assert
    assert code == 1


def test_a_checkout_without_tags_is_an_error_not_a_pass():
    # Arrange
    tags = ["snapshot/pre-init-1"]
    # Act
    code, _ = c.check("2.51.9", tags)
    # Assert
    assert code == 2


def _repo(tmp_path: Path, version: str, tag: str) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "pyproject.toml").write_text(f'[project]\nversion = "{version}"\n')
    run = {"cwd": repo, "check": True, "capture_output": True}
    subprocess.run(_GIT + ["init", "-q"], **run)
    subprocess.run(_GIT + ["add", "-A"], **run)
    subprocess.run(_GIT + ["commit", "-qm", "x"], **run)
    subprocess.run(_GIT + ["tag", tag], **run)
    return repo


def test_the_script_reads_pyproject_and_the_repository_tags(tmp_path):
    # Arrange
    repo = _repo(tmp_path, "2.45.3", "v2.51.9")
    # Act
    code = c.main(["check", str(repo)])
    # Assert
    assert code == 1


# EOF
