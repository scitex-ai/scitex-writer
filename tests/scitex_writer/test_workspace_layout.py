#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/test_workspace_layout.py

"""Guard the published project layout against drift.

The point of these tests is NOT to restate the constants — that would pass
forever no matter what the tree looks like. Each drift guard below compares the
published layout against a SECOND, independent statement of the same fact:

  - the ``.scitex/writer`` segment, against what ``ensure_workspace`` creates;
  - the ``scripts/shell/compile_<doc_type>.sh`` tail, against the scripts that
    actually exist in this repository, which is the project template;
  - the compile runner's resolution, against the published relpath.

If any of those pairs stops agreeing, a downstream caller is about to get a
path that does not exist — which is exactly how full compilation shipped dead
(rc=127) in 2026-08.
"""

from __future__ import annotations

import os
import re
import shutil
import warnings
from pathlib import Path

import pytest
import tomllib

from scitex_writer import ensure_workspace
from scitex_writer.workspace_layout import (
    _SCRIPTS_SENTINEL,
    COMPILE_SCRIPT_RELPATHS,
    ENGINE_RELPATHS,
    ENGINE_ROOT_ENV,
    LOG_RELPATH,
    SHELL_SCRIPTS_RELPATH,
    WORKSPACE_RELPATH,
    EngineNotFoundError,
    NotAWriterWorkspaceError,
    _write_under,
    compile_script,
    compile_script_relpath,
    engine_env,
    engine_root,
    engine_script,
    is_inside,
    is_workspace,
    package_scripts_dir,
    prune_vendored_engine,
    resolve_workspace,
    vendored_engine_paths,
    workspace_dir,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
_PACKAGE_DIR = REPO_ROOT / "src" / "scitex_writer"

DOC_TYPES = ("manuscript", "supplementary", "revision")


# ---------------------------------------------------------------------------
# workspace_dir
# ---------------------------------------------------------------------------


def test_workspace_dir_appends_the_hidden_segment(tmp_path: Path):
    # Arrange
    project_root = tmp_path
    # Act
    resolved = workspace_dir(project_root)
    # Assert
    assert resolved == project_root / ".scitex" / "writer"


def test_workspace_dir_accepts_a_string_path(tmp_path: Path):
    # Arrange
    expected = workspace_dir(tmp_path)
    # Act
    resolved = workspace_dir(str(tmp_path))
    # Assert
    assert resolved == expected


def test_workspace_dir_does_not_try_to_detect_which_root_it_was_given(
    tmp_path: Path,
):
    """Composing twice must produce an obviously wrong path, not a plausible one.

    The scitex-writer repository is itself a workspace that ALSO contains a
    ``.scitex/writer/`` directory, so no heuristic can tell a project root from
    a workspace by looking at the path. A helper that appeared to would be
    wrong exactly where it was trusted.
    """
    # Arrange
    once = workspace_dir(tmp_path)
    # Act
    twice = workspace_dir(once)
    # Assert
    assert twice == once / ".scitex" / "writer"


# ---------------------------------------------------------------------------
# DRIFT GUARD — the segment agrees with what ensure_workspace creates
# ---------------------------------------------------------------------------


def test_workspace_dir_agrees_with_ensure_workspace(tmp_path: Path):
    """``ensure_workspace`` writes the canonical workspace; we must name it.

    Pre-seeded so ``ensure_workspace`` returns the existing directory instead
    of cloning the template over the network — the assertion under test is the
    PATH, not the clone.
    """
    # Arrange
    seeded = tmp_path / ".scitex" / "writer"
    seeded.mkdir(parents=True)
    (seeded / "marker").write_text("", encoding="utf-8")
    # Act
    created = ensure_workspace(tmp_path)
    # Assert
    assert Path(created) == workspace_dir(tmp_path)


# ---------------------------------------------------------------------------
# compile_script_relpath
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("doc_type", DOC_TYPES)
def test_compile_script_relpath_is_not_absolute(doc_type: str):
    # Arrange
    relpath = compile_script_relpath(doc_type)
    # Act
    absolute = relpath.is_absolute()
    # Assert
    assert absolute is False


@pytest.mark.parametrize("doc_type", DOC_TYPES)
def test_compile_script_relpath_starts_at_the_shell_scripts_dir(doc_type: str):
    # Arrange
    depth = len(SHELL_SCRIPTS_RELPATH.parts)
    # Act
    head = compile_script_relpath(doc_type).parts[:depth]
    # Assert
    assert head == SHELL_SCRIPTS_RELPATH.parts


@pytest.mark.parametrize("doc_type", DOC_TYPES)
def test_compile_script_relpath_is_named_for_its_doc_type(doc_type: str):
    # Arrange
    expected = f"compile_{doc_type}.sh"
    # Act
    name = compile_script_relpath(doc_type).name
    # Assert
    assert name == expected


@pytest.mark.parametrize("doc_type", DOC_TYPES)
def test_compile_script_relpath_carries_no_workspace_segment(doc_type: str):
    """The relpath must NOT include ``.scitex/writer``.

    If it did, a caller composing ``workspace_dir(root) / relpath`` would get
    the segment twice — and a caller that already holds a workspace would get
    it once too often. Keeping the two halves disjoint is what makes them
    composable.
    """
    # Arrange
    hidden_segment = WORKSPACE_RELPATH.parts[0]
    # Act
    parts = compile_script_relpath(doc_type).parts
    # Assert
    assert hidden_segment not in parts


def _rejection_message(doc_type: str) -> str:
    """The ValueError text for an unknown doc_type, as a plain string.

    Kept out of the test bodies so each message assertion stays a single
    assertion — ``pytest.raises`` counts as one on its own.
    """
    try:
        compile_script_relpath(doc_type)
    except ValueError as exc:
        return str(exc)
    raise AssertionError(f"compile_script_relpath({doc_type!r}) did not raise")


def test_compile_script_relpath_rejects_an_unknown_doc_type():
    # Arrange
    unknown = "bogus"

    def _call():
        return compile_script_relpath(unknown)

    # Act
    raised = pytest.raises(ValueError)
    # Assert
    with raised:
        _call()


def test_compile_script_relpath_error_names_the_valid_doc_types():
    """A caller supplying a bad doc_type cannot see the dict; tell them."""
    # Arrange
    unknown = "bogus"
    # Act
    message = _rejection_message(unknown)
    # Assert
    assert all(doc_type in message for doc_type in DOC_TYPES)


def test_compile_script_relpath_error_names_the_offending_value():
    # Arrange
    unknown = "bogus"
    # Act
    message = _rejection_message(unknown)
    # Assert
    assert unknown in message


# ---------------------------------------------------------------------------
# DRIFT GUARD — the tail agrees with the scripts that actually exist
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("doc_type", DOC_TYPES)
def test_published_relpath_locates_a_real_script_in_this_repo(doc_type: str):
    """This repository IS the project template, so the tail must resolve here.

    A rename or move of ``scripts/shell/compile_*.sh`` that forgets this module
    fails here rather than in a downstream package's production logs.
    """
    # Arrange
    script = REPO_ROOT / compile_script_relpath(doc_type)
    # Act
    exists = script.is_file()
    # Assert
    assert exists, f"{script} does not exist — layout drifted"


def test_every_doc_type_the_compiler_knows_is_published():
    """The rest of writer must not know a doc_type the layout does not."""
    # Arrange
    from scitex_writer._dataclasses.config import DOC_TYPE_DIRS

    # Act
    published = set(COMPILE_SCRIPT_RELPATHS)
    # Assert
    assert published == set(DOC_TYPE_DIRS)


# ---------------------------------------------------------------------------
# DRIFT GUARD — the compile runner resolves through the published layout
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("doc_type", DOC_TYPES)
def test_runner_resolves_scripts_through_the_published_relpath(
    tmp_path: Path, doc_type: str
):
    # Arrange
    from scitex_writer._compile._runner import _get_compile_script

    # Act
    resolved = _get_compile_script(tmp_path, doc_type)
    # Assert
    assert resolved == engine_root() / compile_script_relpath(doc_type)


def test_runner_returns_none_for_an_unknown_doc_type(tmp_path: Path):
    """``run_compile`` branches on falsiness here; keep that shape."""
    # Arrange
    from scitex_writer._compile._runner import _get_compile_script

    # Act
    resolved = _get_compile_script(tmp_path, "bogus")
    # Assert
    assert resolved is None


# ---------------------------------------------------------------------------
# resolve_workspace — the leaf-owned root->workspace contract (hub 2026-09-14)
#
# The compile handlers call resolve_workspace(resolve_project_path(dir)).
# resolve_project_path only absolutises, so the ROOT-vs-WORKSPACE decision is
# entirely in this pure function. These are the three hub-required regressions,
# expressed without mocks (the function is pure: it reads the tree, returns a
# path, or raises a named error).
# ---------------------------------------------------------------------------


def _seed_project(root: Path) -> Path:
    """Create <root>/.scitex/writer with 00_shared/ (an initialised project)."""
    ws = root / ".scitex" / "writer"
    ws.mkdir(parents=True)
    (ws / "00_shared").mkdir()
    return ws


def test_resolve_workspace_given_a_project_root_maps_to_workspace(tmp_path: Path):
    # Arrange
    ws = _seed_project(tmp_path)
    # Act
    resolved = resolve_workspace(tmp_path)
    # Assert: the hub passes the ROOT; the leaf maps it to the workspace
    assert resolved == ws


def test_resolve_workspace_given_an_existing_workspace_returns_it(tmp_path: Path):
    # Arrange
    ws = _seed_project(tmp_path)
    # Act
    resolved = resolve_workspace(ws)
    # Assert: a path that already IS a workspace is used as is (no double-nest)
    assert resolved == ws


def _named_error_for(path: Path) -> NotAWriterWorkspaceError:
    """Return the NotAWriterWorkspaceError ``resolve_workspace`` raises for
    ``path``.

    Kept out of the test bodies so each test is a single assertion (STX-TQ007):
    the ``pytest.raises`` equivalent lives here, not in the test.
    """
    try:
        resolve_workspace(path)
    except NotAWriterWorkspaceError as exc:
        return exc
    raise AssertionError(f"resolve_workspace({path!r}) did not raise")


def test_resolve_workspace_given_a_non_writer_dir_raises_the_named_error(
    tmp_path: Path,
):
    # Arrange
    stray = tmp_path / "just-a-folder"
    stray.mkdir()
    # Act
    error = _named_error_for(stray)
    # Assert: the error NAMES the path given
    assert str(stray) in str(error)


def test_resolve_workspace_named_error_points_at_the_expected_workspace(
    tmp_path: Path,
):
    # Arrange
    stray = tmp_path / "just-a-folder"
    stray.mkdir()
    # Act
    error = _named_error_for(stray)
    # Assert: the error also names where the workspace would be (root/.scitex/writer)
    assert ".scitex/writer" in str(error)


def test_resolve_workspace_named_error_is_not_a_bare_file_not_found(tmp_path: Path):
    """The whole defect was a bare FileNotFoundError on root/00_shared/... ."""
    # Arrange
    stray = tmp_path / "just-a-folder"
    stray.mkdir()
    # Act
    error = _named_error_for(stray)
    # Assert: it is the named contract error, not FileNotFoundError
    assert not isinstance(error, FileNotFoundError)


def test_is_workspace_distinguishes_workspace_from_root(tmp_path: Path):
    # Arrange
    ws = _seed_project(tmp_path)
    # Act
    root_is_ws = is_workspace(tmp_path)
    ws_is_ws = is_workspace(ws)
    # Assert: the root is not a workspace; the workspace is
    assert ws_is_ws is True and root_is_ws is False


# ---------------------------------------------------------------------------
# The engine is the INSTALLED package (2.49): projects carry no scripts.
# ---------------------------------------------------------------------------


def _project_with_vendored_engine(root: Path) -> Path:
    """A workspace as a pre-2.49 release left it: content plus engine copies."""
    ws = root / "ws"
    (ws / "00_shared").mkdir(parents=True)
    (ws / "00_shared" / "title.tex").write_text("\\title{Mine}\n", encoding="utf-8")
    (ws / "01_manuscript" / "contents").mkdir(parents=True)
    (ws / "config").mkdir()
    (ws / "config" / "config_manuscript.yaml").write_text("x: 1\n", encoding="utf-8")
    (ws / "config" / "load_config.sh").write_text("# old\n", encoding="utf-8")
    (ws / "compile.sh").write_text("#!/bin/bash\n# old\n", encoding="utf-8")
    old = ws / "scripts" / "shell" / "modules" / "retired_module.sh"
    old.parent.mkdir(parents=True)
    old.write_text("# retired\n", encoding="utf-8")
    (ws / "scripts" / "python").mkdir()
    (ws / "scripts" / "python" / "merge_bibliographies.py").write_text("#\n")
    (ws / "scripts" / _SCRIPTS_SENTINEL).write_text("abc\n", encoding="utf-8")
    (ws / "scripts" / "my_own_helper.R").write_text("# author's\n", encoding="utf-8")
    (ws / "00_shared" / ".scitex-writer-vendored-version").write_text("2.40.0\n")
    return ws


def _with_engine_root_env(value: str, action):
    """Run ``action`` with ENGINE_ROOT_ENV set to ``value``; restore after."""
    saved = os.environ.get(ENGINE_ROOT_ENV)
    os.environ[ENGINE_ROOT_ENV] = value
    try:
        return action()
    finally:
        if saved is None:
            os.environ.pop(ENGINE_ROOT_ENV)
        else:
            os.environ[ENGINE_ROOT_ENV] = saved


def test_engine_root_in_a_source_checkout_is_the_repository():
    # Arrange
    expected = REPO_ROOT.resolve()
    # Act
    root = engine_root()
    # Assert
    assert root == expected


def test_engine_root_carries_every_engine_path():
    # Arrange
    root = engine_root()
    # Act
    missing = [str(rel) for rel in ENGINE_RELPATHS if not (root / rel).exists()]
    # Assert
    assert missing == []


@pytest.mark.parametrize("doc_type", DOC_TYPES)
def test_engine_script_is_inside_the_engine_not_a_project(doc_type: str):
    # Arrange
    expected = engine_root() / compile_script_relpath(doc_type)
    # Act
    script = engine_script(doc_type)
    # Assert
    assert script == expected and script.is_file()


def test_engine_script_rejects_an_unknown_doc_type():
    # Arrange
    bad = "bogus"
    # Act
    raised = pytest.raises(ValueError)
    # Assert
    with raised:
        engine_script(bad)


def test_engine_env_points_the_engine_at_the_workspace(tmp_path: Path):
    # Arrange
    ws = tmp_path / "ws"
    ws.mkdir()
    # Act
    env = engine_env(ws, base={})
    # Assert
    assert (
        env["SCITEX_WRITER_PROJECT_ROOT"],
        env["PROJECT_ROOT"],
        env[ENGINE_ROOT_ENV],
    ) == (str(ws.resolve()), str(ws.resolve()), str(engine_root()))


def test_engine_env_sends_logs_to_the_workspace_never_the_package(tmp_path: Path):
    # Arrange
    ws = tmp_path / "ws"
    ws.mkdir()
    # Act
    env = engine_env(ws, base={})
    # Assert
    assert (
        Path(env["SCITEX_WRITER_LOG_DIR"]) == ws.resolve() / LOG_RELPATH
        and (ws / LOG_RELPATH).is_dir()
    )


def test_engine_env_runs_python_steps_with_the_installed_interpreter(tmp_path: Path):
    """Not the first ``python3`` on PATH, which may lack writer's dependencies."""
    # Arrange
    import sys

    ws = tmp_path / "ws"
    ws.mkdir()
    # Act
    env = engine_env(ws, base={})
    # Assert
    assert env["SCITEX_WRITER_PYTHON"] == sys.executable


def test_engine_env_keeps_an_explicit_python(tmp_path: Path):
    # Arrange
    ws = tmp_path / "ws"
    ws.mkdir()
    # Act
    env = engine_env(ws, base={"SCITEX_WRITER_PYTHON": "/opt/py/bin/python"})
    # Assert
    assert env["SCITEX_WRITER_PYTHON"] == "/opt/py/bin/python"


def test_engine_root_env_override_names_another_engine(tmp_path: Path):
    # Arrange
    other = tmp_path / "engine"
    other.mkdir()
    # Act
    root = _with_engine_root_env(str(other), engine_root)
    # Assert
    assert root == other.resolve()


def test_engine_root_env_override_to_a_missing_dir_fails_loud(tmp_path: Path):
    # Arrange
    absent = str(tmp_path / "absent")

    def _resolve():
        try:
            engine_root()
        except EngineNotFoundError as exc:
            return str(exc)
        return None

    # Act
    message = _with_engine_root_env(absent, _resolve)
    # Assert
    assert message is not None and "not a directory" in message


def test_vendored_engine_paths_lists_the_copies(tmp_path: Path):
    # Arrange
    ws = _project_with_vendored_engine(tmp_path)
    # Act
    found = {p.relative_to(ws).as_posix() for p in vendored_engine_paths(ws)}
    # Assert
    assert found == {
        "compile.sh",
        "config/load_config.sh",
        "00_shared/.scitex-writer-vendored-version",
        "scripts/shell/modules/retired_module.sh",
        "scripts/python/merge_bibliographies.py",
        f"scripts/{_SCRIPTS_SENTINEL}",
    }


def test_prune_removes_the_engine_copies(tmp_path: Path):
    # Arrange
    ws = _project_with_vendored_engine(tmp_path)
    # Act
    prune_vendored_engine(ws)
    # Assert
    assert vendored_engine_paths(ws) == [] and not (ws / "scripts" / "shell").exists()


def test_prune_keeps_the_authors_files(tmp_path: Path):
    # Arrange
    ws = _project_with_vendored_engine(tmp_path)
    # Act
    prune_vendored_engine(ws)
    # Assert
    assert all(
        (ws / rel).is_file()
        for rel in (
            "00_shared/title.tex",
            "config/config_manuscript.yaml",
            "scripts/my_own_helper.R",
        )
    )


def test_prune_dry_run_changes_nothing(tmp_path: Path):
    # Arrange
    ws = _project_with_vendored_engine(tmp_path)
    before = sorted(p.as_posix() for p in ws.rglob("*"))
    # Act
    listed = prune_vendored_engine(ws, dry_run=True)
    # Assert
    assert listed and sorted(p.as_posix() for p in ws.rglob("*")) == before


def test_prune_refuses_the_engine_itself():
    # Arrange
    engine = engine_root()
    # Act
    raised = pytest.raises(ValueError, match="engine itself")
    # Assert
    with raised:
        prune_vendored_engine(engine, dry_run=True)


def test_prune_refuses_a_symlinked_workspace(tmp_path: Path):
    # Arrange
    real = _project_with_vendored_engine(tmp_path / "real")
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    # Act
    raised = pytest.raises(ValueError, match="symlink")
    # Assert
    with raised:
        prune_vendored_engine(link)


def test_prune_never_removes_through_a_symlinked_scripts_dir(tmp_path: Path):
    # Arrange
    ws = _project_with_vendored_engine(tmp_path / "proj")
    outside = tmp_path / "outside"
    (outside / "shell").mkdir(parents=True)
    victim = outside / "shell" / "precious.sh"
    victim.write_text("keep\n", encoding="utf-8")
    shutil.rmtree(ws / "scripts")
    (ws / "scripts").symlink_to(outside, target_is_directory=True)
    # Act
    prune_vendored_engine(ws)
    # Assert
    assert victim.is_file()


# ---------------------------------------------------------------------------
# the wheel must carry the engine: since 2.49 it is the only copy
# ---------------------------------------------------------------------------


def test_package_scripts_dir_resolves_in_a_source_checkout():
    # Arrange
    scripts = package_scripts_dir()
    # Act
    marker = (
        scripts / "shell" / "modules" / "check_dependancy_commands.sh"
        if scripts
        else None
    )
    # Assert
    assert marker is not None and marker.is_file()


def test_wheel_force_includes_the_engine():
    # Arrange: measured on the published 2.43.2 wheel — 0 files under
    # scitex_writer/scripts/. Since 2.49 the wheel IS the engine, so it must
    # carry compile.sh and load_config.sh as well as scripts/.
    pyproject = REPO_ROOT / "pyproject.toml"
    # Act
    with pyproject.open("rb") as handle:
        config = tomllib.load(handle)
    forced = config["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
    engine = {
        rel.as_posix(): f"scitex_writer/{rel.as_posix()}" for rel in ENGINE_RELPATHS
    }
    # Assert
    assert engine.items() <= forced.items()


def test_the_sdist_ships_the_vendored_scripts():
    # Arrange: `python -m build` builds the WHEEL FROM THE SDIST, so the
    # force-include above can only copy what the sdist still has. The published
    # 2.43.3 wheel shipped 4 files under scitex_writer/scripts/ instead of 122
    # for exactly this reason: `scripts/` was not in the sdist include list, and
    # the unanchored "README.md" pattern only matched its READMEs.
    pyproject = REPO_ROOT / "pyproject.toml"
    # Act
    with pyproject.open("rb") as handle:
        config = tomllib.load(handle)
    included = config["tool"]["hatch"]["build"]["targets"]["sdist"]["include"]
    # Assert
    assert {f"/{rel.as_posix()}" for rel in ENGINE_RELPATHS} <= set(included)


def test_the_sdist_does_not_ship_the_test_scripts_tree():
    # Arrange: `/scripts` is ANCHORED so the sdist does not drag tests/scripts/
    # along — hatchling matches an unanchored name at any depth, which is how
    # this repo once shipped a wheel without `WriterConfig`.
    pyproject = REPO_ROOT / "pyproject.toml"
    # Act
    with pyproject.open("rb") as handle:
        config = tomllib.load(handle)
    included = config["tool"]["hatch"]["build"]["targets"]["sdist"]["include"]
    # Assert
    assert "scripts" not in included and not any(
        entry.startswith("tests") for entry in included
    )


def test_the_release_build_gates_on_the_shipped_scripts():
    import ast
    import importlib.util

    # Arrange: use the actual release helper and its existing archive fixtures.
    script = REPO_ROOT / ".github" / "ci" / "build-in-sif.sh"
    controls_path = script.with_name("test_release_identity.py")
    spec = importlib.util.spec_from_file_location(
        "writer_release_fixtures", controls_path
    )
    controls = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(controls)
    helper = controls.RELEASE
    functions = {
        node.name: node
        for node in ast.parse(controls.HELPER.read_text(encoding="utf-8")).body
        if isinstance(node, ast.FunctionDef)
    }

    # Act
    body = script.read_text(encoding="utf-8")
    wheel = controls.wheel()
    sdist = controls.sdist()
    wheel_without_script = controls.wheel(
        files={controls.CONFIG: controls.CONFIG_BYTES}
    )
    sdist_without_script = controls.sdist(
        omit=("scripts/shell/modules/check_dependancy_commands.sh",)
    )

    proof = next(
        node
        for node in functions["main"].body
        if isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Name)
        and node.value.func.id == "artifact_proof"
    )
    write_proof = next(
        node
        for node in functions["main"].body
        if isinstance(node, ast.If)
        and isinstance(node.test, ast.Compare)
        and any(
            isinstance(value, ast.Constant) and value.value == "write-proof"
            for value in node.test.comparators
        )
    )
    artifact_calls = {
        node.func.id
        for node in ast.walk(functions["artifact_proof"])
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    def refusal(operation, archive):
        try:
            operation(archive, controls.VERSION)
        except ValueError as error:
            return str(error)
        return None

    observed = {
        "shell_fails_on_error": "set -euo pipefail" in body,
        "build_requires_proof": bool(
            re.search(
                r'^"\$PY" -I \.github/ci/release-identity\.py write-proof '
                r'--tag "\$RELEASE_TAG" --commit "\$RELEASE_COMMIT"$',
                body,
                re.MULTILINE,
            )
        ),
        "validates_before_writing_proof": proof.lineno < write_proof.lineno,
        "proof_validates_both_artifacts": {"wheel_identity", "sdist_identity"}.issubset(
            artifact_calls
        ),
        "valid_wheel": helper.wheel_identity(wheel, controls.VERSION)["members"] > 0,
        "valid_sdist": helper.sdist_identity(sdist, controls.VERSION)["members"] > 0,
        "wheel_missing_script": refusal(helper.wheel_identity, wheel_without_script),
        "sdist_missing_script": refusal(helper.sdist_identity, sdist_without_script),
    }

    # Assert: preserve every link in the gate and both real archive refusals.
    assert observed == {
        "shell_fails_on_error": True,
        "build_requires_proof": True,
        "validates_before_writing_proof": True,
        "proof_validates_both_artifacts": True,
        "valid_wheel": True,
        "valid_sdist": True,
        "wheel_missing_script": "wheel lost required public payload",
        "sdist_missing_script": "sdist lost required public payload",
    }


# ---------------------------------------------------------------------------
# containment predicate
# ---------------------------------------------------------------------------


def test_is_inside_accepts_a_child(tmp_path: Path):
    # Arrange
    child = tmp_path / "ws" / "scripts" / "shell"
    child.mkdir(parents=True)
    # Act
    result = is_inside(child, tmp_path / "ws")
    # Assert
    assert result is True


def test_is_inside_accepts_the_path_itself(tmp_path: Path):
    # Arrange
    # Act
    result = is_inside(tmp_path / "ws", tmp_path / "ws")
    # Assert
    assert result is True


def test_is_inside_rejects_a_sibling(tmp_path: Path):
    # Arrange
    (tmp_path / "victim").mkdir()
    # Act
    result = is_inside(tmp_path / "victim", tmp_path / "ws")
    # Assert
    assert result is False


def test_is_inside_resolves_a_link_before_deciding(tmp_path: Path):
    # Arrange: a link that LOOKS like a child and points elsewhere — the shape a
    # textual prefix check cannot see, and the reason this predicate resolves.
    outside = tmp_path / "outside"
    outside.mkdir()
    (tmp_path / "ws").mkdir()
    (tmp_path / "ws" / "escape").symlink_to(outside)
    # Act
    result = is_inside(tmp_path / "ws" / "escape", tmp_path / "ws")
    # Assert
    assert result is False


# ---------------------------------------------------------------------------
# the write boundary: descriptor-relative, no-follow, marker gated on success
# ---------------------------------------------------------------------------


def test_write_under_refuses_a_symlinked_component(tmp_path: Path):
    # Arrange: the boundary itself, with no pathname check in front of it — the
    # walk opens each component O_NOFOLLOW|O_DIRECTORY by dir_fd, so a link
    # cannot be traversed even when nothing looked beforehand.
    victim = tmp_path / "victim"
    victim.mkdir()
    ws = tmp_path / "ws" / "scripts"
    ws.mkdir(parents=True)
    (ws / "shell").symlink_to(victim)
    # Act
    landed = _write_under(ws, ("shell", "modules", "x.sh"), b"payload\n")
    # Assert
    assert (landed, list(victim.rglob("*"))) == (False, [])


def test_write_under_replaces_a_symlinked_file_without_following_it(tmp_path: Path):
    # Arrange: a link where the FILE belongs. os.rename replaces the entry, so
    # the link's TARGET must not be written.
    victim_file = tmp_path / "victim.sh"
    victim_file.write_bytes(b"victim bytes\n")
    ws = tmp_path / "ws" / "scripts"
    ws.mkdir(parents=True)
    (ws / "compile.sh").symlink_to(victim_file)
    # Act
    _write_under(ws, ("compile.sh",), b"package bytes\n")
    # Assert
    assert victim_file.read_bytes() == b"victim bytes\n"


def test_write_under_lands_the_payload(tmp_path: Path):
    # Arrange
    ws = tmp_path / "ws" / "scripts"
    ws.mkdir(parents=True)
    # Act
    landed = _write_under(ws, ("shell", "modules", "x.sh"), b"payload\n")
    # Assert
    assert (landed, (ws / "shell" / "modules" / "x.sh").read_bytes()) == (
        True,
        b"payload\n",
    )


# ---------------------------------------------------------------------------
# compile_script: deprecated alias kept for one release (hub imported it)
# ---------------------------------------------------------------------------


def test_compile_script_alias_still_names_the_vendored_location(tmp_path: Path):
    # Arrange
    expected = workspace_dir(tmp_path) / compile_script_relpath("manuscript")
    # Act
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        resolved = compile_script(tmp_path, "manuscript")
    # Assert
    assert resolved == expected


def test_compile_script_alias_warns_with_the_replacement_and_removal():
    # Arrange
    root = "/tmp/paper"
    # Act
    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        compile_script(root, "manuscript")
    # Assert
    assert [
        (w.category, "engine_script" in str(w.message), "2.51" in str(w.message))
        for w in record
    ] == [(DeprecationWarning, True, True)]


def test_compile_script_alias_rejects_an_unknown_doc_type():
    # Arrange
    bad = "bogus"
    # Act
    raised = pytest.raises(ValueError)
    # Assert
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        with raised:
            compile_script("/tmp/paper", bad)


# EOF
