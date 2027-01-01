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
from scitex_writer._compile._diagnostics import REFUSAL_REASON_ATTR
from scitex_writer._mcp.handlers._claim import render_claims
from scitex_writer._mcp.handlers._claim_clew import ClaimsStore, claims_store_engine_env
from scitex_writer._mcp.handlers._claim_store import (
    LegacyClaimsError,
    claims_store_description,
    write_export,
)
from scitex_writer._mcp.handlers._compile import _prepare

_ISOLATED = (
    "SCITEX_STORE_DSN",
    "HOME",
    "SCITEX_DIR",
    "SCITEX_CLEW_PROJECT",
    "SCITEX_WRITER_CLAIMS_STORE",
)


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


LEGACY = {"claims": {"example": {"type": "value", "value": {"value": 1}}}}
#: Nothing listens there, so every try to open this store fails at once.
NO_SERVER = "postgresql://nobody@127.0.0.1:1/none?connect_timeout=2"


@pytest.fixture
def host_store_down(fresh_machine) -> None:
    """What the engine process gets for a host's store, which does not answer."""
    store = ClaimsStore(dsn=NO_SERVER, project_scope="paper")
    os.environ.update(claims_store_engine_env(store))


def _paper(tmp_path, claims_file):
    """A paper with this ``claims.json``; the file."""
    (tmp_path / "00_shared").mkdir()
    (tmp_path / "01_manuscript").mkdir()
    source = tmp_path / "00_shared" / "claims.json"
    source.write_text(json.dumps(claims_file), encoding="utf-8")
    return source


@pytest.mark.parametrize(
    "without_claims",
    [
        {},
        {"version": "1.0"},
        {"version": "1.0", "claims": {}},
        {"version": "1.1", "claims": {}},
        {"version": "1.0", "claims": {}, "author_notes": "Keep this note."},
    ],
)
def test_a_file_without_claims_is_no_old_one(tmp_path, without_claims, host_store_down):
    # Arrange
    _paper(tmp_path, without_claims)
    # Act: it goes on to the store, and only that one cannot be reached.
    result = render_claims(str(tmp_path))
    # Assert
    assert result["error_kind"] == "clew_unavailable"


def test_a_store_from_the_host_takes_old_claims_in_by_itself(tmp_path, host_store_down):
    # Arrange
    _paper(tmp_path, LEGACY)
    # Act
    result = render_claims(str(tmp_path))
    # Assert
    assert result["error_kind"] == "clew_unavailable"


def test_an_old_file_stays_as_it_was_when_the_store_of_the_host_fails(tmp_path, host_store_down):
    # Arrange
    source = _paper(tmp_path, LEGACY)
    # Act
    render_claims(str(tmp_path))
    # Assert
    assert (json.loads(source.read_text()), os.listdir(source.parent)) == (
        LEGACY,
        ["claims.json"],
    )


@pytest.mark.parametrize("unusable", [[1], {"claims": [1]}])
def test_a_file_that_is_no_claims_file_is_named(tmp_path, unusable):
    # Arrange
    _paper(tmp_path, unusable)
    # Act
    result = render_claims(str(tmp_path))
    # Assert
    assert "claims.json" in result["error"]


def test_compile_refusal_says_the_claims_are_in_an_old_file(tmp_path):
    # Arrange
    _paper(tmp_path, LEGACY)
    # Act
    try:
        reason = _prepare(tmp_path, "manuscript")
    except LegacyClaimsError as refusal:
        reason = getattr(refusal, REFUSAL_REASON_ATTR)
    # Assert
    assert reason == "claims-in-old-file"


def test_compile_render_refuses_legacy_claims_before_opening_store(tmp_path):
    # Arrange
    shared = tmp_path / "00_shared"
    shared.mkdir()
    (tmp_path / "01_manuscript").mkdir()
    source = shared / "claims.json"
    original = json.dumps(LEGACY)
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
