#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: scripts/python/_project_preamble.py (+ tex_snippet2full.py
# --project-root)

r"""A section preview compiles in its document's own preamble.

The hub's single-section preview wrapped a section in a bare article
preamble, so an abstract using ``\noclaim{1-min}`` stopped LaTeX with
"Undefined control sequence": the writer's macros live in the project's
``00_shared/latex_styles``, which only the full compile loaded. The preview
now uses the preamble a full compile uses (``<doc>/base.tex`` before
``\begin{document}``, inputs inlined). Real files and a real TeX run; no mocks.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[3]
_ENGINE = _REPO / "scripts" / "python"
_WORKSPACE_DIRS = ("00_shared", "01_manuscript", "config")

ABSTRACT = (
    "\\begin{abstract}\n"
    "Sessions lasted \\noclaim{1-min} and the mean was \\clewval{n_patients}.\n"
    "\\end{abstract}\n"
)


@pytest.fixture
def engine_path():
    """The engine's script directory importable, as when its scripts run."""
    sys.path.insert(0, str(_ENGINE))
    yield _ENGINE
    sys.path.remove(str(_ENGINE))


@pytest.fixture
def project(tmp_path):
    """A writer project: the repository's own workspace tree, copied."""
    root = tmp_path / "project"
    root.mkdir()
    for name in _WORKSPACE_DIRS:
        shutil.copytree(_REPO / name, root / name, symlinks=True)
    yield root


def _build(tmp_path: Path, body: str, *extra: str) -> str:
    body_file = tmp_path / "body.tex"
    body_file.write_text(body, encoding="utf-8")
    output = tmp_path / "out.tex"
    subprocess.run(
        [
            sys.executable,
            str(_ENGINE / "tex_snippet2full.py"),
            "--body-file",
            str(body_file),
            "--output",
            str(output),
            *extra,
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return output.read_text(encoding="utf-8")


def test_project_preamble_defines_noclaim(engine_path, project):
    # Arrange
    from _project_preamble import project_preamble

    # Act
    preamble = project_preamble(project, "01_manuscript")
    # Assert
    assert "\\DeclareRobustCommand{\\noclaim}" in preamble


def test_project_preamble_defines_clewval(engine_path, project):
    # Arrange
    from _project_preamble import project_preamble

    # Act
    preamble = project_preamble(project, "01_manuscript")
    # Assert
    assert "\\NewDocumentCommand \\clewval" in preamble


def test_project_preamble_stops_before_the_document_body(engine_path, project):
    # Arrange
    from _project_preamble import project_preamble

    # Act
    preamble = project_preamble(project, "01_manuscript")
    # Assert
    assert "\\begin{frontmatter}" not in preamble


def test_project_preamble_inlines_every_input(engine_path, project):
    # Arrange
    from _project_preamble import project_preamble

    # Act
    preamble = project_preamble(project, "01_manuscript")
    # Assert
    assert "\\input{./" not in preamble


def test_project_preamble_reads_without_changing_working_directory(
    engine_path, project
):
    # Arrange
    from _project_preamble import project_preamble

    original = Path.cwd()
    observed = set()

    def read_text(path, *, errors="strict"):
        observed.add(Path.cwd())
        return path.read_text(encoding="utf-8", errors=errors)

    # Act
    project_preamble(project, read_text=read_text)

    # Assert
    assert observed == {original}


def test_a_document_without_base_tex_is_unavailable(engine_path, tmp_path):
    # Arrange
    from _project_preamble import PreambleUnavailable, project_preamble

    (tmp_path / "01_manuscript").mkdir()
    # Act
    outcome = _refusal(project_preamble, PreambleUnavailable, tmp_path)
    # Assert
    assert "base.tex" in outcome


def test_an_unknown_document_is_unavailable(engine_path, project):
    # Arrange
    from _project_preamble import PreambleUnavailable, project_preamble

    # Act
    outcome = _refusal(project_preamble, PreambleUnavailable, project, "../x")
    # Assert
    assert "not a writer document" in outcome


def _refusal(call, error, *args) -> str:
    """The message ``call(*args)`` raises ``error`` with ("" when it does not)."""
    try:
        call(*args)
    except error as exc:
        return str(exc)
    return ""


def test_builder_uses_the_project_preamble(tmp_path, project):
    # Arrange
    extra = ("--project-root", str(project), "--document", "01_manuscript")
    # Act
    document = _build(tmp_path, ABSTRACT, *extra)
    # Assert
    assert "\\NewDocumentCommand \\clewval" in document


def test_builder_falls_back_without_a_project_preamble(tmp_path):
    # Arrange
    empty = tmp_path / "empty-project"
    empty.mkdir()
    # Act
    document = _build(tmp_path, ABSTRACT, "--project-root", str(empty))
    # Assert
    assert document.startswith("\\documentclass[11pt]{article}")


def test_builder_wraps_a_front_matter_section_in_frontmatter(tmp_path, project):
    # Arrange
    extra = ("--project-root", str(project))
    # Act
    document = _build(tmp_path, ABSTRACT, *extra)
    # Assert
    assert "\\stxwPreviewFrontOpen\n\\begin{abstract}" in document


def test_builder_leaves_a_body_section_unwrapped(engine_path):
    # Arrange
    from tex_snippet2full import in_frontmatter

    body = "\\section{Methods}\nText \\noclaim{x}.\n"
    # Act
    wrapped = in_frontmatter(body)
    # Assert
    assert wrapped == body


def _has_latexmk() -> bool:
    if shutil.which("latexmk") is None:
        return False
    try:
        proc = subprocess.run(
            ["kpsewhich", "elsarticle.cls"], capture_output=True, text=True, timeout=60
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return proc.returncode == 0 and bool(proc.stdout.strip())


@pytest.fixture
def previewed_abstract(project):
    """Preview the abstract through the package API the hub calls."""
    from scitex_writer import compile as writer_compile

    result = writer_compile.content(
        ABSTRACT, project_dir=str(project), name="abstract_macros", timeout=120
    )
    yield result
    if result.temp_dir is not None and Path(result.temp_dir).exists():
        shutil.rmtree(result.temp_dir)


@pytest.mark.skipif(not _has_latexmk(), reason="latexmk / elsarticle not available")
def test_an_abstract_with_writer_macros_previews(previewed_abstract):
    # Arrange
    result = previewed_abstract
    # Act
    outcome = (result.success, result.exit_code)
    # Assert
    assert outcome == (True, 0), (result.stdout + result.stderr)[-3000:]


@pytest.mark.skipif(not _has_latexmk(), reason="latexmk / elsarticle not available")
def test_the_previewed_abstract_shows_the_noclaim_text(previewed_abstract):
    # Arrange
    pymupdf = pytest.importorskip("pymupdf")
    pdf = previewed_abstract.output_pdf
    # Act
    with pymupdf.open(str(pdf)) as doc:
        text = " ".join(" ".join(page.get_text().split()) for page in doc)
    # Assert
    assert "Sessions lasted 1-min" in text


# EOF
