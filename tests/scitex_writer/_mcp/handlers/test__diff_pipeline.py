#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_mcp/handlers/test__diff_pipeline.py

r"""Tests for the pure-Python diff pipeline (port of process_diff.sh).

Real inputs throughout: a real git repository under ``tmp_path`` carrying two real
commits of a real compiled ``.tex``, the same config keys the shell read, real
``latexdiff`` and a real ``latexmk`` compile of the result. A diff PDF that does
not compile is not a diff PDF, so the end-to-end case really compiles one.

The "no previous version" case is the regression guard for the shell's worst
silent degradation: it diffed the file against ITSELF and shipped an unmarked PDF,
which a reviewer cannot tell apart from "nothing changed".
"""

import contextlib
import os
import shutil
import subprocess

import pytest

from scitex_writer._mcp.handlers import _diff_pipeline
from scitex_writer._utils import _latexmk

_CONFIG = (
    "paths:\n"
    '  doc_log_dir: "./01_manuscript/logs"\n'
    '  compiled_tex: "./01_manuscript/manuscript.tex"\n'
    '  compiled_pdf: "./01_manuscript/manuscript.pdf"\n'
    '  diff_tex: "./01_manuscript/manuscript_diff.tex"\n'
    '  diff_pdf: "./01_manuscript/manuscript_diff.pdf"\n'
    '  archive_dir: "./01_manuscript/archive"\n'
)

_V1 = "\\documentclass{article}\n\\begin{document}\nThe first draft.\n\\end{document}\n"
_V2 = (
    "\\documentclass{article}\n\\begin{document}\n"
    "The second, thoroughly revised draft.\n\\end{document}\n"
)

needs_tools = pytest.mark.skipif(
    shutil.which("latexdiff") is None or shutil.which("latexmk") is None,
    reason="latexdiff and latexmk are both required",
)


def _git_cmd(repo, *args):
    subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    )


def _commit(repo, message):
    _git_cmd(repo, "add", "-A")
    _git_cmd(repo, "commit", "-q", "-m", message)


def _seed_project(tmp_path, revisions=(_V1, _V2)):
    """A real git project whose compiled .tex has one commit per revision."""
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "config_manuscript.yaml").write_text(_CONFIG, encoding="utf-8")
    (tmp_path / "01_manuscript").mkdir()
    _git_cmd(tmp_path, "init", "-q")
    _git_cmd(tmp_path, "config", "user.email", "tester@example.com")
    _git_cmd(tmp_path, "config", "user.name", "Tester")
    for index, text in enumerate(revisions):
        (tmp_path / "01_manuscript" / "manuscript.tex").write_text(
            text, encoding="utf-8"
        )
        _commit(tmp_path, f"revision {index}")
    return tmp_path


class TestPipelineErrors:
    def test_invalid_doc_type_returns_actionable_error(self):
        # Arrange
        bad_doc_type = "poster"
        # Act
        result = _diff_pipeline.process(".", bad_doc_type)
        # Assert
        assert result["success"] is False and "poster" in result["error"]

    def test_missing_project_dir_returns_error_hint(self, tmp_path):
        # Arrange
        absent = tmp_path / "nope"
        # Act
        result = _diff_pipeline.process(str(absent), "manuscript")
        # Assert
        assert result["success"] is False and "not found" in result["error"]

    def test_missing_config_returns_error_hint(self, tmp_path):
        # Arrange
        (tmp_path / "01_manuscript").mkdir()
        # Act
        result = _diff_pipeline.process(str(tmp_path), "manuscript")
        # Assert
        assert result["success"] is False and "Config not found" in result["error"]

    def test_missing_compiled_tex_returns_compile_hint(self, tmp_path):
        # Arrange
        cfg = tmp_path / "config"
        cfg.mkdir()
        (cfg / "config_manuscript.yaml").write_text(_CONFIG, encoding="utf-8")
        (tmp_path / "01_manuscript").mkdir()
        # Act
        result = _diff_pipeline.process(str(tmp_path), "manuscript")
        # Assert
        assert "Compiled TeX not found" in result["error"]

    def test_no_diff_flag_skips_pipeline(self, tmp_path):
        # Arrange
        project = _seed_project(tmp_path)
        # Act
        result = _diff_pipeline.process(str(project), "manuscript", no_diff=True)
        # Assert
        assert result["skipped"] is True

    def test_escaping_config_path_is_refused(self, tmp_path):
        # Arrange
        project = tmp_path / "proj"
        (project / "config").mkdir(parents=True)
        (project / "config" / "config_manuscript.yaml").write_text(
            _CONFIG.replace('diff_pdf: "./01', 'diff_pdf: "../01'), encoding="utf-8"
        )
        (project / "01_manuscript").mkdir()
        # Act
        result = _diff_pipeline.process(str(project), "manuscript")
        # Assert
        assert "OUTSIDE the project root" in result["error"]


