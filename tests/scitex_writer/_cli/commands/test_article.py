#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_cli/commands/test_article.py

"""`scitex-writer render-article` / `list-article-profiles` on the JA sample."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest
from click.testing import CliRunner

from scitex_writer import article
from scitex_writer._cli import main_group

SAMPLE_DIR = Path(article.__file__).parent / "examples" / "sample-ja"


@pytest.fixture(autouse=True)
def isolated_user_scope(tmp_path):
    """A private $SCITEX_DIR (real env, restored after): no host config leaks in."""
    names = ("SCITEX_DIR", "SCITEX_WRITER_ARTICLE_PROFILE")
    saved = {name: os.environ.get(name) for name in names}
    os.environ["SCITEX_DIR"] = str(tmp_path / "user-scitex")
    os.environ.pop("SCITEX_WRITER_ARTICLE_PROFILE", None)
    yield
    for name, value in saved.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


@pytest.fixture()
def sample_copy(tmp_path) -> Path:
    shutil.copytree(SAMPLE_DIR, tmp_path / "sample")
    return tmp_path / "sample" / "article.json"


def test_dry_run_reports_a_valid_bundle(sample_copy):
    # Arrange
    args = ["render-article", str(sample_copy), "--dry-run", "--json"]
    # Act
    done = CliRunner().invoke(main_group, args)
    # Assert
    assert json.loads(done.output) == {"valid": True, "problems": []}


def test_tex_only_writes_the_tex_beside_the_bundle(sample_copy):
    # Arrange
    args = ["render-article", str(sample_copy), "--tex-only", "--json"]
    # Act
    done = CliRunner().invoke(main_group, args)
    # Assert
    assert json.loads(done.output)["tex"] == str(sample_copy.with_suffix(".tex"))


def test_profile_flag_selects_the_layout(sample_copy):
    # Arrange
    args = [
        "render-article",
        str(sample_copy),
        "--tex-only",
        "--profile",
        "paper",
        "--json",
    ]
    # Act
    done = CliRunner().invoke(main_group, args)
    # Assert
    assert json.loads(done.output)["profile"]["name"] == "paper"


def test_profile_flag_accepts_a_yaml_path(sample_copy, tmp_path):
    # Arrange
    path = tmp_path / "house.yaml"
    path.write_text("extends: magazine\naccent_color: '445566'\n", encoding="utf-8")
    args = ["render-article", str(sample_copy), "--tex-only", "-p", str(path), "--json"]
    # Act
    done = CliRunner().invoke(main_group, args)
    # Assert
    assert (
        r"\stxarticleaccent{445566}"
        in sample_copy.with_suffix(".tex").read_text(encoding="utf-8")
        and json.loads(done.output)["success"]
    )


def test_invalid_bundle_exits_nonzero(sample_copy):
    # Arrange
    sample_copy.write_text(
        '{"schema": "scitex-writer.article-bundle/v1"}', encoding="utf-8"
    )
    # Act
    done = CliRunner().invoke(
        main_group, ["render-article", str(sample_copy), "--dry-run"]
    )
    # Assert
    assert done.exit_code == 1


def test_list_profiles_shows_the_builtins_and_the_default(tmp_path):
    # Arrange
    args = ["list-article-profiles", "--project-root", str(tmp_path), "--json"]
    # Act
    done = CliRunner().invoke(main_group, args)
    # Assert
    payload = json.loads(done.output)
    assert (payload["default"], sorted(p["name"] for p in payload["profiles"])) == (
        "paper",
        ["magazine", "paper"],
    )


# EOF
