#!/usr/bin/env python3
"""Which version of the paper a compile prints."""

import subprocess

import pytest

from scitex_writer._mcp.handlers._paper_version import (
    PAPER_VERSION_ENV,
    paper_version_tex,
    resolve_paper_version,
    tagged_version,
)
from scitex_writer._mcp.handlers._version_truth import project_stamp_tex


def _git(folder, *args):
    who = ["-c", "user.name=t", "-c", "user.email=t@example.org"]
    subprocess.run(
        ["git", *who, *args], cwd=folder, check=True, capture_output=True, timeout=30
    )


def _paper(folder, *steps):
    """A repository; a step is a tag, or '' for one more commit."""
    _git(folder, "init", "-q")
    _git(folder, "commit", "-q", "--allow-empty", "-m", "first")
    for step in steps:
        if step:
            _git(folder, "tag", step)
        else:
            _git(folder, "commit", "-q", "--allow-empty", "-m", "more")
    return folder


@pytest.mark.parametrize(
    ("steps", "version"),
    [
        ([], ""),
        (["v0.7"], "v0.7"),
        (["v0.7", "", ""], "v0.7+2"),
        (["paper-v0.2", "", "v3.0.0"], "v0.2+1"),
        (["manuscript-v1.1"], "v1.1"),
        (["submitted"], ""),
    ],
    ids=["no-tag", "tag", "later", "paper-tag-first", "manuscript-tag", "other-tag"],
)
def test_the_tag_names_the_version(tmp_path, steps, version):
    # Arrange
    paper = _paper(tmp_path, *steps)
    # Act
    found = tagged_version(paper)
    # Assert
    assert found == version


def test_a_folder_without_git_has_no_version(tmp_path):
    # Arrange
    folder = tmp_path / "paper"
    folder.mkdir()
    # Act
    found = tagged_version(folder)
    # Assert
    assert found == ""


@pytest.mark.parametrize(
    ("config", "env", "version"),
    [
        (None, {}, "v0.7"),
        ("paper_version: false\n", {}, None),
        ("paper_version: 8.3\n", {}, "v8.3"),
        ("paper_version: true\n", {}, "v0.7"),
        ("paper_version: 8.3\n", {PAPER_VERSION_ENV: "off"}, None),
        ("paper_version: false\n", {PAPER_VERSION_ENV: "R1"}, "R1"),
        ("- a list\n", {}, "v0.7"),
    ],
    ids=["default", "off", "own", "on", "env-off", "env-own", "odd-config"],
)
def test_setting_before_tag(tmp_path, config, env, version):
    # Arrange
    paper = _paper(tmp_path, "v0.7")
    if config:
        (paper / "config.yaml").write_text(config)
    # Act
    found = resolve_paper_version(paper, environ=env)
    # Assert
    assert found == version


def test_a_version_cannot_carry_tex():
    # Arrange
    hostile = r"1.0}\input{/etc/passwd}"
    # Act
    tex = paper_version_tex(hostile)
    # Assert
    assert "Draft v1.0inputetcpasswd, " in tex


def test_off_draws_nothing():
    # Arrange
    off = None
    # Act
    tex = paper_version_tex(off)
    # Assert
    assert tex == ""


def test_the_stamp_of_a_compile_holds_the_line(tmp_path):
    # Arrange
    paper = _paper(tmp_path, "paper-v0.2")
    # Act
    stamp = project_stamp_tex(paper, "1.2.3", footer=False)
    # Assert
    assert "Draft v0.2, " in stamp


# EOF