class TestResolveVersions:
    def test_single_commit_refuses_to_diff_against_itself(self, tmp_path):
        # Arrange
        project = _seed_project(tmp_path, revisions=(_V1,))
        # Act
        result = _diff_pipeline.process(str(project), "manuscript")
        # Assert
        assert "No PREVIOUS version" in result["error"]

    def test_unknown_diff_from_commit_is_an_error(self, tmp_path):
        # Arrange
        project = _seed_project(tmp_path)
        # Act
        result = _diff_pipeline.process(
            str(project), "manuscript", diff_from="no-such-commit"
        )
        # Assert
        assert "does not resolve to a commit" in result["error"]

    def test_non_git_project_is_an_error(self, tmp_path):
        # Arrange
        cfg = tmp_path / "config"
        cfg.mkdir()
        (cfg / "config_manuscript.yaml").write_text(_CONFIG, encoding="utf-8")
        (tmp_path / "01_manuscript").mkdir()
        (tmp_path / "01_manuscript" / "manuscript.tex").write_text(
            _V1, encoding="utf-8"
        )
        # Act
        result = _diff_pipeline.process(str(tmp_path), "manuscript")
        # Assert
        assert "not a git repository" in result["error"]

    def test_dirty_tree_marks_the_new_version_with_plus(self, tmp_path):
        # Arrange -- an edit to a TRACKED file; git (and so the shell) does not
        # count an untracked file as a change against HEAD.
        project = _seed_project(tmp_path)
        compiled = project / "01_manuscript" / "manuscript.tex"
        compiled.write_text(_V2 + "% uncommitted\n", encoding="utf-8")
        # Act
        _, _, new_label = _diff_pipeline.resolve_versions(project, compiled, None)
        # Assert
        assert new_label.endswith("+")

    def test_clean_tree_marks_the_new_version_without_plus(self, tmp_path):
        # Arrange
        project = _seed_project(tmp_path)
        compiled = project / "01_manuscript" / "manuscript.tex"
        # Act
        _, _, new_label = _diff_pipeline.resolve_versions(project, compiled, None)
        # Assert
        assert not new_label.endswith("+")


