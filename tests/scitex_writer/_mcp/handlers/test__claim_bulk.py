#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: src/scitex_writer/_mcp/handlers/_claim_bulk.py

"""Registering many claims at once matches registering them one by one.

Real files, real PostgreSQL schema (``clew_store``), no mocks.
"""

import json
from pathlib import Path

from scitex_writer._mcp.handlers._claim import add_claim
from scitex_writer._mcp.handlers._claim_bulk import add_claims
from scitex_writer._mcp.handlers._claim_locate import index_call_sites, locate_in_tex
from scitex_writer._mcp.handlers._claim_store import load_store_claims


def _project(tmp_path: Path, name: str = "paper") -> Path:
    project = tmp_path / name
    (project / "00_shared").mkdir(parents=True)
    (project / ".git").mkdir()  # its own clew project root
    contents = project / "01_manuscript" / "contents"
    contents.mkdir(parents=True)
    (contents / "results.tex").write_text(
        "% \\vclaim{acc} in a comment is not a call site\n"
        "Accuracy reached \\vclaim{acc} and \\vclaim[apa]{n} here.\n"
        "Then \\clewval{auc} and \\clewmark{acc}{again}.\n",
        encoding="utf-8",
    )
    (project / "data").mkdir()
    (project / "data" / "metrics.json").write_text(
        json.dumps({"test": {"acc": 0.9134, "auc": 0.88}}), encoding="utf-8"
    )
    return project


def _specs():
    return [
        {
            "claim_id": "acc",
            "claim_type": "value",
            "value": {"value": 0.91},
            "output_file": "data/metrics.json",
            "source_keys": {"value": {"pointer": "/test/acc"}},
        },
        {"claim_id": "n", "claim_type": "value", "value": {"value": 36}},
        {"claim_id": "auc", "claim_type": "value", "value": {"value": 0.88}},
    ]


def _comparable(project: Path) -> dict:
    """Every stored field of the manuscript's claims (paths are portable)."""
    return load_store_claims(project)


def test_call_site_index_matches_locate_in_tex_for_every_claim(tmp_path):
    # Arrange
    project = _project(tmp_path)
    # Act
    sites = index_call_sites(project)
    # Assert
    assert {cid: sites[cid] for cid in ("acc", "n", "auc")} == {
        cid: locate_in_tex(project, cid) for cid in ("acc", "n", "auc")
    }


def test_add_claims_registers_every_claim_in_input_order(tmp_path, clew_store):
    # Arrange
    project = _project(tmp_path)
    # Act
    result = add_claims(str(project), _specs())
    # Assert
    assert (result["success"], result["registered"]) == (True, ["acc", "n", "auc"])


def test_add_claims_stores_what_add_claim_stores(tmp_path, clew_store):
    # Arrange
    one_by_one = _project(tmp_path / "a")
    bulk = _project(tmp_path / "b")
    for spec in _specs():
        add_claim(str(one_by_one), **spec)
    # Act
    add_claims(str(bulk), _specs())
    # Assert
    assert _comparable(bulk) == _comparable(one_by_one)


def test_add_claims_writes_the_derived_export(tmp_path, clew_store):
    # Arrange
    project = _project(tmp_path)
    # Act
    add_claims(str(project), _specs())
    # Assert
    exported = json.loads((project / "00_shared" / "claims.json").read_text())
    assert sorted(exported["claims"]) == ["acc", "auc", "n"]


def test_add_claims_reports_a_refused_claim_and_keeps_the_others(tmp_path, clew_store):
    # Arrange: "acc" disagrees with the value at its source pointer
    project = _project(tmp_path)
    specs = _specs()
    specs[0]["value"] = {"value": 0.5}
    # Act
    result = add_claims(str(project), specs)
    # Assert
    assert (
        result["success"],
        result["registered"],
        [f["claim_id"] for f in result["failed"]],
    ) == (
        False,
        ["n", "auc"],
        ["acc"],
    )


def test_add_claims_rejects_an_unknown_claim_type_without_storing_it(
    tmp_path, clew_store
):
    # Arrange
    project = _project(tmp_path)
    specs = [{"claim_id": "x", "claim_type": "bogus", "value": {"value": 1}}]
    # Act
    result = add_claims(str(project), specs)
    # Assert
    assert (result["success"], result["registered"]) == (False, [])


# EOF
