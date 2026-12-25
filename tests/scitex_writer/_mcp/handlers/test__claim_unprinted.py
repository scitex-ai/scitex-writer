#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_mcp/handlers/test__claim_unprinted.py

"""The author hears of every number of a claim that is not printed."""

import pytest

from scitex_writer._mcp.handlers._claim_format import unprinted


@pytest.mark.parametrize(
    "value, lost",
    [
        ({"t": 2.31, "p": 0.024}, "t"),
        ({"W": 6.98, "p": 5.2e-11}, "W"),
        ({"t": 2.31, "df": 20, "p": 0.024, "ci": [0.1, 0.4]}, "ci"),
    ],
)
def test_a_lost_number_is_named(value, lost):
    # Arrange
    claim = {"type": "statistic", "value": value}
    # Act
    notes = unprinted("effect", claim)
    # Assert
    assert len(notes) == 1 and f"without {lost}." in notes[0]


def test_a_template_with_a_wrong_name_is_named():
    # Arrange
    claim = {"type": "value", "value": {"mean": 3.2, "template": "{maen:.1f} s"}}
    # Act
    notes = unprinted("latency", claim)
    # Assert
    assert len(notes) == 1 and "'maen'" in notes[0]


@pytest.mark.parametrize(
    "claim",
    [
        {"type": "statistic", "value": {"t": 2.31, "df": 20, "p": 0.024, "d": 0.5}},
        {"type": "statistic", "value": {"W": 7, "p": 0.1, "template": "$p {p_fmt}$"}},
        {"type": "value", "value": {"value": 3, "unit": "ms"}},
        {"type": "value", "value": "3 ms"},
    ],
)
def test_a_complete_claim_gives_no_note(claim):
    # Arrange
    name = "effect"
    # Act
    notes = unprinted(name, claim)
    # Assert
    assert notes == []


# EOF
