#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/integration/test_shell_compile_version_stamp.py

"""``make compile`` stamps the PDF with the writer version that built it.

``make compile`` runs the shell engine (``compile.sh`` -> ``compile_*.sh``)
directly. It never rewrote ``00_shared/scitex_writer_version.tex`` -- only the
Python/CLI/MCP path did -- so a PDF built by 2.51.18 said "v2.51.15" (whatever
last ran ``update-project``) and the project's engine-drift check failed.

This compiles the repository's own workspace tree through the shell engine,
exactly as the Makefile's ``ENGINE`` line does, starting from a stale stamp,
and reads the stamp file and the PDF's Creator field back. Real pdflatex (or
the writer's texlive SIF), real files, no mocks.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scitex_writer._mcp.handlers._version_truth import (
    VERSION_STAMP_FILE,
    stamp_version,
)

_REPO = Path(__file__).resolve().parents[2]
_WORKSPACE_DIRS = ("00_shared", "01_manuscript", "config")
_STALE = "0.0.1"


def _tex_available() -> bool:
    if shutil.which("pdflatex"):
        return True
    sif = os.environ.get("STXW_TEXLIVE_APPTAINER_SIF") or str(
        Path.home() / ".scitex" / "writer" / "containers" / "texlive.sif"
    )
    return Path(sif).is_file() and shutil.which("apptainer") is not None


pymupdf = pytest.importorskip("pymupdf")

pytestmark = [
    pytest.mark.skipif(not _tex_available(), reason="no TeX (pdflatex or SIF)"),
    pytest.mark.skipif(shutil.which("yq") is None, reason="the engine needs yq"),
]


@pytest.fixture(scope="module")
def shell_compiled(tmp_path_factory) -> dict:
    """Compile a stale-stamped workspace via ``compile.sh`` (the make path)."""
    root = tmp_path_factory.mktemp("shell_stamp")
    project = root / "proj"
    project.mkdir()
    for name in _WORKSPACE_DIRS:
        shutil.copytree(_REPO / name, project / name, symlinks=True)
    (project / VERSION_STAMP_FILE).write_text(
        f"\\def\\ScitexWriterVersion{{{_STALE}}}\n"
        f"\\hypersetup{{pdfcreator={{SciTeX Writer v{_STALE}}}}}\n",
        encoding="utf-8",
    )
    env = dict(os.environ)
    env["GIT_CEILING_DIRECTORIES"] = str(root)
    env["SCITEX_WRITER_PROJECT_ROOT"] = str(project)
    env["SCITEX_WRITER_ENGINE_ROOT"] = str(_REPO)
    env["SCITEX_WRITER_PYTHON"] = sys.executable
    # The stamp needs no claim store; the suite points the store at a dead DSN.
    env["SCITEX_WRITER_CLAIMS_STORE"] = "unavailable"
    env["PATH"] = f"{Path(sys.executable).parent}{os.pathsep}{env.get('PATH', '')}"
    proc = subprocess.run(
        ["bash", str(_REPO / "compile.sh"), "manuscript", "--quiet"],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        timeout=1200,
    )
    pdf = project / "01_manuscript" / "manuscript.pdf"
    if not pdf.is_file():
        pytest.fail(
            f"shell compile wrote no PDF:\n{(proc.stdout + proc.stderr)[-3000:]}"
        )
    return {"project": project, "pdf": pdf}


def test_shell_compile_rewrites_the_stamp_file(shell_compiled):
    # Arrange
    stamp = shell_compiled["project"] / VERSION_STAMP_FILE
    # Act
    text = stamp.read_text(encoding="utf-8")
    # Assert
    assert f"\\def\\ScitexWriterVersion{{{stamp_version()}}}" in text


def test_shell_compile_pdf_creator_names_the_installed_version(shell_compiled):
    # Arrange
    pdf = shell_compiled["pdf"]
    # Act
    with pymupdf.open(str(pdf)) as doc:
        creator = doc.metadata["creator"]
    # Assert
    assert creator.startswith(f"SciTeX Writer v{stamp_version()}")


def test_shell_compile_pdf_creator_drops_the_stale_version(shell_compiled):
    # Arrange
    pdf = shell_compiled["pdf"]
    # Act
    with pymupdf.open(str(pdf)) as doc:
        creator = doc.metadata["creator"]
    # Assert
    assert _STALE not in creator


# EOF
