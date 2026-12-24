#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/integration/test_fresh_user_compile.py

"""A fresh user's first compile, end to end, from the installed scitex-writer.

What a new user does, through the installed ``scitex-writer`` CLI:
``create-project`` (default ``child`` git strategy, or ``none``), register one
claim at the project root with scitex-clew and cite it in the abstract,
``compile manuscript``. Checked on the PDF itself:

* ``child`` strategy: the "Provenance marks" box is drawn and its badge counts
  the one claim. Before the fix the workspace's own git repository made clew
  resolve the workspace as the project, ``clew@total`` was 0 and no box was
  drawn; only the ``parent`` strategy worked.
* ``none`` strategy: the compile succeeds outside any git repository. Before
  the fix it exited 128 with no message after "Engine Selection".

The template is the repository's own workspace tree, served from a local git
repository tagged like the installed release (no network, no benchmark data).
Needs TeX (``pdflatex`` on PATH or the writer's texlive SIF with apptainer),
``yq``, and a throwaway PostgreSQL store for the claim (``clew_store``).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
_TEMPLATE_DIRS = ("00_shared", "01_manuscript", "02_supplementary", "03_revision")
_TEMPLATE_FILES = (".gitignore", "README.md")
_GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
_GIT += ["-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]


def _tex_available() -> bool:
    if shutil.which("pdflatex"):
        return True
    sif = os.environ.get("STXW_TEXLIVE_APPTAINER_SIF") or str(
        Path.home() / ".scitex" / "writer" / "containers" / "texlive.sif"
    )
    return Path(sif).is_file() and shutil.which("apptainer") is not None


pytestmark = [
    pytest.mark.skipif(not _tex_available(), reason="no TeX (pdflatex or SIF)"),
    pytest.mark.skipif(shutil.which("yq") is None, reason="the engine needs yq"),
]


@pytest.fixture
def writer_cli() -> Path:
    cli = Path(sys.executable).parent / "scitex-writer"
    if not cli.exists():
        pytest.skip("no scitex-writer CLI beside this interpreter")
    return cli


@pytest.fixture
def local_template(tmp_path) -> Path:
    """The repository's workspace tree as a template tagged like the install."""
    from scitex_writer._project._create import default_template_ref

    repo = tmp_path / "template"
    repo.mkdir()
    for name in _TEMPLATE_DIRS + ("config",):
        shutil.copytree(_REPO / name, repo / name, symlinks=True)
    for name in _TEMPLATE_FILES:
        shutil.copy(_REPO / name, repo / name)
    run = {"cwd": repo, "check": True, "capture_output": True}
    subprocess.run(_GIT + ["init", "-q", "-b", "develop"], **run)
    subprocess.run(_GIT + ["add", "-A"], **run)
    subprocess.run(_GIT + ["commit", "-qm", "template"], **run)
    ref = default_template_ref()[0]
    if ref != "develop":
        subprocess.run(_GIT + ["tag", ref], **run)
    return repo


def _new_user_compile(tmp_path, writer_cli, template, strategy) -> tuple:
    """create-project, one claim at the project root, compile. -> (proc, pdf)."""
    import scitex_clew

    project = tmp_path / "work" / "proj"
    project.mkdir(parents=True)
    env = dict(os.environ)
    env["SCITEX_WRITER_TEMPLATE_URL"] = str(template)
    # The temp dir must not resolve into an enclosing repository.
    env["GIT_CEILING_DIRECTORIES"] = str(tmp_path)
    env.pop("SCITEX_SESSION_PROJECT_ROOT", None)
    env.pop("SCITEX_WRITER_CLEW_BIN", None)
    created = subprocess.run(
        [str(writer_cli), "create-project", str(project), "-y"]
        + ([] if strategy == "child" else ["--git-strategy", strategy]),
        env=env,
        capture_output=True,
        text=True,
    )
    assert created.returncode == 0, created.stderr[-2000:]
    (project / "results").mkdir()
    (project / "results" / "n.csv").write_text("n\n15\n")
    scitex_clew.add_claim(
        "paper.tex",
        "value",
        claim_value="15",
        source_file="results/n.csv",
        claim_id="n_patients",
        project_root=project,
    )
    # The box speaks of claims the text prints, so the abstract cites this one.
    contents = project / ".scitex" / "writer" / "01_manuscript" / "contents"
    (contents / "abstract.tex").write_text(
        "\\begin{abstract}\nWe analysed \\clewval{n_patients} patients.\n"
        "\\end{abstract}\n"
    )
    proc = subprocess.run(
        [str(writer_cli), "compile", "manuscript", "-p", str(project)],
        env=env,
        capture_output=True,
        text=True,
    )
    pdf = project / ".scitex" / "writer" / "01_manuscript" / "manuscript.pdf"
    return proc, pdf


def _page_one_text(pdf: Path) -> str:
    pypdf = pytest.importorskip("pypdf")
    return " ".join(pypdf.PdfReader(str(pdf)).pages[0].extract_text().split())


@pytest.mark.filterwarnings("ignore::RuntimeWarning")
def test_child_strategy_box_counts_the_project_claim(
    tmp_path, writer_cli, local_template, clew_store
):
    # Arrange
    proc, pdf = _new_user_compile(tmp_path, writer_cli, local_template, "child")
    # Act
    text = _page_one_text(pdf) if pdf.is_file() else proc.stdout[-3000:]
    # Assert
    assert "1 claim," in text


@pytest.mark.filterwarnings("ignore::RuntimeWarning")
def test_none_strategy_compiles_outside_git(
    tmp_path, writer_cli, local_template, clew_store
):
    # Arrange
    proc, pdf = _new_user_compile(tmp_path, writer_cli, local_template, "none")
    # Act
    outcome = (proc.returncode, pdf.is_file())
    # Assert
    assert outcome == (0, True), (proc.stdout + proc.stderr)[-3000:]


# EOF
