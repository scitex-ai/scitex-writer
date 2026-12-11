"""Verify the manuscript driver with a real latexmk and TeX installation."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess

import pytest
import yaml

from scitex_writer.workspace_layout import engine_env


ROOT = Path(__file__).resolve().parents[3]
DRIVER = ROOT / "scripts/shell/modules/engines/compile_latexmk.sh"
TEXLIVE_SIF_ENV = "SCITEX_WRITER_TEST_TEXLIVE_SIF"


@pytest.fixture
def compile_with_latexmk(tmp_path):
    """Prepare a synthetic one-line manuscript and run the existing driver."""
    sif = os.environ.get(TEXLIVE_SIF_ENV)
    if shutil.which("yq") is None:
        pytest.skip("Writer's yq dependency is required")
    required_tools = ("latexmk", "pdflatex", "xelatex")
    if sif is None and not all(shutil.which(cmd) for cmd in required_tools):
        pytest.skip(f"Install the TeX commands or provide ${TEXLIVE_SIF_ENV}")

    config = tmp_path / "config/config_manuscript.yaml"
    config.parent.mkdir()
    default_config = ROOT / "config/config_manuscript.yaml"
    values = yaml.safe_load(default_config.read_text(encoding="utf-8"))
    work = tmp_path / "01_manuscript"
    logs = work / "logs"
    logs.mkdir(parents=True)
    source = work / "manuscript.tex"
    source.write_text(
        "\\documentclass{article}\n\\begin{document}\nWriter probe\n\\end{document}\n",
        encoding="utf-8",
    )
    environ = engine_env(tmp_path)
    environ.update(
        SCITEX_WRITER_DOC_TYPE="manuscript",
        SCITEX_WRITER_ENGINE="latexmk",
        SCITEX_WRITER_ENGINE_ROOT=str(ROOT),
        SCITEX_WRITER_LOG_DIR=str(logs),
    )
    if sif:
        values["paths"]["texlive_apptainer_sif"] = str(Path(sif).resolve(strict=True))

    def run(program):
        driver_config = values["compilation"]["engines"]["latexmk"]
        driver_config.pop("program", None)
        if program is not None:
            driver_config["program"] = program
        config.write_text(yaml.safe_dump(values), encoding="utf-8")
        result = subprocess.run(
            [
                "bash",
                "-c",
                'source "$1"; compile_with_latexmk "$2"',
                "bash",
                DRIVER,
                source.relative_to(tmp_path),
            ],
            cwd=tmp_path,
            env=environ,
            capture_output=True,
            text=True,
            timeout=45,
        )
        return result, logs / "manuscript.log"

    return run


@pytest.mark.parametrize(("program", "engine"), [(None, "pdfTeX"), ("xelatex", "XeTeX")])
def test_latexmk_uses_the_configured_program(compile_with_latexmk, program, engine):
    # Arrange
    expected_header = f"This is {engine},"
    # Act
    result, log = compile_with_latexmk(program)
    output = log.read_text(encoding="utf-8") if log.is_file() else ""
    # Assert
    assert (result.returncode, expected_header in output) == (0, True), (
        result.stdout + result.stderr
    )


def test_latexmk_refuses_an_unsupported_program(compile_with_latexmk):
    # Arrange
    diagnostic = "compilation.engines.latexmk.program must be pdflatex or xelatex"
    # Act
    result, _ = compile_with_latexmk("lualatex")
    output = result.stdout + result.stderr
    # Assert
    assert (result.returncode, diagnostic in output) == (1, True), output
