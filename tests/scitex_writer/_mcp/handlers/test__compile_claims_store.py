#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: src/scitex_writer/_mcp/handlers/_compile.py (claims_store=)

"""A host hands the compile its project's claim store — per call, per thread.

A server that compiles many users' manuscripts in one process (the SciTeX Hub
editor) owns one private claim store per project. It passes that store to
``scitex_writer.compile.*(claims_store=...)``; the compile renders claims from
it inside the compiling thread and never touches ``os.environ``. With no store
(``ClaimsStore.none()``), the compile is NOT refused: claims_rendered.tex holds
no values (each ``\\vclaim`` prints ``[claim:<id>]``) and the render says so.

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

from scitex_writer._mcp.handlers._claim import add_claim, render_claims
from scitex_writer._mcp.handlers._claim_clew import (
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
        assert (
            env[CLAIMS_PRERENDERED_ENV]
            == hashlib.sha256((project / RENDERED).read_bytes()).hexdigest()
        )

    def test_env_store_is_not_written(self, tmp_path, pg_schema, host_stores):
        # Arrange: the environment's store is the pg_schema schema. It is read
        # directly by name, not through whatever SCITEX_STORE_DSN holds when
        # the assertion runs: that variable is process-wide, and reading
        # through it made this test depend on what other tests left behind.
        import psycopg
        from psycopg import sql

        from tests.conftest import PG_BASE_DSN

        _with_claim(_project(tmp_path, "paper"), host_stores[0], 0.91)
        # Act: every row in every table of the environment's schema.
        with psycopg.connect(PG_BASE_DSN, connect_timeout=10, autocommit=True) as conn:
            tables = [
                row[0]
                for row in conn.execute(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = %s",
                    (pg_schema,),
                )
            ]
            rows = {
                table: conn.execute(
                    sql.SQL("SELECT count(*) FROM {}.{}").format(
                        sql.Identifier(pg_schema),
                        sql.Identifier(table),
                    )
                ).fetchone()[0]
                for table in tables
            }
        # Assert: nothing landed in the environment's store.
        assert {table: n for table, n in rows.items() if n} == {}

    def test_no_claims_store_parameter_keeps_env_path(self, tmp_path, clew_store):
        # Arrange
        project = _project(tmp_path, "paper")
        add_claim(str(project), "acc", "value", {"value": 0.77})
        # Act
        env = _auto_render_claims(project)
        # Assert
        assert (env, "0.77" in (project / RENDERED).read_text()) == ({}, True)


class TestOldFileOnAHost:
    """A person in the browser cannot run ``claims migrate``: the host's store
    takes an old ``claims.json`` in, and the original stays beside it."""

    OLD = json.dumps(
        {"version": "1.0", "claims": {"acc": {"type": "value", "value": {"value": 0.83}}}}
    )

    def _old_paper(self, tmp_path: Path) -> Path:
        project = _project(tmp_path, "paper")
        (project / "00_shared" / "claims.json").write_text(self.OLD)
        return project

    def test_its_values_are_printed(self, tmp_path, host_stores):
        # Arrange
        project = self._old_paper(tmp_path)
        # Act
        _auto_render_claims(project, host_stores[0])
        # Assert
        assert "0.83" in (project / RENDERED).read_text(encoding="utf-8")

    def test_the_original_is_kept(self, tmp_path, host_stores):
        # Arrange
        project = self._old_paper(tmp_path)
        # Act
        _auto_render_claims(project, host_stores[0])
        # Assert
        assert (project / "00_shared/claims.json.pre-clew").read_text() == self.OLD

    def test_an_earlier_original_is_kept_too(self, tmp_path, host_stores):
        # Arrange
        project = self._old_paper(tmp_path)
        earlier = project / "00_shared/claims.json.pre-clew"
        earlier.write_text("an earlier one")
        # Act
        _auto_render_claims(project, host_stores[0])
        # Assert
        assert (earlier.read_text(), earlier.with_suffix(".pre-clew.2").read_text()) == (
            "an earlier one",
            self.OLD,
        )

    def test_a_note_in_a_file_without_claims_is_kept(self, tmp_path, host_stores):
        # Arrange
        project = _with_claim(_project(tmp_path, "paper"), host_stores[0], 0.91)
        note = '{"claims": {}, "author_notes": "Keep this note."}'
        (project / "00_shared/claims.json").write_text(note)
        # Act
        _auto_render_claims(project, host_stores[0])
        # Assert
        assert (project / "00_shared/claims.json.pre-clew").read_text() == note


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

    def test_registered_claims_do_not_refuse_the_compile(self, tmp_path):
        # Arrange
        project = self._registered(tmp_path)
        # Act
        env = _auto_render_claims(project, ClaimsStore.none())
        # Assert
        assert env["SCITEX_WRITER_CLAIMS_STORE"] == "unavailable"

    def test_registered_claims_render_without_values(self, tmp_path):
        # Arrange
        project = self._registered(tmp_path)
        # Act
        _auto_render_claims(project, ClaimsStore.none())
        # Assert: no alias, so \\vclaim{acc} prints [claim:acc].
        assert "v@claim@id@acc" not in (project / RENDERED).read_text()

    def test_a_stale_claims_rendered_tex_is_overwritten(self, tmp_path):
        # Arrange
        project = self._registered(tmp_path)
        (project / RENDERED).write_text("% stale 0.11\n", encoding="utf-8")
        # Act
        _auto_render_claims(project, ClaimsStore.none())
        # Assert
        assert "0.11" not in (project / RENDERED).read_text()

    def test_render_reports_the_no_store_state(self, tmp_path):
        # Arrange
        project = self._registered(tmp_path)
        # Act
        with claims_store_scope(ClaimsStore.none()):
            result = render_claims(str(project))
        # Assert
        assert (result["success"], result["store_state"]) == (True, "none")

    def test_notice_names_the_placeholder_not_postgres(self, tmp_path):
        # Arrange
        project = self._registered(tmp_path)
        # Act
        with claims_store_scope(ClaimsStore.none()):
            notice = render_claims(str(project))["notices"][0]
        # Assert
        assert ("[claim:<id>]" in notice, "postgres" in notice.lower()) == (
            True,
            False,
        )

    def test_template_without_claims_says_no_claims_yet(self, tmp_path):
        # Arrange
        project = _project(tmp_path, "paper")
        (project / "00_shared" / "claims.json").write_text(
            json.dumps({"version": "1.0", "claims": {}}), encoding="utf-8"
        )
        # Act
        with claims_store_scope(ClaimsStore.none()):
            result = render_claims(str(project))
        # Assert
        assert result["notices"] == ["No claims yet."]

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


class TestNoStoreNamed:
    """No store named (no host store, no SCITEX_STORE_DSN) vs a named one.

    Each case runs in a child process with its OWN environment, so the
    parent's store selectors are untouched. The loader fails the way an
    unreachable store does (ClewUnavailableError); what is under test is the
    policy that decides "no store" (degrade) from "store error" (raise).
    """

    _PROBE = (
        "import sys; from pathlib import Path\n"
        "from scitex_writer._mcp.handlers._claim_clew import ClewUnavailableError\n"
        "from scitex_writer._mcp.handlers._claim_no_store import load_unless_no_store\n"
        "def unreachable(path):\n"
        "    raise ClewUnavailableError('store unreachable')\n"
        "try:\n"
        "    print(load_unless_no_store(Path('.'), unreachable))\n"
        "except ClewUnavailableError:\n"
        "    print('raised')\n"
    )

    def _probe(self, **env_overrides) -> str:
        import os
        import subprocess
        import sys

        env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("SCITEX_STORE_DSN", "SCITEX_WRITER_CLAIMS_STORE")
        }
        env.update(env_overrides)
        out = subprocess.run(
            [sys.executable, "-c", self._PROBE],
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert out.returncode == 0, out.stderr
        return out.stdout.strip().splitlines()[-1]

    def test_unreachable_default_store_degrades(self):
        # Arrange: nothing names a store.
        env = {}
        # Act
        printed = self._probe(**env)
        # Assert
        assert printed == "None"

    def test_named_store_that_fails_still_fails(self):
        # Arrange: SCITEX_STORE_DSN names a store.
        env = {"SCITEX_STORE_DSN": "postgresql://nobody@127.0.0.1:9/scitex"}
        # Act
        printed = self._probe(**env)
        # Assert
        assert printed == "raised"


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
