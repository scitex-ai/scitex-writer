#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test_vclaim_template_compile.py

r"""``\vclaim`` compiles wherever an author writes it, in the real template.

A real compile, no mocks: a project is copied from this repository's own
template (``00_shared/`` + ``01_manuscript/``), claims are registered in the
real scitex-clew store, ``claims_rendered.tex`` is produced by the real render
step, the manuscript is flattened by the real flattener and typeset by a real
``pdflatex`` (two passes, so the ``.aux``/``.out`` written by the first pass are
read back by the second, as latexmk does).

``\vclaim`` is placed where manuscripts put headline numbers:

(a) in the abstract (``\begin{abstract}\pdfbookmark...``), in running text, in
    parentheses and next to inline math (``$\times$\,\vclaim{..}``);
(b) in moving arguments: a section title (written to the ``.aux``/``.toc`` and
    turned into a PDF bookmark string) and a table caption;
(c) inside inline math.

Each test asserts that a PDF is produced and that every claim VALUE appears in
its text, with no ``[claim:..]`` placeholder.

Skipped when pdflatex or pdftotext is unavailable (as the other compile tests).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scitex_writer._mcp.handlers._claim import add_claim

_REPO_ROOT = Path(__file__).resolve().parents[3]
_FLATTEN = _REPO_ROOT / "scripts/python/compile_tex_structure.py"
_RENDER = _REPO_ROOT / "scripts/python/render_claims.py"

pytestmark = [
    pytest.mark.usefixtures("clew_store"),
    pytest.mark.skipif(
        shutil.which("pdflatex") is None, reason="pdflatex not available"
    ),
    pytest.mark.skipif(
        shutil.which("pdftotext") is None, reason="pdftotext not available"
    ),
]

#: Registered claims and the text each one must render to in the PDF.
CLAIMS = {"acc_mean": (0.937, "0.937"), "n_runs": (42, "42"), "gain": (3.5, "3.5")}

#: What the render subprocess needs (the claim store), and nothing else.
_RENDER_ENV_KEYS = ("PATH", "HOME", "SCITEX_STORE_DSN", "PGUSER", "PGPASSFILE")

ABSTRACT = r"""%% -*- coding: utf-8 -*-
\begin{abstract}
  \pdfbookmark[1]{Abstract}{abstract}
Accuracy reached \vclaim{acc_mean} over \vclaim{n_runs} runs (\vclaim{n_runs}
independent seeds), a $\times$\,\vclaim{gain} gain that stayed within
$\leq$\,\vclaim{gain}\,\% of the target.
\end{abstract}
"""

INTRODUCTION = r"""%% -*- coding: utf-8 -*-
\section{Accuracy reached \vclaim{acc_mean}}
Intro text.
"""

RESULTS = r"""%% -*- coding: utf-8 -*-
\section{Results}
\begin{table}[h]
\caption{Runs: \vclaim{n_runs} in total.}
\label{tab:runs}
\centering
\begin{tabular}{c}x\end{tabular}
\end{table}
"""

METHODS = r"""%% -*- coding: utf-8 -*-
\section{Methods}
We used $n = \vclaim{n_runs}$ runs and a ratio of $r=\vclaim{gain}$.
"""


def _project(tmp_path: Path) -> Path:
    """A project copied from the repository's own template."""
    project = tmp_path / "paper"
    for part in ("00_shared", "01_manuscript"):
        shutil.copytree(
            _REPO_ROOT / part,
            project / part,
            symlinks=True,
            ignore=shutil.ignore_patterns("*.pdf", "logs", "archive"),
        )
    # No figure pipeline runs here, so the template's example figures have no
    # JPGs; an empty figure list keeps the log free of unrelated errors.
    figures = project / "01_manuscript/contents/figures/compiled/FINAL.tex"
    figures.write_text("%% no figures\n", encoding="utf-8")
    return project


def _register_and_render(project: Path) -> None:
    for claim_id, (value, _) in CLAIMS.items():
        result = add_claim(str(project), claim_id, "value", {"value": value})
        assert result["success"], result
    subprocess.run(
        [sys.executable, str(_RENDER), str(project)],
        capture_output=True,
        text=True,
        check=True,
        env={k: os.environ[k] for k in _RENDER_ENV_KEYS if k in os.environ},
    )


def _write(project: Path, name: str, text: str) -> None:
    (project / "01_manuscript" / "contents" / name).write_text(text, encoding="utf-8")


