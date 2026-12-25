#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_utils/test__latexmk.py

"""Tests for the ONE LaTeX compile backend behind the diff pipeline.

Real ``latexmk`` runs on real ``.tex`` sources under ``tmp_path``; a source with a
real LaTeX error really fails. No mocks.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from scitex_writer._utils import _latexmk

_GOOD = "\\documentclass{article}\n\\begin{document}\nHello.\n\\end{document}\n"
_BROKEN = "\\documentclass{article}\n\\begin{document}\n\\undefinedmacro\n"

needs_latexmk = pytest.mark.skipif(
    shutil.which("latexmk") is None, reason="latexmk not installed"
)


@pytest.fixture
def empty_path(tmp_path):
    """Point PATH at an EMPTY directory, so no binary resolves (real env seam)."""
    previous = os.environ.get("PATH", "")
    (tmp_path / "empty-bin").mkdir()
    os.environ["PATH"] = str(tmp_path / "empty-bin")
    try:
        yield os.environ["PATH"]
    finally:
        os.environ["PATH"] = previous


@needs_latexmk
class TestCompileTex:
    def test_valid_source_produces_pdf_in_output_dir(self, tmp_path):
        # Arrange
        tex = tmp_path / "doc.tex"
        tex.write_text(_GOOD, encoding="utf-8")
        # Act
        pdf = _latexmk.compile_tex(tex, tmp_path / "logs", project_root=tmp_path)
        # Assert
        assert pdf == tmp_path / "logs" / "doc.pdf"

    def test_pdf_is_written_and_non_empty(self, tmp_path):
        # Arrange
        tex = tmp_path / "doc.tex"
        tex.write_text(_GOOD, encoding="utf-8")
        # Act
        pdf = _latexmk.compile_tex(tex, tmp_path / "logs", project_root=tmp_path)
        # Assert
        assert pdf.stat().st_size > 0

    def test_nothing_is_written_beside_the_source(self, tmp_path):
        # Arrange
        tex = tmp_path / "doc.tex"
        tex.write_text(_GOOD, encoding="utf-8")
        # Act
        _latexmk.compile_tex(tex, tmp_path / "logs", project_root=tmp_path)
        # Assert
        assert not (tmp_path / "doc.pdf").exists()

    def test_broken_source_fails_loud(self, tmp_path):
        # Arrange
        tex = tmp_path / "doc.tex"
        tex.write_text(_BROKEN, encoding="utf-8")
        # Act
        # Assert
        with pytest.raises(_latexmk.LatexmkFailedError, match="latexmk exited"):
            _latexmk.compile_tex(tex, tmp_path / "logs", project_root=tmp_path)

    def test_absent_source_fails_loud(self, tmp_path):
        # Arrange
        tex = tmp_path / "absent.tex"
        # Act
        # Assert
        with pytest.raises(_latexmk.LatexmkFailedError, match="TeX source not found"):
            _latexmk.compile_tex(tex, tmp_path / "logs", project_root=tmp_path)


class TestFailLoud:
    def test_missing_latexmk_raises_install_hint(self, empty_path):
        # Arrange
        # (``empty_path`` points PATH at an empty dir for the duration.)
        # Act
        # Assert
        with pytest.raises(_latexmk.LatexmkUnavailableError, match="apt-get install"):
            _latexmk.require_latexmk()

    def test_default_timeout_is_the_shell_default(self):
        # Arrange
        expected = 120
        # Act
        actual = _latexmk.DEFAULT_TIMEOUT_SEC
        # Assert
        assert actual == expected


# --- Backend selection: the main document's native -> container order. -------


def _executable(bin_dir: Path, name: str) -> Path:
    """A real executable file named ``name`` in ``bin_dir``."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    path = bin_dir / name
    path.write_text("#!/bin/sh\nexit 0\n")
    path.chmod(0o755)
    return path


def _home_with_sif(tmp_path: Path) -> Path:
    home = tmp_path / "home"
    sif = home / ".scitex" / "writer" / "containers" / "texlive.sif"
    sif.parent.mkdir(parents=True)
    sif.write_bytes(b"not a real image")
    return home


