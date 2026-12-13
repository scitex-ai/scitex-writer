#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_mcp/handlers/test__claim_sentence_chi2.py

"""Sentence claims and chi-square statistics.

A manuscript's claims come in kinds a reader sees separately (sentences,
values, statistics, tables, figures). Writer had no sentence claim and its
statistic formatter knew t, F and r but not a chi-square test, so a McNemar
or chi-square result could only be registered as a bare value.

The formatting tests call the real formatter; the registration test uses the
real clew store (``clew_store`` fixture, a throwaway schema) and a real JSON
source file.
"""

import json
from pathlib import Path

import pytest

from scitex_writer._mcp.handlers._claim_format import CLAIM_TYPES, _render_claim

_SENTENCE = {
    "template": (
        "The support-vector machine was more accurate than logistic "
        "regression ({svc:.4f} vs {logreg:.4f})."
    ),
    "svc": 0.9612,
    "logreg": 0.8973,
}


def test_sentence_is_a_claim_type():
    # Arrange
    # Act
    # Assert
    assert "sentence" in CLAIM_TYPES


def test_sentence_template_fills_its_numbers():
    # Arrange
    claim = {"type": "sentence", "value": _SENTENCE}
    # Act
    rendered = _render_claim(claim, "nature")
    # Assert
    assert rendered == (
        "The support-vector machine was more accurate than logistic "
        "regression (0.9612 vs 0.8973)."
    )


def test_sentence_without_template_is_its_text():
    # Arrange
    claim = {"type": "sentence", "value": {"text": "Accuracy rose by 5%."}}
    # Act
    rendered = _render_claim(claim, "nature")
    # Assert
    assert rendered == "Accuracy rose by 5\\%."


def test_chi2_statistic_nature():
    # Arrange
    claim = {"type": "statistic", "value": {"chi2": 553.8014, "df": 1, "p": 0.0}}
    # Act
    rendered = _render_claim(claim, "nature")
    # Assert
    assert rendered == "$\\chi^2(1) = 553.80$, $p < 0.001$"


def test_chi2_statistic_plain():
    # Arrange
    claim = {"type": "statistic", "value": {"chi2": 3.2, "df": 2, "p": 0.2}}
    # Act
    rendered = _render_claim(claim, "plain")
    # Assert
    assert rendered == "chi2(2) = 3.20, p = 0.200"


def test_chi2_statistic_with_odds_ratio_nature():
    # Arrange: McNemar's test with its effect size (scitex-stats odds_ratio)
    claim = {
        "type": "statistic",
        "value": {"chi2": 72.33, "df": 1, "p": 0.0, "odds_ratio": 3.456},
    }
    # Act
    rendered = _render_claim(claim, "nature")
    # Assert
    assert rendered == "$\\chi^2(1) = 72.33$, $p < 0.001$, $\\mathrm{OR} = 3.46$"


def test_chi2_statistic_with_odds_ratio_plain():
    # Arrange
    claim = {
        "type": "statistic",
        "value": {"chi2": 3.2, "df": 1, "p": 0.07, "odds_ratio": 0.5},
    }
    # Act
    rendered = _render_claim(claim, "plain")
    # Assert
    assert rendered == "chi2(1) = 3.20, p = 0.070, OR = 0.50"


@pytest.mark.usefixtures("clew_store")
def test_sentence_claim_is_stored_as_a_clew_text_claim(tmp_path):
    # Arrange
    import scitex_writer.claim as sc
    from scitex_writer._mcp.handlers._claim_store import _scope_rows

    (tmp_path / "00_shared").mkdir()
    source = tmp_path / "metrics.json"
    source.write_text(json.dumps({"SVC": 0.9612, "LOGREG": 0.8973}))
    result = sc.add(
        str(tmp_path),
        "svc_beats_logreg",
        "sentence",
        _SENTENCE,
        output_file=str(source),
        source_keys={"svc": {"pointer": "/SVC"}, "logreg": {"pointer": "/LOGREG"}},
    )
    # Act
    _, rows = _scope_rows(Path(tmp_path))
    types = [r.claim_type for r in rows if r.claim_id == "svc_beats_logreg"]
    # Assert
    assert (result["success"], types) == (True, ["text"])


if __name__ == "__main__":
    import os
    import sys

    sys.exit(pytest.main([os.path.abspath(__file__)]))