def _compile(project: Path) -> tuple[Path, str]:
    """Flatten + two pdflatex passes from the project root; (pdf, log text)."""
    subprocess.run(
        [
            sys.executable,
            str(_FLATTEN),
            "01_manuscript/base.tex",
            "01_manuscript/manuscript.tex",
            "--quiet",
        ],
        cwd=str(project),
        capture_output=True,
        text=True,
        check=True,
    )
    env = {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(project)}
    for _ in range(2):
        subprocess.run(
            [
                "pdflatex",
                "-interaction=nonstopmode",
                "-output-directory=01_manuscript",
                "01_manuscript/manuscript.tex",
            ],
            cwd=str(project),
            capture_output=True,
            text=True,
            env=env,
        )
    log = project / "01_manuscript" / "manuscript.log"
    log_text = (
        log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    )
    return project / "01_manuscript" / "manuscript.pdf", log_text


def _pdf_text(pdf: Path) -> str:
    return subprocess.run(
        ["pdftotext", "-layout", str(pdf), "-"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def _tex_errors(log_text: str) -> list[str]:
    return [line for line in log_text.splitlines() if line.startswith("! ")]


#: Generated 00_shared/ includes that packages.tex loads.
_GENERATED_INCLUDES = (
    "../../00_shared/claims_rendered.tex",
    "../../00_shared/scitex_writer_version.tex",
)


def _use_legacy_guards(project: Path) -> None:
    r"""Rewrite packages.tex to the shape vendored before 2026-08-18.

    Projects created then still carry it: each generated include wrapped in
    ``\IfFileExists{F}{%\n  \input{F}%\n}{}``. The flattener used to inline F
    INSIDE that argument, so claims_rendered.tex was tokenized before its own
    ``\makeatletter`` ran ("Illegal parameter number", then every ``\vclaim``
    failing with "Use of \v doesn't match its definition").
    """
    packages = project / "00_shared/latex_styles/packages.tex"
    text = packages.read_text(encoding="utf-8")
    for include in _GENERATED_INCLUDES:
        plain = "\\input{" + include + "}"
        assert plain in text, include
        guarded = (
            "\\IfFileExists{" + include + "}{%\n  \\input{" + include + "}%\n}{}"
        )
        text = text.replace(plain, guarded)
    packages.write_text(text, encoding="utf-8")


@pytest.fixture(params=["current-template", "legacy-guarded-includes"])
def compiled(request, tmp_path: Path) -> tuple[Path, str]:
    project = _project(tmp_path)
    if request.param == "legacy-guarded-includes":
        _use_legacy_guards(project)
    _register_and_render(project)
    _write(project, "abstract.tex", ABSTRACT)
    _write(project, "introduction.tex", INTRODUCTION)
    _write(project, "results.tex", RESULTS)
    _write(project, "methods.tex", METHODS)
    return _compile(project)


def test_vclaim_in_abstract_title_caption_and_math_produces_a_pdf(compiled):
    # Arrange
    pdf, log_text = compiled
    # Act
    produced = pdf.is_file()
    # Assert
    assert produced, "no PDF; TeX errors:\n" + "\n".join(_tex_errors(log_text)[:20])


def test_vclaim_compile_raises_no_tex_error(compiled):
    # Arrange
    _, log_text = compiled
    # Act
    errors = _tex_errors(log_text)
    # Assert
    assert errors == []


def test_vclaim_values_appear_in_the_abstract_text(compiled):
    # Arrange
    pdf, _ = compiled
    # Act
    text = _pdf_text(pdf)
    abstract = text[text.index("Abstract") :]
    # Assert
    assert "Accuracy reached 0.937 over 42 runs (42" in " ".join(abstract.split())


def test_vclaim_values_appear_in_title_caption_and_math(compiled):
    # Arrange
    pdf, _ = compiled
    # Act
    flat = " ".join(_pdf_text(pdf).split())
    # Assert
    assert all(
        needle in flat
        for needle in (
            "Accuracy reached 0.937",
            "Runs: 42 in total",
            "n = 42",
            "r = 3.5",
        )
    ), flat[:3000]


def test_vclaim_leaves_no_unresolved_placeholder(compiled):
    # Arrange
    pdf, _ = compiled
    # Act
    text = _pdf_text(pdf)
    # Assert
    assert "[claim:" not in text


if __name__ == "__main__":
    sys.exit(pytest.main([os.path.abspath(__file__)]))

# EOF
