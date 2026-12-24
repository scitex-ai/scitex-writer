"""The revision takes every option its callers send (CLI, Python, MCP)."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.skipif(not shutil.which("yq"), reason="yq reads the configuration")
@pytest.mark.parametrize("option", ["--track_changes", "--track-changes", "--no_diff"])
def test_an_option_of_the_callers_is_known(tmp_path, option):
    # Arrange: a project without contents, so the run ends soon after
    (tmp_path / "00_shared").mkdir()
    environ = {k: v for k, v in os.environ.items() if k != "BASH_ENV"}
    environ["SCITEX_WRITER_PROJECT_ROOT"] = str(tmp_path)
    environ["SCITEX_WRITER_LOG_DIR"] = str(tmp_path)
    # Act
    result = subprocess.run(
        ["bash", str(ROOT / "scripts/shell/compile_revision.sh"), option, "--unheard"],
        cwd=tmp_path,
        env=environ,
        capture_output=True,
        text=True,
        timeout=120,
    )
    # Assert: the made-up option is the only one refused
    refused = [
        line for line in result.stdout.splitlines() if line.startswith("Unknown option")
    ]
    assert refused == ["Unknown option: --unheard"], result.stdout + result.stderr


# EOF
