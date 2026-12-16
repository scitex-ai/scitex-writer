#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/magazine/test__bundle.py

"""Article bundle validation: schema, cross references, figure files."""

from __future__ import annotations

import copy

from scitex_writer.magazine import _bundle


def test_sample_bundle_is_valid(bundle, sample_dir):
    # Arrange
    base = sample_dir
    # Act
    problems = _bundle.validate_bundle(bundle, base)
    # Assert
    assert problems == []


def test_schema_file_is_a_valid_draft_2020_12_schema():
    # Arrange
    from jsonschema import Draft202012Validator
    from jsonschema.exceptions import SchemaError

    # Act
    try:
        Draft202012Validator.check_schema(_bundle.load_schema())
        error = None
    except SchemaError as caught:
        error = caught
    # Assert
    assert error is None


def test_missing_required_field_is_reported_with_its_path(bundle):
    # Arrange
    del bundle["issue"]["date"]
    # Act
    problems = _bundle.validate_bundle(bundle)
    # Assert
    assert any(p.startswith("issue:") and "'date'" in p for p in problems)


def test_malformed_hash_is_reported_with_its_path(bundle):
    # Arrange
    bundle["claims"][0]["source"]["sha256"] = "not-a-hash"
    # Act
    problems = _bundle.validate_bundle(bundle)
    # Assert
    assert any(p.startswith("claims/0/source/sha256:") for p in problems)


def test_unknown_claim_placeholder_is_reported(bundle):
    # Arrange
    bundle["sections"][0]["body"] += "\n\n{{claim:F99}}"
    # Act
    problems = _bundle.validate_bundle(bundle)
    # Assert
    assert "sections/0: {{claim:F99}} names no claim" in problems


def test_unknown_float_placeholder_is_reported(bundle):
    # Arrange
    bundle["sections"][0]["body"] += "\n\n{{figure:NOPE}}"
    # Act
    problems = _bundle.validate_bundle(bundle)
    # Assert
    assert "sections/0: {{figure:NOPE}} names no figure" in problems


def test_table_cell_citing_an_unknown_claim_is_reported(bundle):
    # Arrange
    bundle["tables"][0]["rows"][0][2] = {"claim": "F98"}
    # Act
    problems = _bundle.validate_bundle(bundle)
    # Assert
    assert "tables/0/rows/0/2: claim 'F98' is not defined" in problems


def test_row_narrower_than_its_columns_is_reported(bundle):
    # Arrange
    bundle["tables"][0]["rows"][1] = ["only one cell"]
    # Act
    problems = _bundle.validate_bundle(bundle)
    # Assert
    assert "tables/0/rows/1: 1 cells for 5 columns" in problems


def test_duplicate_ids_are_refused(bundle):
    # Arrange
    bundle["claims"].append(copy.deepcopy(bundle["claims"][0]))
    # Act
    problems = _bundle.validate_bundle(bundle)
    # Assert
    assert "id 'F01' is defined more than once" in problems


def test_figure_hash_mismatch_is_reported(bundle, sample_dir):
    # Arrange
    bundle["figures"][0]["sha256"] = "0" * 64
    # Act
    problems = _bundle.validate_bundle(bundle, sample_dir)
    # Assert
    assert any("does not match its recorded hash" in p for p in problems)


def test_figure_outside_the_bundle_is_refused(bundle, sample_dir):
    # Arrange
    bundle["figures"][0]["file"] = "../../outside.png"
    # Act
    problems = _bundle.validate_bundle(bundle, sample_dir)
    # Assert
    assert any("leaves the bundle directory" in p for p in problems)


# EOF