@needs_tools
class TestEndToEnd:
    @pytest.fixture
    def rendered(self, tmp_path):
        project = _seed_project(tmp_path)
        return project, _diff_pipeline.process(str(project), "manuscript")

    def test_two_committed_revisions_render_successfully(self, rendered):
        # Arrange
        _, result = rendered
        # Act
        success = result["success"]
        # Assert
        assert success is True, result.get("error")

    def test_diff_pdf_really_exists_on_disk(self, rendered):
        # Arrange
        project, result = rendered
        # Act
        pdf = project / "01_manuscript" / "manuscript_diff.pdf"
        # Assert
        assert pdf.is_file()

    def test_diff_pdf_is_non_empty(self, rendered):
        # Arrange
        _, result = rendered
        # Act
        size = result["pdf_bytes"]
        # Assert
        assert size > 0

    def test_diff_tex_carries_latexdiff_markup(self, rendered):
        # Arrange
        project, _ = rendered
        text = (project / "01_manuscript" / "manuscript_diff.tex").read_text(
            encoding="utf-8"
        )
        # Act
        marked = "\\DIFadd" in text and "\\DIFdel" in text
        # Assert
        assert marked is True

    def test_diff_tex_carries_the_signature_block(self, rendered):
        # Arrange
        project, _ = rendered
        text = (project / "01_manuscript" / "manuscript_diff.tex").read_text(
            encoding="utf-8"
        )
        # Act
        signed = "Diff Document Metadata" in text
        # Assert
        assert signed is True

    def test_result_names_both_compared_versions(self, rendered):
        # Arrange
        _, result = rendered
        # Act
        named = bool(result["from_hash"]) and bool(result["to_hash"])
        # Assert
        assert named is True

    def test_explicit_diff_from_head_is_accepted(self, tmp_path):
        # Arrange
        project = _seed_project(tmp_path)
        # Act
        result = _diff_pipeline.process(str(project), "manuscript", diff_from="HEAD~1")
        # Assert
        assert result["success"] is True, result.get("error")


# ---- a failed or impossible compile never deletes a tracked diff PDF -----

_OLD_PDF = b"%PDF-1.4 previous diff\n"
_OLD_DIFF_TEX = "previous diff tex\n"

needs_latexdiff = pytest.mark.skipif(
    shutil.which("latexdiff") is None, reason="latexdiff is required"
)


@contextlib.contextmanager
def _search_path(value):
    """Run the block with ``PATH`` set to ``value``; restore it afterwards."""
    saved = os.environ["PATH"]
    os.environ["PATH"] = value
    try:
        yield
    finally:
        os.environ["PATH"] = saved


def _with_previous_outputs(project, track_pdf):
    """Seed the outputs of an earlier diff run; optionally commit the PDF."""
    pdf = project / "01_manuscript" / "manuscript_diff.pdf"
    tex = project / "01_manuscript" / "manuscript_diff.tex"
    pdf.write_bytes(_OLD_PDF)
    tex.write_text(_OLD_DIFF_TEX, encoding="utf-8")
    if track_pdf:
        _git_cmd(project, "add", "-f", str(pdf))
        _git_cmd(project, "commit", "-q", "-m", "track the diff pdf")
    return pdf, tex


def _path_without_latexmk(tmp_path):
    """A PATH holding only git: latexmk (and latexdiff) are absent."""
    bin_dir = tmp_path / "bin_git_only"
    bin_dir.mkdir()
    (bin_dir / "git").symlink_to(shutil.which("git"))
    return str(bin_dir)


def _path_with_failing_latexmk(tmp_path):
    """The real PATH, shadowed by a real latexmk script that always fails."""
    bin_dir = tmp_path / "bin_failing_latexmk"
    bin_dir.mkdir()
    fake = bin_dir / "latexmk"
    fake.write_text("#!/bin/sh\necho 'latexmk: forced failure' >&2\nexit 12\n")
    fake.chmod(0o755)
    return f"{bin_dir}{os.pathsep}{os.environ['PATH']}"


class TestLatexmkMissing:
    @pytest.fixture
    def run(self, tmp_path):
        (tmp_path / "proj").mkdir()
        project = _seed_project(tmp_path / "proj")
        pdf, tex = _with_previous_outputs(project, track_pdf=True)
        with _search_path(_path_without_latexmk(tmp_path)):
            result = _diff_pipeline.process(str(project), "manuscript")
        return pdf, tex, result

    def test_missing_latexmk_returns_the_install_hint(self, run):
        # Arrange
        _, _, result = run
        # Act
        error = result.get("error", "")
        # Assert
        assert result["success"] is False and "latexmk not found" in error

    def test_missing_latexmk_keeps_the_previous_diff_pdf(self, run):
        # Arrange
        pdf, _, _ = run
        # Act
        content = pdf.read_bytes() if pdf.is_file() else None
        # Assert
        assert content == _OLD_PDF

    def test_missing_latexmk_leaves_the_diff_tex_untouched(self, run):
        # Arrange
        _, tex, _ = run
        # Act
        content = tex.read_text(encoding="utf-8")
        # Assert
        assert content == _OLD_DIFF_TEX


