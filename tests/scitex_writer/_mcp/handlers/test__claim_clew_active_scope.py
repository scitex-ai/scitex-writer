#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: _claim_clew.claims_store_scope (active store, no parameter)

"""A host that cannot pass ``claims_store=`` sets it for the block instead.

An MCP tool or a ``project_dir``-only API calls writer without the parameter.
``scitex_writer.compile.claims_store_scope(store)`` makes that store ACTIVE.
Claim operations, compiles and their engine subprocesses use it. Under
``ClaimsStore.none()`` claim reads/writes refuse and compiles render no
claim values; nothing falls back to the process
environment's store. Real PostgreSQL schemas, no mocks.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Iterator

import pytest

from scitex_writer import compile as sw_compile
from scitex_writer._mcp.handlers._claim import add_claim, list_claims
from scitex_writer._mcp.handlers._claim_clew import (
    ClaimsStore,
    active_claims_store,
)
from scitex_writer._mcp.handlers._compile import _auto_render_claims

RENDERED = Path("00_shared") / "claims_rendered.tex"


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "paper"
    (project / "00_shared").mkdir(parents=True)
    contents = project / "01_manuscript" / "contents"
    contents.mkdir(parents=True)
    (contents / "results.tex").write_text("Accuracy reached \\vclaim{acc}.\n")
    return project


@pytest.fixture()
def host_store(clew_store: str) -> Iterator[ClaimsStore]:
    """A host store on a schema the environment (clew_store) does NOT name."""
    import psycopg
    from scitex_clew._db import reset_db

    from tests.conftest import PG_BASE_DSN

    schema = f"writer_active_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(PG_BASE_DSN, connect_timeout=10, autocommit=True) as conn:
        conn.execute(f'CREATE SCHEMA "{schema}"')
    separator = "&" if "?" in PG_BASE_DSN else "?"
    reset_db()
    try:
        yield ClaimsStore(
            dsn=f"{PG_BASE_DSN}{separator}options=-csearch_path%3D{schema}",
            project_scope=f"scope-{schema}",
        )
    finally:
        reset_db()
        with psycopg.connect(PG_BASE_DSN, connect_timeout=10, autocommit=True) as conn:
            conn.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')


def _register_in_scope(project: Path, store: ClaimsStore, value: float) -> None:
    with sw_compile.claims_store_scope(store):
        result = add_claim(str(project), "acc", "value", {"value": value})
    if not result["success"]:
        raise RuntimeError(result)


class TestActiveHostStore:
    def test_render_without_parameter_reads_the_active_store(
        self, tmp_path, host_store
    ):
        # Arrange
        project = _project(tmp_path)
        _register_in_scope(project, host_store, 0.91)
        # Act
        with sw_compile.claims_store_scope(host_store):
            _auto_render_claims(project)
        # Assert
        assert "0.91" in (project / RENDERED).read_text(encoding="utf-8")

    def test_engine_env_follows_the_active_store(self, tmp_path, host_store):
        # Arrange
        project = _project(tmp_path)
        # Act
        with sw_compile.claims_store_scope(host_store):
            env = _auto_render_claims(project)
        # Assert
        assert env["SCITEX_CLEW_PROJECT"] == host_store.project_scope

    def test_scope_exit_clears_the_active_store(self, host_store):
        # Arrange
        with sw_compile.claims_store_scope(host_store):
            pass
        # Act
        active = active_claims_store()
        # Assert
        assert active is None


class TestActiveNoStore:
    def test_add_claim_refuses_without_touching_the_env_store(
        self, tmp_path, clew_store
    ):
        # Arrange
        project = _project(tmp_path)
        # Act
        with sw_compile.claims_store_scope(ClaimsStore.none()):
            result = add_claim(str(project), "acc", "value", {"value": 0.91})
        # Assert
        assert "No claim store is configured for this project" in result["error"]

    def test_list_claims_does_not_read_the_env_store(self, tmp_path, clew_store):
        # Arrange: the ENV store holds this manuscript's claim.
        project = _project(tmp_path)
        add_claim(str(project), "acc", "value", {"value": 0.91})
        # Act
        with sw_compile.claims_store_scope(ClaimsStore.none()):
            listed = list_claims(str(project))
        # Assert
        assert listed["success"] is False

    def test_compile_without_parameter_renders_no_claim_values(self, tmp_path):
        # Arrange
        from scitex_writer._mcp.handlers._compile import _auto_render_claims

        project = _project(tmp_path)
        (project / "00_shared" / "claims.json").write_text(
            json.dumps({"claims": {"acc": {"type": "value", "value": 1}}})
        )
        # Act
        with sw_compile.claims_store_scope(ClaimsStore.none()):
            _auto_render_claims(project)
        # Assert
        rendered = (project / "00_shared" / "claims_rendered.tex").read_text()
        assert "v@claim@id@acc" not in rendered


# EOF
