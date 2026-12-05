#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: _claim_clew.claims_store_engine_env, _mcp.utils.engine_subprocess_env

"""The compile's engine SUBPROCESSES use the same claim store as the compile.

Context variables do not cross a process boundary. compile.sh runs the
provenance checks, render_claims.py and the ``clew`` CLI as subprocesses, and
before this fix they opened the server process's own store. On the dev hub
that is the shared cards store, so the provenance gate aborted the compile
with "claim store is unreachable". The compile now hands each engine
subprocess its store through the subprocess's OWN environment: clew's
selectors for a host store, and an explicit "unavailable" state (selectors
removed) when the host has none.

Real PostgreSQL schemas and real subprocesses; no mocks.
"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Iterator

import pytest

from scitex_writer._mcp.handlers._claim import add_claim
from scitex_writer._mcp.handlers._claim_clew import (
    CLAIMS_STORE_STATE_ENV,
    ClaimsStore,
    claims_store_engine_env,
    claims_store_scope,
)
from scitex_writer._mcp.handlers._compile import _auto_render_claims
from scitex_writer._mcp.utils import engine_subprocess_env

SCRIPTS = Path(__file__).resolve().parents[4] / "scripts" / "python"
UNREACHABLE = "postgresql://writer_tests@127.0.0.1:1/env_store_must_not_be_used"


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "paper"
    (project / "00_shared").mkdir(parents=True)
    contents = project / "01_manuscript" / "contents"
    contents.mkdir(parents=True)
    (contents / "results.tex").write_text("Accuracy reached \\vclaim{acc}.\n")
    return project


@pytest.fixture()
def host_store(pg_schema: str) -> Iterator[ClaimsStore]:
    """One host store on a schema the environment does NOT name."""
    import psycopg
    from scitex_clew._db import reset_db

    from tests.conftest import PG_BASE_DSN

    schema = f"writer_engine_{uuid.uuid4().hex[:12]}"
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


def _register(project: Path, store: ClaimsStore, value: float) -> None:
    """Register ``acc`` in ``store`` only (setup; raises if it fails)."""
    with claims_store_scope(store):
        result = add_claim(str(project), "acc", "value", {"value": value})
    if not result["success"]:
        raise RuntimeError(result)


def _run_script(name: str, project: Path, env: dict, *args: str):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), str(project), *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
        check=False,
    )


def _child_env(project: Path, claims_store) -> dict:
    """What run_compile_script hands compile.sh, with the env store UNREACHABLE."""
    base = {**os.environ, "SCITEX_STORE_DSN": UNREACHABLE}
    saved = os.environ.get("SCITEX_STORE_DSN")
    os.environ["SCITEX_STORE_DSN"] = UNREACHABLE
    try:
        env = engine_subprocess_env(
            project, extra_env=claims_store_engine_env(claims_store)
        )
    finally:
        if saved is None:
            os.environ.pop("SCITEX_STORE_DSN", None)
        else:
            os.environ["SCITEX_STORE_DSN"] = saved
    return {**env, "PYTHONPATH": base.get("PYTHONPATH", "")}


class TestEngineEnvContract:
    def test_host_store_is_handed_over_as_clews_selectors(self):
        # Arrange
        store = ClaimsStore(dsn="postgresql://h/db", project_scope="scope-1")
        # Act
        env = claims_store_engine_env(store)
        # Assert
        assert env == {
            "SCITEX_STORE_DSN": "postgresql://h/db",
            "SCITEX_CLEW_PROJECT": "scope-1",
            CLAIMS_STORE_STATE_ENV: "host",
        }

    def test_no_store_removes_the_selectors_and_says_unavailable(self):
        # Arrange
        store = ClaimsStore.none()
        # Act
        env = claims_store_engine_env(store)
        # Assert
        assert env == {
            "SCITEX_STORE_DSN": None,
            "SCITEX_CLEW_PROJECT": None,
            CLAIMS_STORE_STATE_ENV: "unavailable",
        }

    def test_no_parameter_changes_nothing(self):
        # Arrange
        store = None
        # Act
        env = claims_store_engine_env(store)
        # Assert
        assert env == {}

    def test_no_store_child_does_not_inherit_the_servers_store(self, tmp_path):
        # Arrange
        project = _project(tmp_path)
        # Act
        env = _child_env(project, ClaimsStore.none())
        # Assert
        assert "SCITEX_STORE_DSN" not in env

    def test_parent_environment_is_not_modified(self, tmp_path):
        # Arrange
        before = os.environ.get("SCITEX_STORE_DSN")
        store = ClaimsStore(dsn="postgresql://h/db", project_scope="scope-1")
        # Act
        engine_subprocess_env(
            _project(tmp_path), extra_env=claims_store_engine_env(store)
        )
        # Assert
        assert os.environ.get("SCITEX_STORE_DSN") == before

    def test_store_env_is_returned_even_without_claims_json(self, tmp_path):
        # Arrange: the provenance checks open clew even with nothing to render.
        store = ClaimsStore(dsn="postgresql://h/db", project_scope="scope-1")
        # Act
        env = _auto_render_claims(_project(tmp_path), store)
        # Assert
        assert env["SCITEX_CLEW_PROJECT"] == "scope-1"


class TestEngineSubprocessesUseTheProjectStore:
    def test_render_step_reads_the_project_store_not_the_env_store(
        self, tmp_path, host_store
    ):
        # Arrange: the claim lives ONLY in the project store; env is unreachable.
        project = _project(tmp_path)
        _register(project, host_store, 0.91)
        env = _child_env(project, host_store)
        # Act
        result = _run_script("render_claims.py", project, env)
        # Assert
        assert (
            result.returncode,
            "0.91" in (project / "00_shared" / "claims_rendered.tex").read_text(),
        ) == (0, True)

    def test_claim_value_check_reads_the_project_store(self, tmp_path, host_store):
        # Arrange
        project = _project(tmp_path)
        _register(project, host_store, 0.91)
        env = _child_env(project, host_store)
        # Act
        result = _run_script("check_claim_values.py", project, env, "--level", "error")
        # Assert
        assert result.returncode == 0, result.stdout + result.stderr


class TestEngineSubprocessesWithoutAStore:
    def test_clew_verify_reports_the_no_store_state(self, tmp_path):
        # Arrange
        project = _project(tmp_path)
        env = _child_env(project, ClaimsStore.none())
        # Act
        result = _run_script("check_clew_verify.py", project, env, "--level", "warn")
        # Assert
        assert "no claim store is configured for this project" in result.stdout

    def test_clew_verify_does_not_fail_a_manuscript_without_claims(self, tmp_path):
        # Arrange
        project = _project(tmp_path)
        env = _child_env(project, ClaimsStore.none())
        # Act
        result = _run_script("check_clew_verify.py", project, env, "--level", "error")
        # Assert
        assert result.returncode == 0, result.stdout + result.stderr

    def test_clew_completeness_reports_the_no_store_state(self, tmp_path):
        # Arrange
        project = _project(tmp_path)
        env = _child_env(project, ClaimsStore.none())
        # Act
        result = _run_script(
            "check_clew_completeness.py", project, env, "--level", "warn"
        )
        # Assert
        assert "no claim store is configured for this project" in result.stdout

    def test_claim_values_check_passes_without_opening_a_store(self, tmp_path):
        # Arrange: a template claims.json (no claims) on a host without a store.
        project = _project(tmp_path)
        (project / "00_shared" / "claims.json").write_text('{"claims": {}}')
        env = _child_env(project, ClaimsStore.none())
        # Act
        result = _run_script("check_claim_values.py", project, env, "--level", "error")
        # Assert
        assert result.returncode == 0, result.stdout + result.stderr

    def test_render_step_says_no_claims_yet_for_a_template(self, tmp_path):
        # Arrange
        project = _project(tmp_path)
        (project / "00_shared" / "claims.json").write_text('{"claims": {}}')
        env = _child_env(project, ClaimsStore.none())
        # Act
        result = _run_script("render_claims.py", project, env)
        # Assert
        assert (result.returncode, "No claims yet." in result.stdout) == (0, True)

    def test_render_step_degrades_registered_claims_to_placeholders(self, tmp_path):
        # Arrange: claims registered, but this host has no store for them.
        project = _project(tmp_path)
        (project / "00_shared" / "claims.json").write_text(
            '{"claims": {"acc": {"type": "value", "value": 0.91}}}'
        )
        env = _child_env(project, ClaimsStore.none())
        # Act
        result = _run_script("render_claims.py", project, env)
        # Assert
        rendered = (project / "00_shared" / "claims_rendered.tex").read_text()
        assert (result.returncode, "0.91" in rendered) == (0, False)

    def test_claim_values_check_passes_registered_claims_without_a_store(
        self, tmp_path
    ):
        # Arrange
        project = _project(tmp_path)
        (project / "00_shared" / "claims.json").write_text(
            '{"claims": {"acc": {"type": "value", "value": 0.91}}}'
        )
        env = _child_env(project, ClaimsStore.none())
        # Act
        result = _run_script("check_claim_values.py", project, env, "--level", "error")
        # Assert
        assert result.returncode == 0, result.stdout + result.stderr


# EOF
