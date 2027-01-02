"""`scitex-writer skills install` targets, fake HOME in tmp_path."""

from __future__ import annotations

import os

import pytest
from click.testing import CliRunner

from scitex_writer._cli._skills import _layout_installer, skills_group

HAS_LAYOUT = _layout_installer() is not None


@pytest.fixture
def home(tmp_path):
    home = tmp_path / "home"
    (home / ".claude" / "skills").mkdir(parents=True)
    keys = ("HOME", "SCITEX_DIR", "SCITEX_WRITER_SKILLS_BASE")
    saved = {key: os.environ.get(key) for key in keys}
    os.environ["HOME"] = str(home)
    os.environ.pop("SCITEX_DIR", None)
    os.environ.pop("SCITEX_WRITER_SKILLS_BASE", None)
    yield home
    for key, value in saved.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def test_explicit_dest_links_package_dir(home, tmp_path):
    # Arrange
    dest = tmp_path / "flat"
    # Act
    result = CliRunner().invoke(skills_group, ["install", "--dest", str(dest)])
    # Assert
    assert (result.exit_code, (dest / "scitex-writer").is_symlink()) == (0, True)


def test_env_base_is_a_flat_destination(home, tmp_path):
    # Arrange
    base = tmp_path / "env-base"
    os.environ["SCITEX_WRITER_SKILLS_BASE"] = str(base)
    # Act
    result = CliRunner().invoke(skills_group, ["install"])
    # Assert
    assert (result.exit_code, (base / "scitex-writer").is_symlink()) == (0, True)


@pytest.mark.skipif(not HAS_LAYOUT, reason="scitex-dev predates the skills layout")
def test_default_install_writes_layout_public_side(home):
    # Arrange
    skill = home / ".scitex/skills/writer/public/scitex-writer/SKILL.md"
    # Act
    result = CliRunner().invoke(skills_group, ["install", "--no-link"])
    # Assert
    assert (result.exit_code, skill.is_file()) == (0, True), result.output


@pytest.mark.skipif(not HAS_LAYOUT, reason="scitex-dev predates the skills layout")
def test_default_install_links_claude_harness(home):
    # Arrange
    link = home / ".claude" / "skills" / "scitex-writer"
    # Act
    CliRunner().invoke(skills_group, ["install", "--no-link"])
    # Assert
    assert link.resolve() == home / ".scitex/skills/writer/public/scitex-writer"


@pytest.mark.skipif(HAS_LAYOUT, reason="fallback only runs on an older scitex-dev")
def test_default_install_falls_back_to_old_store(home):
    # Arrange
    old = home / ".scitex" / "dev" / "skills" / "scitex-writer"
    # Act
    result = CliRunner().invoke(skills_group, ["install"])
    # Assert
    assert (result.exit_code, old.is_symlink()) == (0, True), result.output