class TestBackendSelection:
    def test_native_latexmk_wins_over_the_container(self, tmp_path):
        # Arrange
        bin_dir = tmp_path / "bin"
        native = _executable(bin_dir, "latexmk")
        _executable(bin_dir, "apptainer")
        env = {"PATH": str(bin_dir)}
        # Act
        argv = _latexmk.resolve_latexmk_command(
            tmp_path, environ=env, home=_home_with_sif(tmp_path)
        )
        # Assert
        assert argv == [str(native)]

    def test_container_runs_latexmk_when_native_is_absent(self, tmp_path):
        # Arrange
        bin_dir = tmp_path / "bin"
        runtime = _executable(bin_dir, "apptainer")
        home = _home_with_sif(tmp_path)
        sif = home / ".scitex" / "writer" / "containers" / "texlive.sif"
        # Act
        argv = _latexmk.resolve_latexmk_command(
            tmp_path, environ={"PATH": str(bin_dir)}, home=home
        )
        # Assert
        assert argv[:2] + argv[-2:] == [str(runtime), "exec", str(sif), "latexmk"]

    def test_singularity_is_the_second_runtime(self, tmp_path):
        # Arrange
        bin_dir = tmp_path / "bin"
        runtime = _executable(bin_dir, "singularity")
        # Act
        argv = _latexmk.resolve_latexmk_command(
            tmp_path, environ={"PATH": str(bin_dir)}, home=_home_with_sif(tmp_path)
        )
        # Assert
        assert argv[0] == str(runtime)

    def test_env_override_names_the_image(self, tmp_path):
        # Arrange
        bin_dir = tmp_path / "bin"
        _executable(bin_dir, "apptainer")
        sif = tmp_path / "pinned.sif"
        sif.write_bytes(b"image")
        env = {"PATH": str(bin_dir), _latexmk.TEXLIVE_SIF_ENV: str(sif)}
        # Act
        argv = _latexmk.resolve_latexmk_command(
            tmp_path, environ=env, home=tmp_path / "empty-home"
        )
        # Assert
        assert str(sif) in argv

    def test_container_binds_the_enclosing_git_work_tree(self, tmp_path):
        # Arrange
        repo = tmp_path / "repo"
        project = repo / ".scitex" / "writer"
        project.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        bin_dir = tmp_path / "bin"
        _executable(bin_dir, "apptainer")
        # Act
        argv = _latexmk.resolve_latexmk_command(
            project, environ={"PATH": str(bin_dir)}, home=_home_with_sif(tmp_path)
        )
        # Assert
        assert f"{repo.resolve()}:{repo.resolve()}" in argv

    def test_no_backend_names_the_container_fix(self, tmp_path):
        # Arrange
        env = {"PATH": str(tmp_path / "empty-bin")}
        # Act
        # Assert
        with pytest.raises(
            _latexmk.LatexmkUnavailableError, match="containers install texlive"
        ):
            _latexmk.resolve_latexmk_command(
                tmp_path, environ=env, home=tmp_path / "empty-home"
            )

    def test_runtime_without_an_image_is_not_a_backend(self, tmp_path):
        # Arrange
        bin_dir = tmp_path / "bin"
        _executable(bin_dir, "apptainer")
        # Act
        # Assert
        with pytest.raises(_latexmk.LatexmkUnavailableError, match="no texlive.sif"):
            _latexmk.resolve_latexmk_command(
                tmp_path, environ={"PATH": str(bin_dir)}, home=tmp_path / "empty-home"
            )


def _container_only_path(tmp_path: Path) -> str:
    """A PATH with git and a container runtime but NO native TeX."""
    bin_dir = tmp_path / "bin-container-only"
    bin_dir.mkdir()
    for name in ("git", *_latexmk.CONTAINER_RUNTIMES):
        found = shutil.which(name)
        if found:
            (bin_dir / name).symlink_to(found)
    return str(bin_dir)


needs_texlive_container = pytest.mark.skipif(
    _latexmk.texlive_sif() is None
    or not any(shutil.which(n) for n in _latexmk.CONTAINER_RUNTIMES),
    reason="needs apptainer/singularity and an installed texlive.sif",
)


@needs_texlive_container
class TestContainerCompile:
    def test_container_compiles_without_host_tex(self, tmp_path):
        # Arrange
        tex = tmp_path / "doc.tex"
        tex.write_text(_GOOD, encoding="utf-8")
        saved = os.environ["PATH"]
        os.environ["PATH"] = _container_only_path(tmp_path)
        # Act
        try:
            pdf = _latexmk.compile_tex(tex, tmp_path / "logs", project_root=tmp_path)
        finally:
            os.environ["PATH"] = saved
        # Assert
        assert pdf.is_file() and pdf.stat().st_size > 0

    def test_bibtex_reads_the_copy_the_merge_made(self, tmp_path):
        # Arrange
        entry = "@misc{K, title={%s}, author={Lee, Ann}, year=2020}\n"
        copy = tmp_path / "00_shared" / "made_by_compile"
        copy.mkdir(parents=True)
        (tmp_path / "refs.bib").write_text(entry % "Preprint")
        (copy / "refs.bib").write_text(entry % "Journal version")
        cite = r"\cite{K}\bibliographystyle{plain}\bibliography{refs}"
        tex = tmp_path / "doc.tex"
        tex.write_text(_GOOD.replace(r"\end{document}", cite + r"\end{document}"))
        # Act
        _latexmk.compile_tex(tex, tmp_path / "logs", project_root=tmp_path)
        # Assert
        assert "Journal version" in (tmp_path / "logs" / "doc.bbl").read_text()
