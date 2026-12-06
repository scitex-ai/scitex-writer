#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: src/scitex_writer/_mcp/handlers/_claim_store.py (sync import)

"""A fresh store imports what still holds and holds what no longer does.

WHY THIS FILE EXISTS. A fresh clone (or a throwaway store) starts with the
committed, derived ``claims.json`` and an empty store, so the first sync
IMPORTS every claim from the file. When the data was regenerated in the
meantime, a claim's value no longer matches its source and registering it
raises. That used to abort the whole sync, and every later
``writer_claim_add`` runs a sync first, so the author could not register the
new value either: the project was stuck until the file was edited by hand.
These tests pin:

* the stale claim is not imported (a value known to disagree with its source
  is never recorded) and the sync reports it;
* every other claim is still imported;
* the author can register the current value afterwards.

Real repositories (``git init`` / ``clone``) in a temp dir, a real PostgreSQL
schema (``clew_store``), no mocks.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from scitex_writer._mcp.handlers._claim import add_claim, list_claims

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


def _write_metrics(repo: Path, acc: float, auc: float) -> None:
    (repo / "data" / "metrics.json").write_text(
        json.dumps({"test": {"acc": acc, "auc": auc}}), encoding="utf-8"
    )


@pytest.fixture
def clone(tmp_path, clew_store):
    """A clone of a study whose ``acc`` was regenerated after the export.

    The original registers ``acc`` = 0.91 and ``auc`` = 0.88, both located in
    ``data/metrics.json``, and commits the derived export. The clone (its own
    clew scope, so an empty store) then re-runs the pipeline: ``acc`` becomes
    0.95, ``auc`` is unchanged.
    """
    previous = os.environ.pop("SCITEX_CLEW_PROJECT", None)
    repo = tmp_path / "study"
    paper = repo / "paper"
    (paper / "00_shared").mkdir(parents=True)
    contents = paper / "01_manuscript" / "contents"
    contents.mkdir(parents=True)
    (contents / "results.tex").write_text(
        "Accuracy \\vclaim{acc}, AUC \\vclaim{auc}.\n", encoding="utf-8"
    )
    (repo / "data").mkdir()
    _write_metrics(repo, 0.91, 0.88)
    (repo / "pyproject.toml").write_text("[project]\nname = 'study'\n")
    _git(repo, "init", "-q")
    for cid, value in (("acc", 0.91), ("auc", 0.88)):
        added = add_claim(
            str(paper),
            cid,
            "value",
            {"value": value},
            output_file="data/metrics.json",
            source_keys={"value": {"pointer": f"/test/{cid}"}},
        )
        assert added["success"], added
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "paper with two claims")
    other = tmp_path / "study-clone"
    _git(tmp_path, "clone", "-q", str(repo), str(other))
    _write_metrics(other, 0.95, 0.88)
    try:
        yield other / "paper"
    finally:
        if previous is not None:
            os.environ["SCITEX_CLEW_PROJECT"] = previous


class TestImportIntoAFreshStore:
    def test_the_sync_does_not_abort(self, clone):
        # Arrange
        # Act
        listed = list_claims(str(clone))
        # Assert
        assert listed["success"], listed

    def test_the_stale_claim_is_not_imported(self, clone):
        # Arrange
        # Act
        listed = list_claims(str(clone))
        # Assert
        assert "acc" not in {c["claim_id"] for c in listed["claims"]}

    def test_the_claim_that_still_holds_is_imported(self, clone):
        # Arrange
        # Act
        listed = list_claims(str(clone))
        # Assert
        assert "auc" in {c["claim_id"] for c in listed["claims"]}

    def test_the_held_claim_is_reported(self, clone, caplog):
        # Arrange
        caplog.set_level("WARNING")
        # Act
        list_claims(str(clone))
        # Assert
        assert "'acc'" in caplog.text and "NOT imported" in caplog.text

    def test_the_current_value_can_be_registered(self, clone):
        # Arrange
        list_claims(str(clone))
        # Act
        added = add_claim(
            str(clone),
            "acc",
            "value",
            {"value": 0.95},
            output_file="data/metrics.json",
            source_keys={"value": {"pointer": "/test/acc"}},
        )
        # Assert
        assert added["success"], added


# EOF
