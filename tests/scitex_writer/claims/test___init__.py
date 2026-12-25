#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/claims/test___init__.py

"""``scitex_writer.claims``: the three names a host program relies on."""

from __future__ import annotations

import pytest

import scitex_writer
from scitex_writer import claims

pytestmark = pytest.mark.usefixtures("clew_store")

N = {"claim_id": "n", "claim_type": "value", "value": {"value": 36}}


@pytest.fixture
def workspace(tmp_path):
    (tmp_path / "00_shared").mkdir()
    return tmp_path


def test_the_names_stay():
    # Arrange
    expected = ["add_claims", "load_claims", "render_claims"]
    # Act
    names = (claims.__all__, scitex_writer.claims is claims)
    # Assert
    assert names == (expected, True)


def test_an_added_claim_is_loaded(workspace):
    # Arrange
    claims.add_claims(workspace, [N])
    # Act
    loaded = claims.load_claims(workspace)
    # Assert
    assert loaded["n"]["value"] == {"value": 36}


def test_a_workspace_without_claims_loads_none(workspace):
    # Arrange
    empty = workspace
    # Act
    loaded = claims.load_claims(empty)
    # Assert
    assert loaded == {}


def test_the_claims_are_rendered_for_the_paper(workspace):
    # Arrange
    claims.add_claims(str(workspace), [N])
    # Act
    claims.render_claims(str(workspace))
    # Assert
    assert "36" in (workspace / "00_shared" / "claims_rendered.tex").read_text()


# EOF
