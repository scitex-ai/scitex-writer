#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: scripts/python/_engine_macros.py (+ its use by
# compile_tex_structure.py and tex_snippet2full.py)

r"""Every compile entry point defines the writer's own macros.

A project's ``00_shared/latex_styles`` is vendored from the template when the
project is created. One created before 2.51.15 has no ``\noclaim``, so the
hub's Compile button (the engine's ``compile.sh``) and its section preview
both stopped on "Undefined control sequence ... \noclaim{1-min}" in the
abstract. The engine now injects its definition when the project's styles
lack it. Real files and real TeX runs; no mocks.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[3]
_ENGINE = _REPO / "scripts" / "python"
_WORKSPACE_DIRS = ("00_shared", "01_manuscript", "config")
_NOCLAIM_INPUT = "\\input{./00_shared/latex_styles/noclaim}"
_SCLAIM_INPUT = "\\input{./00_shared/latex_styles/sclaim}"

ABSTRACT = (
    "%% -*- coding: utf-8 -*-\n"
    "\\begin{abstract}\n"
    "Sessions lasted \\noclaim{1-min} and the mean was \\clewval{n_patients}.\n"
    "\\sclaim{stale_conclusion}{n_patients}{Hence the stale project still "
    "compiles.}\n"
    "\\end{abstract}\n"
)
STALE_PREAMBLE = "\\documentclass{article}\n\\usepackage{xcolor}\n"
DOCUMENT = STALE_PREAMBLE + "\\begin{document}\n\\noclaim{x}\n\\end{document}\n"


@pytest.fixture
def engine_path():
    """The engine's script directory importable, as when its scripts run."""
    sys.path.insert(0, str(_ENGINE))
    yield _ENGINE
    sys.path.remove(str(_ENGINE))


@pytest.fixture
def stale_project(tmp_path):
    """A project vendored before \\noclaim and \\sclaim existed, its abstract using both."""
    root = tmp_path / "project"
    root.mkdir()
    for name in _WORKSPACE_DIRS:
        shutil.copytree(_REPO / name, root / name, symlinks=True)
    styles = root / "00_shared" / "latex_styles"
    (styles / "noclaim.tex").unlink()
    (styles / "sclaim.tex").unlink()
    formatting = styles / "formatting.tex"
    formatting.write_text(
        formatting.read_text(encoding="utf-8")
        .replace(_NOCLAIM_INPUT, "")
        .replace(_SCLAIM_INPUT, ""),
        encoding="utf-8",
    )
    (root / "01_manuscript" / "contents" / "abstract.tex").write_text(
        ABSTRACT, encoding="utf-8"
    )
    yield root


def test_a_stale_preamble_gets_the_noclaim_definition(engine_path):
    # Arrange
    from _engine_macros import inject_engine_macros

    # Act
    injected = inject_engine_macros(DOCUMENT)
    # Assert
    assert "\\DeclareRobustCommand{\\noclaim}" in injected.split("\\begin{document}")[0]


def test_a_stale_preamble_gets_the_sclaim_definition(engine_path):
    # Arrange
    from _engine_macros import inject_engine_macros

    # Act
    injected = inject_engine_macros(DOCUMENT)
    # Assert
    assert "\\DeclareRobustCommand{\\sclaim}" in injected.split("\\begin{document}")[0]


def test_a_preamble_defining_noclaim_is_left_unchanged(engine_path):
    # Arrange
    from _engine_macros import inject_engine_macros

    current = (
        "\\DeclareRobustCommand{\\noclaim}[1]{#1}\n"
        "\\DeclareRobustCommand{\\sclaim}[3]{#3}\n" + DOCUMENT
    )
    # Act
    injected = inject_engine_macros(current)
    # Assert
    assert injected == current


def test_a_commented_definition_does_not_count(engine_path):
    # Arrange
    from _engine_macros import defines

    preamble = "% \\DeclareRobustCommand{\\noclaim}[1]{#1}\n"
    # Act
    found = defines(preamble, "noclaim")
    # Assert
    assert found is False


def test_a_longer_macro_name_does_not_count(engine_path):
    # Arrange
    from _engine_macros import defines

    preamble = "\\newcommand{\\noclaimx}[1]{#1}\n"
    # Act
    found = defines(preamble, "noclaim")
    # Assert
    assert found is False


def test_a_document_without_a_body_is_left_unchanged(engine_path):
    # Arrange
    from _engine_macros import inject_engine_macros

    # Act
    injected = inject_engine_macros(STALE_PREAMBLE)
    # Assert
    assert injected == STALE_PREAMBLE


