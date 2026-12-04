"""A failing provenance rule names itself, the offending item and the fix.

Card writer-provenance-failure-names-rule-20261204. Before this change, a
compile stopped with only "Provenance check failed (a check is set to error
and found a violation)", so the author could not see which rule failed or
what to do about it. run_provenance_checks.sh now prints one line per failing
rule:

    PROVENANCE-FAIL rule=<rule> | item=<offending item> | fix=<fix>

The tests run the real script against a real project with a real violation, a
\\footnote inside a \\caption (caption_footnote defaults to error).
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
SCRIPT = ROOT / "scripts" / "shell" / "modules" / "run_provenance_checks.sh"


def _project(tmp_path, caption):
    (tmp_path / "00_shared").mkdir()
    contents = tmp_path / "01_manuscript" / "contents"
    contents.mkdir(parents=True)
    (contents / "results.tex").write_text(
        f"\\begin{{figure}}\\caption{{{caption}}}\\end{{figure}}\n"
    )
    return tmp_path


def _run(project):
    env = {
        **os.environ,
        "PROJECT_ROOT": str(project),
        "SCITEX_WRITER_PYTHON": sys.executable,
        "PYTHONPATH": os.pathsep.join(
            [str(ROOT / "src"), os.environ.get("PYTHONPATH", "")]
        ),
    }
    return subprocess.run(
        ["bash", str(SCRIPT)],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


@pytest.fixture
def failing(tmp_path):
    return _run(_project(tmp_path, "Accuracy\\footnote{held-out}"))


def test_failure_line_names_the_rule_and_the_item(failing):
    # Arrange
    expected = (
        "PROVENANCE-FAIL rule=caption_footnote | "
        "item=01_manuscript/contents/results.tex:1: \\footnote inside a \\caption{}"
    )
    # Act
    found = expected in failing.stdout
    # Assert
    assert found, failing.stdout[-2000:]


def test_failure_line_carries_the_fix(failing):
    # Arrange
    marker = "| fix=move the note out of the caption."
    # Act
    found = marker in failing.stdout
    # Assert
    assert found, failing.stdout[-2000:]


def test_failing_rule_still_blocks_the_compile(failing):
    # Arrange
    result = failing
    # Act
    code = result.returncode
    # Assert
    assert code != 0


def test_clean_project_prints_no_failure_line(tmp_path):
    # Arrange
    project = _project(tmp_path, "Accuracy\\protect\\footnotemark")
    # Act
    result = _run(project)
    # Assert
    assert "PROVENANCE-FAIL" not in result.stdout
