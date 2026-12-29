"""render_claims.py pre-compile step regenerates claims_rendered.tex from claims.json."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

# Claims are stored in scitex-clew (the one claim store): every test here
# needs the real store, on a throwaway schema.
pytestmark = pytest.mark.usefixtures("clew_store")


_SCRIPT = Path(__file__).resolve().parents[3] / "scripts/python/render_claims.py"


def _make_project(tmp_path, claims=None):
    shared = tmp_path / "00_shared"
    shared.mkdir(parents=True)
    if claims is not None:
        (shared / "claims.json").write_text(
            json.dumps({"_derived_from": "scitex-clew", "claims": claims}),
            encoding="utf-8",
        )
    return tmp_path


def _run(project_dir):
    return subprocess.run(
        [sys.executable, str(_SCRIPT), str(project_dir)],
        capture_output=True,
        text=True,
    )


def test_noop_when_no_claims_json(tmp_path):
    # Arrange
    project = _make_project(tmp_path, claims=None)
    # Act
    result = _run(project)
    # Assert
    assert (
        result.returncode == 0
        and not (project / "00_shared/claims_rendered.tex").exists()
    )


def test_renders_when_claims_json_present(tmp_path):
    # Arrange
    project = _make_project(
        tmp_path,
        claims={"foo": {"type": "value", "value": {"value": 42, "unit": "ms"}}},
    )
    # Act
    _run(project)
    # Assert
    assert "\\vclaim" in (project / "00_shared/claims_rendered.tex").read_text(
        encoding="utf-8"
    )


def test_regenerates_stale_file(tmp_path):
    # Arrange
    project = _make_project(
        tmp_path, claims={"foo": {"type": "value", "value": {"value": 1}}}
    )
    stale = project / "00_shared/claims_rendered.tex"
    stale.write_text("%% STALE CLEW PROTOTYPE BLOCK\n", encoding="utf-8")
    # Act
    _run(project)
    # Assert
    assert "STALE CLEW PROTOTYPE" not in stale.read_text(encoding="utf-8")


def _rendered_tex(tmp_path):
    """Generate claims_rendered.tex for a single value claim and return its text."""
    project = _make_project(
        tmp_path, claims={"foo": {"type": "value", "value": {"value": 1}}}
    )
    _run(project)
    return (project / "00_shared/claims_rendered.tex").read_text(encoding="utf-8")


def test_vclaim_defines_clew_color_helper(tmp_path):
    # Arrange
    project = tmp_path
    # Act
    tex = _rendered_tex(project)
    # Assert
    assert "\\v@claim@maybecolor" in tex


def test_vclaim_looks_up_clew_hex_by_id(tmp_path):
    # Arrange
    project = tmp_path
    # Act
    tex = _rendered_tex(project)
    # Assert
    assert "clew@hex@#1" in tex


def test_vclaim_reuses_clew_decorate_for_coloring(tmp_path):
    # Arrange
    project = tmp_path
    # Act
    tex = _rendered_tex(project)
    # Assert
    assert "\\clewDecorate{\\mbox{#2}}" in tex


def test_vclaim_guards_on_markers_toggle(tmp_path):
    # Arrange
    project = tmp_path
    # Act
    tex = _rendered_tex(project)
    # Assert
    assert "\\ifclewpresmarkers" in tex


def test_vclaim_plain_fallback_when_no_clew_hex(tmp_path):
    # Arrange: the \@ifundefined false-guard passes the plain value (#2)
    # through when no clew@hex@<id> is registered (claim not in the clew feed).
    project = tmp_path
    # Act
    tex = _rendered_tex(project)
    # Assert
    assert "\\@ifundefined{clew@hex@#1}{#2}" in tex


def test_macro_parameters_are_single_hash_for_top_level_input(tmp_path):
    # Arrange: packages.tex \input's the file at top level, where a doubled
    # ## reaches the macro body as a literal parameter token.
    project = tmp_path
    # Act
    tex = _rendered_tex(project)
    # Assert
    assert "##" not in tex


def test_vclaim_resolves_the_typed_id_through_an_alias(tmp_path):
    # Arrange: macros are keyed by the sanitised id; \vclaim gets the raw one.
    project = tmp_path
    # Act
    tex = _rendered_tex(project)
    # Assert
    assert ("\\@namedef{v@claim@id@foo}{foo}" in tex, "v@claim@id@#2" in tex) == (
        True,
        True,
    )


def _run_with_env(project_dir, extra):
    import os

    env = {**os.environ, **extra}
    # A store this subprocess cannot reach: a pre-rendered file must not need it.
    env["SCITEX_STORE_DSN"] = "postgresql://writer_tests@127.0.0.1:1/unreachable"
    return subprocess.run(
        [sys.executable, str(_SCRIPT), str(project_dir)],
        capture_output=True,
        text=True,
        env=env,
    )


def test_skips_a_file_the_caller_prerendered_with_matching_hash(tmp_path):
    # Arrange: the compile rendered it from the host's store (unreachable here).
    import hashlib

    project = _make_project(tmp_path, claims={"x": {"type": "value", "value": 1}})
    rendered = project / "00_shared/claims_rendered.tex"
    rendered.write_text("% rendered by the caller\n", encoding="utf-8")
    digest = hashlib.sha256(rendered.read_bytes()).hexdigest()
    # Act
    result = _run_with_env(project, {"SCITEX_WRITER_CLAIMS_PRERENDERED_SHA256": digest})
    # Assert
    assert result.returncode == 0


def test_rerenders_when_the_prerendered_hash_does_not_match(tmp_path):
    # Arrange: a changed file is not the one the caller rendered -> fail closed.
    project = _make_project(tmp_path, claims={"x": {"type": "value", "value": 1}})
    (project / "00_shared/claims_rendered.tex").write_text("% edited\n")
    # Act
    result = _run_with_env(
        project, {"SCITEX_WRITER_CLAIMS_PRERENDERED_SHA256": "0" * 64}
    )
    # Assert
    assert result.returncode != 0
