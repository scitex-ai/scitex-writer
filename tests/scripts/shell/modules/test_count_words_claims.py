#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/shell/modules/test_count_words_claims.py
# Test file for: scripts/shell/modules/count_words.sh

"""Claim ids are not words. Real count_words.sh on a real project, real texcount."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[4]
_COUNT_WORDS = _REPO_ROOT / "scripts/shell/modules/count_words.sh"

pytestmark = pytest.mark.skipif(
    shutil.which("texcount") is None, reason="texcount not available"
)

# As printed: "The mean was 0.91 here. Hence it holds." = 8 words
ABSTRACT = (
    "\\sclaim{s_mean}{auc,fig:one,cite:Smith2020}{The mean was \\vclaim{auc} here.} "
    "\\sclaim{s_end}{s_mean}{Hence it holds.}\n"
)

RESULTS = "One.\n\\begin{figure}[htbp]\n\\end{figure}\n% \\begin{figure}\n"


@pytest.fixture
def counted(tmp_path):
    """The word-count folder after one real run on a template project."""
    root = tmp_path / "paper"
    for part in ("00_shared", "01_manuscript", "config"):
        shutil.copytree(_REPO_ROOT / part, root / part, symlinks=True)
    contents = root / "01_manuscript" / "contents"
    (contents / "abstract.tex").write_text(ABSTRACT, encoding="utf-8")
    (contents / "results.tex").write_text(RESULTS, encoding="utf-8")
    # BASH_ENV may change the folder every bash starts in
    inherited = {k: v for k, v in os.environ.items() if k != "BASH_ENV"}
    env = {
        **inherited,
        "SCITEX_WRITER_DOC_TYPE": "manuscript",
        "SCITEX_WRITER_ENGINE_ROOT": str(_REPO_ROOT),
        "SCITEX_WRITER_PROJECT_ROOT": str(root),
        "SCITEX_WRITER_LOG_DIR": str(tmp_path),
    }
    proc = subprocess.run(
        ["bash", str(_COUNT_WORDS)],
        cwd=str(root),
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return contents / "wordcounts"


def test_claim_ids_are_not_counted_as_words(counted):
    # Arrange
    path = counted / "abstract_count.txt"
    # Act
    count = int(path.read_text())
    # Assert
    assert count == 8


def test_a_figure_written_in_the_text_is_counted(counted):
    # Arrange
    path = counted / "figure_count.txt"
    # Act
    count = int(path.read_text())
    # Assert
    assert count == 1


def test_no_rules_file_is_left_in_the_project(counted):
    # Arrange
    rules = counted / ".texcount-rules"
    # Act
    left = rules.exists()
    # Assert
    assert not left


# EOF
