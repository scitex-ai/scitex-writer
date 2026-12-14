#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: src/scitex_writer/_mcp/handlers/_claim_import.py

"""A fresh store never imports re-derived claim types from the export.

WHY THIS FILE EXISTS. The derived ``00_shared/claims.json`` lists every
claim of the store, including figure claims with the hashes of the LAST
build. On a fresh store (new clone, emptied store) the first sync imported
them, so a figure that had changed since kept its old hash and showed as
"suspect" even after the compile re-registered it; the author had to delete
the generated file to get a clean build. These tests pin:

* figure / table / citation / sentence entries of a derived export are not
  imported, and the sync says so;
* value claims are still imported;
* a legacy (non-derived) file is not affected by this rule.

Real repositories in a temp dir, a real PostgreSQL schema, no mocks.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from scitex_writer._mcp.handlers._claim import add_claim, list_claims
from scitex_writer._mcp.handlers._claim_import import split_rederived

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")

_GIT_ID = (
    "-c",
    "user.name=writer-test",
    "-c",
    "user.email=writer-test@example.invalid",
    "-c",
    "init.defaultBranch=main",
)


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *_GIT_ID, *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def clone(tmp_path, clew_store):
    """A clone whose committed export holds a value claim and a figure claim."""
    previous = os.environ.pop("SCITEX_CLEW_PROJECT", None)
    repo = tmp_path / "study"
    paper = repo / "paper"
    (paper / "00_shared").mkdir(parents=True)
    contents = paper / "01_manuscript" / "contents"
    contents.mkdir(parents=True)
    (contents / "results.tex").write_text("AUC \\vclaim{auc}.\n", encoding="utf-8")
    (repo / "data").mkdir()
    (repo / "data" / "metrics.json").write_text(
        json.dumps({"test": {"auc": 0.88}}), encoding="utf-8"
    )
    (repo / "pyproject.toml").write_text("[project]\nname = 'study'\n")
    _git(repo, "init", "-q")
    added = add_claim(
        str(paper),
        "auc",
        "value",
        {"value": 0.88},
        output_file="data/metrics.json",
        source_keys={"value": {"pointer": "/test/auc"}},
    )
    assert added["success"], added
    export = paper / "00_shared" / "claims.json"
    body = json.loads(export.read_text(encoding="utf-8"))
    body["claims"]["fig:old"] = {
        "type": "figure",
        "value": {"sha256": "0" * 64},
        "context": "a figure as the last build saw it",
    }
    export.write_text(json.dumps(body, indent=2), encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "paper with a value and a figure claim")
    other = tmp_path / "study-clone"
    _git(tmp_path, "clone", "-q", str(repo), str(other))
    try:
        yield other / "paper"
    finally:
        if previous is not None:
            os.environ["SCITEX_CLEW_PROJECT"] = previous


class TestFreshStoreImport:
    def test_the_figure_claim_is_not_imported(self, clone):
        # Arrange
        # Act
        listed = list_claims(str(clone))
        # Assert
        assert "fig:old" not in {c["claim_id"] for c in listed["claims"]}

    def test_the_value_claim_is_imported(self, clone):
        # Arrange
        # Act
        listed = list_claims(str(clone))
        # Assert
        assert "auc" in {c["claim_id"] for c in listed["claims"]}

    def test_the_skip_is_reported(self, clone, caplog):
        # Arrange
        caplog.set_level("WARNING")
        # Act
        list_claims(str(clone))
        # Assert
        assert "NOT importing 1 figure/table/citation/sentence" in caplog.text


class TestSplitRederived:
    def test_every_rederived_type_is_dropped(self):
        # Arrange
        file_claims = {
            "f": {"type": "figure"},
            "t": {"type": "table"},
            "c": {"type": "citation"},
            "s": {"type": "sentence"},
            "v": {"type": "value"},
            "st": {"type": "statistic"},
        }
        # Act
        kept, _ = split_rederived(list(file_claims), file_claims, "store")
        # Assert
        assert kept == ["v", "st"]

    def test_an_untyped_entry_counts_as_a_value(self):
        # Arrange
        file_claims = {"x": {}}
        # Act
        kept, notices = split_rederived(["x"], file_claims, "store")
        # Assert
        assert (kept, notices) == (["x"], [])


# EOF
