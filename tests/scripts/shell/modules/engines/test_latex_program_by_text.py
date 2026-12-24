"""Which program a document is compiled with: read from its own marker line."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[5]
MODULE = ROOT / "scripts/shell/modules/latex_program.src"


@pytest.mark.parametrize(
    ("first_line", "needs"),
    [
        ("% !TeX program = xelatex", True),
        ("%!TEX program=xelatex", True),
        ("% !TeX program = pdflatex", False),
        ("\\documentclass{article}", False),
    ],
)
def test_the_marker_line_chooses_xelatex(tmp_path, first_line, needs):
    # Arrange
    source = tmp_path / "paper.tex"
    source.write_text(f"{first_line}\ntext\n")
    # Act
    result = subprocess.run(
        ["bash", "-c", 'source "$1"; stxw_needs_xelatex "$2"', "bash", MODULE, source]
    )
    # Assert
    assert (result.returncode == 0) is needs


def sourced(engine_root, script, project):
    """An engine script read by bash, then the rule asked for."""
    shutil.copytree(ROOT / "scripts", engine_root / "scripts")
    shutil.copytree(ROOT / "config", engine_root / "config")
    (project / "00_shared").mkdir(parents=True)
    return lambda: subprocess.run(
        ["bash", "-c", 'source "$1" && type -t stxw_needs_xelatex', "bash", script],
        cwd=project,
        env={
            **{k: v for k, v in os.environ.items() if k != "BASH_ENV"},
            "SCITEX_WRITER_ENGINE_ROOT": str(engine_root),
            "SCITEX_WRITER_PROJECT_ROOT": str(project),
            "SCITEX_WRITER_DOC_TYPE": "manuscript",
        },
        capture_output=True,
        text=True,
        timeout=120,
    )


ENGINES = ["compile_latexmk.sh", "compile_3pass.sh"]


@pytest.mark.skipif(not shutil.which("yq"), reason="yq reads the configuration")
@pytest.mark.parametrize("name", ENGINES)
def test_an_engine_knows_the_rule_whatever_else_it_loads(tmp_path, name):
    # Arrange: the configuration it loads sets THIS_DIR to another folder
    script = tmp_path / "engine/scripts/shell/modules/engines" / name
    run = sourced(tmp_path / "engine", script, tmp_path / "paper")
    # Act
    result = run()
    # Assert
    assert result.stdout.splitlines()[-1:] == ["function"], result.stderr


@pytest.mark.parametrize("name", ENGINES)
def test_an_engine_without_the_rule_stops(tmp_path, name):
    # Arrange
    script = tmp_path / "engine/scripts/shell/modules/engines" / name
    run = sourced(tmp_path / "engine", script, tmp_path / "paper")
    (script.parents[1] / "latex_program.src").unlink()
    # Act
    result = run()
    # Assert
    assert (result.returncode, "not installed completely" in result.stderr) == (1, True)


def test_the_diff_of_two_versions_uses_the_same_rule(tmp_path):
    # Arrange
    from scitex_writer._utils._latexmk import asks_for_xelatex

    source = tmp_path / "diff.tex"
    source.write_text("%DIF PREAMBLE\n% !TeX program = xelatex\n")
    # Act
    asked = asks_for_xelatex(source)
    # Assert
    assert asked


# EOF
