#!/usr/bin/env python3
"""Which store a compile writes claims to — never a deployment it was not told.

scitex-writer#516: with ``SCITEX_STORE_DSN`` unset, ``compile`` (via
``render_claims`` -> ``_claim_store.sync``) migrated a project's claims into
the fleet's central store, ``scitex-primary:55432``, without naming it. The
target now resolves exactly as clew resolves it (``scitex-dev >= 0.67.0``):
the explicit DSN, else the per-user local store; and the target is named in
every write notice.

Real ``os.environ`` fixtures restore on teardown; resolution is inert, so no
database is opened here.
"""

from __future__ import annotations

import json
import os
from typing import Iterator

import pytest
from click.testing import CliRunner
from scitex_sdk.file_versions import NO_FILE, FileChanged, file_version

from scitex_writer._cli.commands.claims import claims_group
from scitex_writer._mcp.handlers._claim import render_claims
from scitex_writer._mcp.handlers._claim_store import (
    claims_store_description,
    write_export,
)

_ISOLATED = ("SCITEX_STORE_DSN", "HOME", "SCITEX_DIR")


@pytest.fixture
def fresh_machine(tmp_path) -> Iterator[None]:
    saved = {key: os.environ.get(key) for key in _ISOLATED}
    os.environ.pop("SCITEX_STORE_DSN", None)
    os.environ.pop("SCITEX_DIR", None)
    os.environ["HOME"] = str(tmp_path)
    try:
        yield
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def test_an_unset_dsn_never_targets_the_fleet_host(fresh_machine):
    # Arrange
    pytest.importorskip("scitex_dev.store._local")
    # Act
    described = claims_store_description()
    # Assert
    assert "scitex-primary" not in described


def test_an_explicit_dsn_is_the_named_target(fresh_machine):
    # Arrange
    os.environ["SCITEX_STORE_DSN"] = "postgresql://someone@db.example:55432/papers"
    # Act
    described = claims_store_description()
    # Assert
    assert "db.example" in described


@pytest.mark.parametrize(
    "legacy",
    [
        {"claims": {"example": {"type": "value", "value": {"value": 1}}}},
        {"version": "1.0", "claims": {}, "author_notes": "Keep this note."},
    ],
)
def test_compile_render_refuses_legacy_claims_before_opening_store(tmp_path, legacy):
    # Arrange
    shared = tmp_path / "00_shared"
    shared.mkdir()
    (tmp_path / "01_manuscript").mkdir()
    source = shared / "claims.json"
    original = json.dumps(legacy)
    source.write_text(original, encoding="utf-8")
    # The test's default DSN cannot be reached.

    # Act
    result = render_claims(str(tmp_path))

    # Assert
    assert (
        result["success"],
        "scitex-writer claims migrate" in result["error"],
        source.read_text(encoding="utf-8"),
        (shared / "claims.json.pre-clew").exists(),
    ) == (False, True, original, False)


def test_migrate_without_legacy_claims_needs_no_store(tmp_path):
    # Arrange
    (tmp_path / "00_shared").mkdir()

    # Act
    result = CliRunner().invoke(
        claims_group, ["migrate", "-p", str(tmp_path), "--json"]
    )

    # Assert
    assert json.loads(result.output) == {
        "success": True,
        "dry_run": False,
        "notices": ["No legacy claims to migrate."],
    }


def test_migrate_keeps_a_different_original_safe(tmp_path):
    # Arrange
    shared = tmp_path / "00_shared"
    shared.mkdir()
    source = shared / "claims.json"
    source.write_text('{"claims":{"example":{"value":{"value":1}}}}', encoding="utf-8")
    backup = shared / "claims.json.pre-clew"
    backup.write_text('{"claims":{"original":{"value":{"value":2}}}}', encoding="utf-8")
    before = source.read_bytes(), backup.read_bytes()

    # Act
    result = CliRunner().invoke(
        claims_group, ["migrate", "-p", str(tmp_path), "--json"]
    )

    # Assert
    assert (
        "contains a different original" in json.loads(result.output)["error"],
        (source.read_bytes(), backup.read_bytes()),
    ) == (True, before)


@pytest.mark.parametrize("expected", [NO_FILE, file_version(b'{"claims": {}}')])
def test_claim_export_preserves_file_added_during_sync(tmp_path, expected):
    # Arrange
    shared = tmp_path / "00_shared"
    shared.mkdir()
    source = shared / "claims.json"

    # Act: another writer publishes a new source before the export.
    source.write_text('{"claims":{"new":{"value":1}}}', encoding="utf-8")

    # Assert
    with pytest.raises(FileChanged):
        write_export(tmp_path, {}, expected=expected)


# EOF
