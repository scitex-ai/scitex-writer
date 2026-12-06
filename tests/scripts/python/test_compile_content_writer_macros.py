#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test_compile_content_writer_macros.py

"""A section preview understands the writer's own macros.

A section is written against the full manuscript's preamble. Previewing it
alone used to wrap it in a bare article preamble, so the first ``\\vclaim`` in
a section stopped LaTeX with "Undefined control sequence" (latexmk exit 12),
which the editor showed as a failed compile the moment a project opened.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SECTION_WITH_CLAIM = (
    "\\begin{abstract}\n"
    "The response rose from \\vclaim{response_min} to \\vclaim[plain]{response_max}.\n"
    "\\end{abstract}\n"
)

# The shape the writer's claim renderer emits: \vclaim resolves an id.
PROJECT_CLAIM_MACROS = (
    "\\makeatletter\n"
    "\\DeclareRobustCommand{\\vclaim}[2][nature]{RENDERED-#2}\n"
    "\\makeatother\n"
)


def _builder() -> Path:
    for parent in Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").is_file():
            return parent / "scripts" / "python" / "tex_snippet2full.py"
    raise RuntimeError("pyproject.toml not found above the test")


def _build(tmp_path: Path, body: str, *extra: str) -> str:
    body_file = tmp_path / "body.tex"
    body_file.write_text(body, encoding="utf-8")
    output = tmp_path / "out.tex"
    subprocess.run(
        [
            sys.executable,
            str(_builder()),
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


def _preamble(document: str) -> str:
    return document[: document.index("\\begin{document}")]


@pytest.mark.parametrize("macro", ["\\vclaim", "\\readwordcount", "\\scitextabletotal"])
def test_body_only_preview_provides_each_writer_macro(tmp_path, macro):
    # Arrange
    body = SECTION_WITH_CLAIM
    # Act
    document = _build(tmp_path, body)
    # Assert
    assert f"\\providecommand{{{macro}}}" in _preamble(document)


def test_project_macros_load_before_the_placeholders(tmp_path):
    # Arrange
    macros = tmp_path / "claims_rendered.tex"
    macros.write_text(PROJECT_CLAIM_MACROS, encoding="utf-8")
    # Act
    preamble = _preamble(
        _build(tmp_path, SECTION_WITH_CLAIM, "--preamble-file", str(macros))
    )
    # Assert
    assert preamble.index("RENDERED-#2") < preamble.index("\\providecommand{\\vclaim}")


def test_a_missing_preamble_file_is_skipped(tmp_path):
    # Arrange
    missing = tmp_path / "absent.tex"
    # Act
    document = _build(tmp_path, SECTION_WITH_CLAIM, "--preamble-file", str(missing))
    # Assert
    assert "\\providecommand{\\vclaim}" in document


def test_a_complete_document_is_left_to_its_own_preamble(tmp_path):
    # Arrange
    complete = "\\documentclass{article}\n\\begin{document}\nx\n\\end{document}\n"
    # Act
    document = _build(tmp_path, complete, "--complete-document")
    # Assert
    assert "providecommand" not in document


def test_compile_content_stages_the_project_claim_macros(tmp_path):
    # Arrange
    from scitex_writer._compile.content import _stage_project_preamble

    project = tmp_path / "project"
    (project / "00_shared").mkdir(parents=True)
    (project / "00_shared" / "claims_rendered.tex").write_text(PROJECT_CLAIM_MACROS)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    # Act
    staged = _stage_project_preamble(str(project), scratch)
    # Assert
    assert [p.parent for p in staged] == [scratch] and "RENDERED-#2" in staged[
        0
    ].read_text()


def test_compile_content_never_stages_a_link_out_of_the_project(tmp_path):
    # Arrange
    from scitex_writer._compile.content import _stage_project_preamble

    project = tmp_path / "project"
    (project / "00_shared").mkdir(parents=True)
    outside = tmp_path / "private.tex"
    outside.write_text("secret")
    (project / "00_shared" / "claims_rendered.tex").symlink_to(outside)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    # Act
    staged = _stage_project_preamble(str(project), scratch)
    # Assert
    assert staged == []


def _has_latex_package(sty: str) -> bool:
    try:
        proc = subprocess.run(
            ["kpsewhich", sty], capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return proc.returncode == 0 and bool(proc.stdout.strip())


_REQUIRES_LATEXMK = pytest.mark.skipif(
    shutil.which("latexmk") is None or not _has_latex_package("pagecolor.sty"),
    reason="latexmk or the pagecolor.sty TeX package not available",
)


def _cleanup(result):
    if result.temp_dir is not None and Path(result.temp_dir).exists():
        shutil.rmtree(result.temp_dir)


@_REQUIRES_LATEXMK
def test_a_section_with_claims_compiles_without_project_macros(tmp_path):
    # Arrange
    from scitex_writer import compile

    project = tmp_path / "fresh-project"
    project.mkdir()
    # Act
    result = compile.content(
        SECTION_WITH_CLAIM, project_dir=str(project), name="claims_fresh"
    )
    _cleanup(result)
    # Assert
    assert (result.success, result.exit_code) == (True, 0)


@_REQUIRES_LATEXMK
def test_a_section_with_claims_compiles_with_the_project_macros(tmp_path):
    # Arrange
    from scitex_writer import compile
    from scitex_writer._mcp.handlers._claim_render import claims_rendered_tex

    project = tmp_path / "project"
    (project / "00_shared").mkdir(parents=True)
    claims = {
        "response_min": {"type": "value", "value": "1.2"},
        "response_max": {"type": "value", "value": "8.4"},
    }
    (project / "00_shared" / "claims_rendered.tex").write_text(
        claims_rendered_tex(claims, "test"), encoding="utf-8"
    )
    # Act
    result = compile.content(
        SECTION_WITH_CLAIM, project_dir=str(project), name="claims_rendered"
    )
    _cleanup(result)
    # Assert
    assert result.success is True


# EOF