def test_the_engine_ships_the_definition(engine_path):
    # Arrange
    from _engine_macros import ENGINE_MACROS, engine_style_dir

    # Act
    missing = [f for _, f in ENGINE_MACROS if not (engine_style_dir() / f).is_file()]
    # Assert
    assert missing == []


@pytest.mark.parametrize(
    "filename", ["noclaim.tex", "sclaim.tex", "clew_presentation.tex"]
)
def test_the_engine_copy_is_the_template_file(engine_path, filename):
    # Arrange: the engine injects its copy; a project vendors the template's.
    from _engine_macros import engine_style_dir

    template = _REPO / "00_shared" / "latex_styles" / filename
    # Act
    engine = (engine_style_dir() / filename).read_bytes()
    # Assert
    assert engine == template.read_bytes()


def _has_tex() -> bool:
    if shutil.which("pdflatex"):
        return True
    sif = os.environ.get("STXW_TEXLIVE_APPTAINER_SIF") or str(
        Path.home() / ".scitex" / "writer" / "containers" / "texlive.sif"
    )
    return Path(sif).is_file() and shutil.which("apptainer") is not None


_REQUIRES_FULL_COMPILE = pytest.mark.skipif(
    not _has_tex() or shutil.which("yq") is None,
    reason="no TeX (pdflatex or SIF) or no yq",
)
_REQUIRES_LATEXMK = pytest.mark.skipif(
    shutil.which("latexmk") is None, reason="latexmk not available"
)


@pytest.fixture
def fully_compiled(stale_project):
    """The full compile the hub's Compile button runs (the engine's compile.sh)."""
    env = dict(os.environ)
    env["GIT_CEILING_DIRECTORIES"] = str(stale_project.parent)
    env["SCITEX_WRITER_PROJECT_ROOT"] = str(stale_project)
    env["SCITEX_WRITER_ENGINE_ROOT"] = str(_REPO)
    env["SCITEX_WRITER_PYTHON"] = sys.executable
    env["SCITEX_WRITER_CLAIMS_STORE"] = "unavailable"
    env["PATH"] = f"{Path(sys.executable).parent}{os.pathsep}{env.get('PATH', '')}"
    proc = subprocess.run(
        ["bash", str(_REPO / "compile.sh"), "manuscript", "--quiet"],
        cwd=stale_project,
        env=env,
        capture_output=True,
        text=True,
        timeout=1200,
    )
    yield {
        "proc": proc,
        "pdf": stale_project / "01_manuscript" / "manuscript.pdf",
    }


@_REQUIRES_FULL_COMPILE
def test_a_stale_project_full_compile_writes_its_pdf(fully_compiled):
    # Arrange
    pdf = fully_compiled["pdf"]
    # Act
    written = pdf.is_file()
    # Assert
    proc = fully_compiled["proc"]
    assert written, (proc.stdout + proc.stderr)[-3000:]


@_REQUIRES_FULL_COMPILE
def test_a_stale_project_full_compile_prints_the_noclaim_text(fully_compiled):
    # Arrange
    pymupdf = pytest.importorskip("pymupdf")
    pdf = fully_compiled["pdf"]
    # Act
    with pymupdf.open(str(pdf)) as doc:
        text = " ".join(" ".join(page.get_text().split()) for page in doc)
    # Assert
    assert "Sessions lasted 1-min" in text


@_REQUIRES_FULL_COMPILE
def test_a_stale_project_full_compile_prints_the_sclaim_sentence(fully_compiled):
    # Arrange
    pymupdf = pytest.importorskip("pymupdf")
    pdf = fully_compiled["pdf"]
    # Act
    with pymupdf.open(str(pdf)) as doc:
        text = " ".join(" ".join(page.get_text().split()) for page in doc)
    # Assert
    # letters only: where a line ends, and so whether "com-piles" is split around
    # a line number, depends on the TeX release
    letters = "".join(c for c in text if c.isalpha())
    assert "Hencethestaleprojectstillcompiles" in letters, text[:1500]


@pytest.fixture
def previewed(stale_project):
    """The section preview of the stale project's abstract."""
    from scitex_writer import compile as writer_compile

    result = writer_compile.content(
        ABSTRACT, project_dir=str(stale_project), name="stale_abstract", timeout=120
    )
    yield result
    if result.temp_dir is not None and Path(result.temp_dir).exists():
        shutil.rmtree(result.temp_dir)


@_REQUIRES_LATEXMK
def test_a_stale_project_section_preview_compiles(previewed):
    # Arrange
    result = previewed
    # Act
    outcome = (result.success, result.exit_code)
    # Assert
    assert outcome == (True, 0), (result.stdout + result.stderr)[-3000:]


# EOF
