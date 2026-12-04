#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: src/scitex_writer/_mcp/handlers/_compile.py (claims_store=)

"""A host hands the compile its project's claim store — per call, per thread.

A server that compiles many users' manuscripts in one process (the SciTeX Hub
editor) owns one private claim store per project. It passes that store to
``scitex_writer.compile.*(claims_store=...)``; the compile renders claims from
it inside the compiling thread and never touches ``os.environ``. With no store
(``ClaimsStore.none()``), a manuscript with registered claims is refused with
a clear message and no claims_rendered.tex is written.

Real PostgreSQL schemas (``pg_schema`` plus two host stores the environment
does not name), real files, no mocks.
"""

from __future__ import annotations

import json
import threading
import uuid
from pathlib import Path
from typing import Iterator

import pytest

from scitex_writer import compile as sw_compile
from scitex_writer._mcp.handlers._claim import add_claim
from scitex_writer._mcp.handlers._claim_clew import (
    NO_CLAIMS_STORE_MESSAGE,
    ClaimsStore,
    claims_store_scope,
)
from scitex_writer._mcp.handlers._compile import (
    CLAIMS_PRERENDERED_ENV,
    _auto_render_claims,
)

RENDERED = Path("00_shared") / "claims_rendered.tex"


def _project(tmp_path: Path, name: str) -> Path:
    project = tmp_path / name
    (project / "00_shared").mkdir(parents=True)
    contents = project / "01_manuscript" / "contents"
    contents.mkdir(parents=True)
    (contents / "results.tex").write_text(
        "Accuracy reached \\vclaim{acc} on the test set.\n", encoding="utf-8"
    )
    return project


def _with_claim(project: Path, store: ClaimsStore, value: float) -> Path:
    """Register ``acc`` = value in ``store`` (writes the derived claims.json)."""
    with claims_store_scope(store):
        result = add_claim(str(project), "acc", "value", {"value": value})
    assert result["success"], result
    return project


@pytest.fixture()
def host_stores(pg_schema: str) -> Iterator[list[ClaimsStore]]:
    """Two host stores on schemas the environment does NOT name.

    ``pg_schema`` points ``SCITEX_STORE_DSN`` at a third schema, so a compile
    that fell back to the environment would read neither of these.
    """
    import psycopg
    from scitex_clew._db import reset_db

    from tests.conftest import PG_BASE_DSN

    schemas = [f"writer_host_{uuid.uuid4().hex[:12]}" for _ in range(2)]
    with psycopg.connect(PG_BASE_DSN, connect_timeout=10, autocommit=True) as conn:
        for schema in schemas:
            conn.execute(f'CREATE SCHEMA "{schema}"')
    separator = "&" if "?" in PG_BASE_DSN else "?"
    reset_db()
    try:
        yield [
            ClaimsStore(
                dsn=f"{PG_BASE_DSN}{separator}options=-csearch_path%3D{schema}",
                project_scope=f"scope-{schema}",
            )
            for schema in schemas
        ]
    finally:
        reset_db()
        with psycopg.connect(PG_BASE_DSN, connect_timeout=10, autocommit=True) as conn:
            for schema in schemas:
                conn.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')


class TestExplicitStore:
    def test_claims_render_from_the_host_store(self, tmp_path, host_stores):
        # Arrange
        project = _with_claim(_project(tmp_path, "paper"), host_stores[0], 0.91)
        # Act
        _auto_render_claims(project, host_stores[0])
        # Assert
        assert "0.91" in (project / RENDERED).read_text(encoding="utf-8")

    def test_engine_env_carries_the_rendered_hash(self, tmp_path, host_stores):
        # Arrange
        import hashlib

        project = _with_claim(_project(tmp_path, "paper"), host_stores[0], 0.91)
        # Act
        env = _auto_render_claims(project, host_stores[0])
        # Assert
        assert env == {
            CLAIMS_PRERENDERED_ENV: hashlib.sha256(
                (project / RENDERED).read_bytes()
            ).hexdigest()
        }

    def test_env_store_is_not_written(self, tmp_path, host_stores):
        # Arrange
        import scitex_clew

        project = _with_claim(_project(tmp_path, "paper"), host_stores[0], 0.91)
        # Act
        env_claims = scitex_clew.list_claims(
            file_path_prefix=str(project.resolve()), project_root=str(project)
        )
        # Assert
        assert env_claims == []

    def test_no_claims_store_parameter_keeps_env_path(self, tmp_path, clew_store):
        # Arrange
        project = _project(tmp_path, "paper")
        add_claim(str(project), "acc", "value", {"value": 0.77})
        # Act
        env = _auto_render_claims(project)
        # Assert
        assert (env, "0.77" in (project / RENDERED).read_text()) == ({}, True)