def _path_with_container_but_no_tex(tmp_path):
    """git, latexdiff and a container runtime -- but NO host latexmk/pdflatex.

    The host the main compile serves through the pinned TeX Live container. The
    diff used to refuse here with "latexmk not found" while the manuscript built.
    """
    bin_dir = tmp_path / "bin_container_only"
    bin_dir.mkdir()
    for name in ("git", "latexdiff", *_latexmk.CONTAINER_RUNTIMES):
        found = shutil.which(name)
        if found:
            (bin_dir / name).symlink_to(found)
    return str(bin_dir)


@pytest.mark.skipif(
    shutil.which("latexdiff") is None
    or _latexmk.texlive_sif() is None
    or not any(shutil.which(n) for n in _latexmk.CONTAINER_RUNTIMES),
    reason="needs latexdiff, apptainer/singularity and an installed texlive.sif",
)
class TestDiffInTexLiveContainer:
    @pytest.fixture
    def rendered(self, tmp_path):
        (tmp_path / "proj").mkdir()
        project = _seed_project(tmp_path / "proj")
        with _search_path(_path_with_container_but_no_tex(tmp_path)):
            result = _diff_pipeline.process(str(project), "manuscript")
        return project, result

    def test_diff_compiles_in_the_container_without_host_latexmk(self, rendered):
        # Arrange
        project, result = rendered
        # Act
        pdf = project / "01_manuscript" / "manuscript_diff.pdf"
        # Assert
        assert result["success"] is True and pdf.stat().st_size > 0, result


def _failed_compile(tmp_path, track_pdf):
    (tmp_path / "proj").mkdir()
    project = _seed_project(tmp_path / "proj")
    pdf, _ = _with_previous_outputs(project, track_pdf=track_pdf)
    with _search_path(_path_with_failing_latexmk(tmp_path)):
        result = _diff_pipeline.process(str(project), "manuscript")
    return pdf, result


@needs_latexdiff
class TestCompileFailure:
    def test_failed_compile_keeps_a_tracked_diff_pdf(self, tmp_path):
        # Arrange
        track_pdf = True
        # Act
        pdf, _ = _failed_compile(tmp_path, track_pdf)
        # Assert
        assert pdf.read_bytes() == _OLD_PDF

    def test_failed_compile_names_the_kept_pdf_as_stale(self, tmp_path):
        # Arrange
        track_pdf = True
        # Act
        _, result = _failed_compile(tmp_path, track_pdf)
        # Assert
        assert result["success"] is False and "STALE" in result["error"]

    def test_failed_compile_removes_an_untracked_diff_pdf(self, tmp_path):
        # Arrange
        track_pdf = False
        # Act
        pdf, _ = _failed_compile(tmp_path, track_pdf)
        # Assert
        assert not pdf.exists()


class TestDropStalePdf:
    def test_absent_pdf_needs_no_note(self, tmp_path):
        # Arrange
        project = _seed_project(tmp_path)
        # Act
        note = _diff_pipeline.drop_stale_pdf(project, project / "absent.pdf")
        # Assert
        assert note is None

    def test_tracked_pdf_is_kept_with_a_note(self, tmp_path):
        # Arrange
        project = _seed_project(tmp_path)
        pdf, _ = _with_previous_outputs(project, track_pdf=True)
        # Act
        note = _diff_pipeline.drop_stale_pdf(project, pdf)
        # Assert
        assert pdf.is_file() and "tracked by git" in note
