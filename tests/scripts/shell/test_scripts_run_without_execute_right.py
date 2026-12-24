"""The engine runs when its files were copied without the right to execute.

A review site installed the package that way, and every compile stopped at
"compile_manuscript.sh: Permission denied".
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = [ROOT / "compile.sh", *sorted((ROOT / "scripts/shell").rglob("*.sh"))]
#: A script of the engine as the command itself, not an argument of bash.
DIRECT = re.compile(
    r"""^\s*(?:if\s+|!\s+|exec\s+|then\s+)*["']?\$\{?(?:SCITEX_WRITER_ENGINE_ROOT|THIS_DIR|SCRIPT_DIR)\}?"""
    r"""["']?/[\w/.-]+\.sh\b"""
)


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: str(p.relative_to(ROOT)))
def test_no_script_is_started_by_its_execute_right(script):
    # Arrange
    lines = script.read_text(encoding="utf-8").splitlines()
    # Act
    direct = [line.strip() for line in lines if DIRECT.search(line)]
    # Assert
    assert direct == []


def test_the_compile_command_reaches_the_document_script(tmp_path):
    # Arrange
    engine = tmp_path / "engine"
    shutil.copytree(ROOT / "scripts", engine / "scripts")
    shutil.copytree(ROOT / "config", engine / "config")
    shutil.copy(ROOT / "compile.sh", engine / "compile.sh")
    for file in engine.rglob("*"):
        if file.is_file():
            file.chmod(0o644)
    environ = {
        **os.environ,
        "SCITEX_WRITER_ENGINE_ROOT": str(engine),
        "SCITEX_WRITER_COMPILE_OFF": "",
    }
    # Act
    result = subprocess.run(
        ["bash", str(engine / "compile.sh"), "manuscript", "--help"],
        cwd=tmp_path,
        env=environ,
        capture_output=True,
        text=True,
        timeout=60,
    )
    # Assert
    assert "Permission denied" not in result.stdout + result.stderr


# EOF
