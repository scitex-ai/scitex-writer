#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: src/scitex_writer/_mcp/handlers/_claim_store.py (+ _claim_scope.py)

"""A compile from another checkout never downgrades verified claims.

WHY THIS FILE EXISTS. Writer found its claims by ABSOLUTE path prefix. A
paper compiled from a linked ``git worktree`` therefore saw none of them,
"re-imported" every claim from the derived ``claims.json``, and the
re-registration reset all of them from ``verified`` to ``registered`` —
silently, in the main checkout's scope too. These tests pin:

* main checkout + linked worktree: since scitex-clew 0.58 every checkout,
  a linked worktree included, mints its own scope, and sharing is explicit
  (the main checkout's ``.scitex/clew/project-id`` copied into the
  worktree). A compile (``sync``) from a worktree never touches the main
  checkout's claims; one that SHARES the main scope keeps every claim
  verified, imports nothing and leaves the main rows' paths alone;
* a separate clone: its own scope; importing there leaves the original alone;
* a moved checkout: the stored paths follow the move (clew.relocate_claims),
  status is kept, nothing is imported, the export is unchanged, the move is
  reported, and the migration is idempotent;
* a retired claim still listed in an old ``claims.json`` is not revived.

Real repositories (``git init`` / ``worktree add`` / ``clone`` / ``mv``) in a
temp dir, a real PostgreSQL schema (``clew_store``), no mocks.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from scitex_writer._mcp.handlers._claim import add_claim, list_claims, remove_claim
from scitex_writer._mcp.handlers._claim_store import CLAIMS_FILE

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")

_GIT_ID = (
    "-c",
    "user.name=writer-test",
    "-c",
    "user.email=writer-test@example.invalid",
    "-c",
    "init.defaultBranch=main",
)


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *_GIT_ID, *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def study(tmp_path, clew_store):
    """A git repository holding a manuscript at ``paper/`` with one claim.

    The claim is registered through writer and then marked ``verified`` in
    clew, as ``clew verify`` would. No scope override is in force, so clew
    resolves the scope from the checkout, as a compile does.
    """
    previous = os.environ.pop("SCITEX_CLEW_PROJECT", None)
    repo = tmp_path / "study"
    paper = repo / "paper"
    (paper / "00_shared").mkdir(parents=True)
    contents = paper / "01_manuscript" / "contents"
    contents.mkdir(parents=True)
    (contents / "results.tex").write_text(
        "Accuracy reached \\vclaim{acc} on the test set.\n", encoding="utf-8"
    )
    (repo / "data").mkdir()
    (repo / "data" / "metrics.json").write_text(
        json.dumps({"test": {"acc": 0.91}}), encoding="utf-8"
    )
    (repo / "pyproject.toml").write_text("[project]\nname = 'study'\n")
    _git(repo, "init", "-q")
    added = add_claim(
        str(paper), "acc", "value", {"value": 0.91}, output_file="data/metrics.json"
    )
    assert added["success"], added
    _set_status(paper, "acc", "verified")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "paper with one claim")
    try:
        yield paper
    finally:
        if previous is not None:
            os.environ["SCITEX_CLEW_PROJECT"] = previous


def _clew_root(project: Path) -> str:
    """The clew project root a manuscript belongs to, by clew's own rule.

    The manuscript sits at ``<repo>/paper``; its clew project is the
    repository. Naming ``paper`` itself as ``project_root`` would open a
    different (empty) scope.
    """
    import scitex_clew

    return scitex_clew.project_root_info(start=project)["project_root"]


def _set_status(project: Path, claim_id: str, status: str) -> None:
    """Write a claim's status in clew's store, as ``clew verify`` does."""
    from scitex_clew import project_root
    from scitex_clew._claim._store import _open_store
    from scitex_dev.store import ANY_REVISION

    with project_root(_clew_root(project)):
        store = _open_store()
        try:
            store.put(
                {"claim_id": claim_id, "status": status},
                expected_revision=ANY_REVISION,
            )
        finally:
            store.close()


def _clew_row(project: Path, claim_id: str):
    """One claim as CLEW holds it in ``project``'s scope (not via writer)."""
    import scitex_clew

    rows = scitex_clew.list_claims(
        limit=10**6, include_superseded=True, project_root=_clew_root(project)
    )
    return {c.claim_id: c for c in rows}[claim_id]


def _scope(project: Path) -> str:
    from scitex_clew import project_root
    from scitex_clew._db._scope import resolve_project_scope

    with project_root(_clew_root(project)):
        return resolve_project_scope()


def _compile_from(project: Path) -> dict:
    """What a compile does with claims: sync the store and the export."""
    listed = list_claims(str(project))
    assert listed["success"], listed
    return listed


