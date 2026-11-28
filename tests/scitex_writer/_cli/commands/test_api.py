#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: src/scitex_writer/_cli/commands/api.py

"""``scitex-writer api serve-compiles`` (real Click invocation, empty spool)."""

from click.testing import CliRunner

import scitex_writer._cli  # noqa: F401 (registers every command)
from scitex_writer._cli._core import main_group


def test_serve_compiles_is_registered_under_api():
    # Arrange
    group = main_group.commands["api"]
    # Act
    present = "serve-compiles" in group.commands
    # Assert
    assert present


def test_serve_compiles_once_on_an_empty_spool_creates_the_pool(tmp_path):
    # Arrange
    args = ["api", "serve-compiles", "--spool", str(tmp_path), "--once"]
    # Act
    result = CliRunner().invoke(main_group, args)
    # Assert
    assert (result.exit_code, (tmp_path / "public" / "queued").is_dir()) == (0, True)


def test_serve_compiles_removes_its_heartbeat_on_exit(tmp_path):
    # Arrange
    args = ["api", "serve-compiles", "--spool", str(tmp_path), "--once"]
    # Act
    CliRunner().invoke(main_group, args)
    # Assert
    assert list((tmp_path / "public").glob("worker-*.heartbeat")) == []
