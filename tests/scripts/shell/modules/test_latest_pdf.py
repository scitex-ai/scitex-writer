#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/shell/modules/test_latest_pdf.py

"""<doc>-latest.pdf shows the PDF that was just made."""

import shutil
import subprocess
from pathlib import Path

import pytest

_SHELL = Path(__file__).resolve().parents[4] / "scripts/shell"


def _run(tmp_path, script, start, end):
    """Run the lines of the real script that place the link, on made-up PDFs."""
    text = (_SHELL / script).read_text(encoding="utf-8")
    lines = text[text.index(start) :]
    lines = lines[: lines.index(end)]
    folder = tmp_path / "01_manuscript"
    archive = folder / "archive"
    archive.mkdir(parents=True)
    (archive / "manuscript_v007.pdf").write_text("OLD", encoding="utf-8")
    (folder / "manuscript.pdf").write_text("NEW", encoding="utf-8")
    program = f"""
    echo_success() {{ :; }}; echo_info() {{ :; }}
    emit_citation_verification() {{ :; }}
    SCITEX_WRITER_ENGINE_ROOT="{_SHELL.parents[1]}"
    SCITEX_WRITER_ROOT_DIR="{folder}" SCITEX_WRITER_DOC_TYPE=manuscript
    SCITEX_WRITER_VERSIONS_DIR="{archive}"
    place() {{
    local pdf_file="{folder}/manuscript.pdf"
    {lines}
    }}
    place
    """
    subprocess.run(["bash", "-c", program], check=True, cwd=tmp_path)
    return (folder / "manuscript-latest.pdf").read_text(encoding="utf-8")


def test_after_a_compile(tmp_path):
    # Arrange
    script = "modules/compilation_compiled_tex_to_compiled_pdf.sh"
    # Act
    shown = _run(
        tmp_path,
        script,
        'emit_citation_verification "$pdf_file"\n\n',
        "        # Note: For rsync",
    )
    # Assert
    assert shown == "NEW"


@pytest.mark.skipif(shutil.which("yq") is None, reason="the engine needs yq")
def test_the_latest_pdf_while_watching(tmp_path):
    # Arrange
    script = "watch_compile.sh"
    # Act
    shown = _run(tmp_path, script, "echo_success \"$(date '+%H:%M:%S') - Compilation successful", "        else\n")
    # Assert
    assert shown == "NEW"


# EOF