class TestNoStore:
    def _registered(self, tmp_path: Path) -> Path:
        project = _project(tmp_path, "paper")
        (project / "00_shared" / "claims.json").write_text(
            json.dumps(
                {"version": "1.0", "claims": {"acc": {"type": "value", "value": 1}}}
            ),
            encoding="utf-8",
        )
        return project

    def test_compile_refuses_with_the_clear_message(self, tmp_path):
        # Arrange
        project = self._registered(tmp_path)
        # Act
        result = sw_compile.manuscript(
            str(project), claims_store=ClaimsStore.none(), quiet=True
        )
        # Assert
        assert (result["success"], result["error"]) == (False, NO_CLAIMS_STORE_MESSAGE)

    def test_message_names_no_postgres_install_hint(self, tmp_path):
        # Arrange
        project = self._registered(tmp_path)
        # Act
        result = sw_compile.manuscript(
            str(project), claims_store=ClaimsStore.none(), quiet=True
        )
        # Assert
        assert "postgres" not in result["error"].lower()

    def test_no_claims_rendered_tex_is_written(self, tmp_path):
        # Arrange
        project = self._registered(tmp_path)
        # Act
        sw_compile.manuscript(str(project), claims_store=ClaimsStore.none(), quiet=True)
        # Assert
        assert not (project / RENDERED).exists()

    def test_a_stale_claims_rendered_tex_is_left_unshipped(self, tmp_path):
        # Arrange
        project = self._registered(tmp_path)
        (project / RENDERED).write_text("% stale 0.11\n", encoding="utf-8")
        # Act
        result = sw_compile.supplementary(
            str(project), claims_store=ClaimsStore.none(), quiet=True
        )
        # Assert
        assert result.get("error_kind") == "claims_store_unavailable"

    def test_template_without_claims_renders_an_empty_set(self, tmp_path):
        # Arrange
        project = _project(tmp_path, "paper")
        (project / "00_shared" / "claims.json").write_text(
            json.dumps({"version": "1.0", "claims": {}}), encoding="utf-8"
        )
        # Act
        _auto_render_claims(project, ClaimsStore.none())
        # Assert
        assert (project / RENDERED).is_file()


class TestConcurrentCompiles:
    def test_two_threads_each_read_only_their_own_store(self, tmp_path, host_stores):
        # Arrange — one project per store, same claim id, different values.
        projects = [
            _with_claim(_project(tmp_path, "paper_a"), host_stores[0], 0.111),
            _with_claim(_project(tmp_path, "paper_b"), host_stores[1], 0.222),
        ]
        barrier = threading.Barrier(2)
        errors: list[BaseException] = []

        def compile_claims(project: Path, store: ClaimsStore) -> None:
            try:
                barrier.wait(timeout=60)
                for _ in range(3):
                    _auto_render_claims(project, store)
            except BaseException as exc:  # surfaced by the assert below
                errors.append(exc)

        threads = [
            threading.Thread(target=compile_claims, args=(p, s))
            for p, s in zip(projects, host_stores)
        ]
        # Act
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=180)
        rendered = [(p / RENDERED).read_text(encoding="utf-8") for p in projects]
        # Assert
        assert (
            errors,
            "0.111" in rendered[0],
            "0.222" in rendered[0],
            "0.222" in rendered[1],
            "0.111" in rendered[1],
        ) == ([], True, False, True, False)


# EOF