class TestLinkedWorktree:
    @pytest.fixture
    def worktree(self, study):
        repo = study.parent
        path = repo.parent / "study-wt"
        _git(repo, "worktree", "add", "-q", "-b", "wt", str(path))
        return path / "paper"

    @pytest.fixture
    def shared(self, study, worktree):
        """The worktree sharing the main scope, explicitly (clew >= 0.58)."""
        id_file = Path(".scitex") / "clew" / "project-id"
        _scope(study)  # mint the main checkout's id
        source = Path(_clew_root(study)) / id_file
        target = worktree.parent / id_file
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        return worktree

    def test_a_worktree_gets_its_own_scope(self, study, worktree):
        # Arrange
        main_scope = _scope(study)
        # Act
        worktree_scope = _scope(worktree)
        # Assert
        assert worktree_scope != main_scope

    def test_a_worktree_shares_the_main_scope_only_explicitly(self, study, shared):
        # Arrange
        main_scope = _scope(study)
        # Act
        worktree_scope = _scope(shared)
        # Assert
        assert worktree_scope == main_scope

    def test_compile_from_worktree_keeps_the_claim_verified(self, study, worktree):
        # Arrange
        # Act
        _compile_from(worktree)
        # Assert
        assert _clew_row(study, "acc").status == "verified"

    def test_compile_from_shared_worktree_reports_it_verified(self, study, shared):
        # Arrange
        # Act
        listed = _compile_from(shared)
        # Assert
        assert [(c["claim_id"], c["status"]) for c in listed["claims"]] == [
            ("acc", "verified")
        ]

    def test_compile_from_worktree_leaves_the_main_path_alone(self, study, worktree):
        # Arrange
        before = _clew_row(study, "acc").file_path
        # Act
        _compile_from(worktree)
        # Assert
        assert _clew_row(study, "acc").file_path == before

    def test_compile_from_shared_worktree_imports_nothing(self, study, shared):
        # Arrange
        # Act
        listed = _compile_from(shared)
        # Assert
        assert not [n for n in listed["notices"] if "IMPORTING" in n]

    def test_export_from_worktree_is_identical_to_main(self, study, worktree):
        # Arrange
        committed = (study / CLAIMS_FILE).read_text(encoding="utf-8")
        # Act
        _compile_from(worktree)
        # Assert
        assert (worktree / CLAIMS_FILE).read_text(encoding="utf-8") == committed


class TestSeparateClone:
    @pytest.fixture
    def clone(self, study):
        repo = study.parent
        path = repo.parent / "study-clone"
        _git(repo.parent, "clone", "-q", str(repo), str(path))
        return path / "paper"

    def test_a_clone_gets_its_own_scope(self, study, clone):
        # Arrange
        main_scope = _scope(study)
        # Act
        clone_scope = _scope(clone)
        # Assert
        assert clone_scope != main_scope

    def test_importing_into_a_clone_leaves_the_original_verified(self, study, clone):
        # Arrange
        # Act
        _compile_from(clone)
        # Assert
        assert _clew_row(study, "acc").status == "verified"

    def test_a_clone_imports_the_claim_into_its_own_scope(self, study, clone):
        # Arrange
        # Act
        _compile_from(clone)
        # Assert
        assert Path(_clew_row(clone, "acc").file_path).is_relative_to(clone.resolve())


class TestMovedCheckout:
    @pytest.fixture
    def moved(self, study):
        repo = study.parent
        target = repo.parent / "study-moved"
        shutil.move(str(repo), str(target))
        return target / "paper"

    def test_paths_follow_the_move(self, moved):
        # Arrange
        # Act
        _compile_from(moved)
        # Assert
        assert Path(_clew_row(moved, "acc").file_path).is_relative_to(moved.resolve())

    def test_the_source_path_follows_the_move(self, moved):
        # Arrange
        # Act
        _compile_from(moved)
        # Assert
        assert _clew_row(moved, "acc").source_file == str(
            moved.parent.resolve() / "data" / "metrics.json"
        )

    def test_the_move_is_reported(self, moved, caplog):
        # Arrange -- scitex-clew >= 0.43 re-keys a moved project itself when
        # it opens the store and reports it as a warning; older clew leaves it
        # to writer's own RELOCATED notice. Either way the author is told.
        caplog.set_level("WARNING")
        # Act
        listed = _compile_from(moved)
        # Assert
        assert [n for n in listed["notices"] if n.startswith("RELOCATED 1 claim")] or (
            "project moved from" in caplog.text
        )

    def test_the_migration_is_idempotent(self, moved):
        # Arrange
        _compile_from(moved)
        # Act
        again = _compile_from(moved)
        # Assert
        assert not [n for n in again["notices"] if "RELOCATED" in n]

    def test_status_is_kept_across_the_move(self, moved):
        # Arrange
        # Act
        _compile_from(moved)
        # Assert
        assert _clew_row(moved, "acc").status == "verified"

    def test_a_moved_checkout_imports_nothing(self, moved):
        # Arrange
        # Act
        listed = _compile_from(moved)
        # Assert
        assert not [n for n in listed["notices"] if "IMPORTING" in n]

    def test_export_after_the_move_is_unchanged(self, study):
        # Arrange
        committed = (study / CLAIMS_FILE).read_text(encoding="utf-8")
        target = study.parent.parent / "study-moved"
        shutil.move(str(study.parent), str(target))
        moved = target / "paper"
        # Act
        _compile_from(moved)
        # Assert
        assert (moved / CLAIMS_FILE).read_text(encoding="utf-8") == committed


class TestRetiredClaimIsNotRevived:
    def test_an_old_export_does_not_revive_a_retired_claim(self, study):
        # Arrange
        stale = (study / CLAIMS_FILE).read_text(encoding="utf-8")
        remove_claim(str(study), "acc")
        (study / CLAIMS_FILE).write_text(stale, encoding="utf-8")
        # Act
        _compile_from(study)
        # Assert
        assert _clew_row(study, "acc").status == "superseded"


# EOF
