#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_cli/commands/test_article.py

"""`scitex-writer render-article` on the shipped JA sample bundle."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from click.testing import CliRunner

from scitex_writer import magazine
from scitex_writer._cli import main_group

SAMPLE_DIR = Path(magazine.__file__).parent / "examples" / "sample-ja"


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


# EOF
