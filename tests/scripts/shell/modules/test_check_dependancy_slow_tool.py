"""A TeX tool that answers slowly is reported as slow, never as missing."""

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CHECK = ROOT / "scripts/shell/modules/check_dependancy_commands.sh"
SECONDS = 3


def _report(tmp_path, limit, answer=f"sleep {SECONDS}; echo pdfTeX 3.14", everything=False):
    """Run the real check with a pdflatex that needs SECONDS for its version.

    ``everything`` makes all TeX tools slow and lets the other tools answer.
    """
    tools = tmp_path / "bin"
    tools.mkdir()
    slow = ("pdflatex", "bibtex", "latexdiff", "texcount") if everything else ("pdflatex",)
    # GNU parallel stays the real one: loading the project config uses it
    quick = ("xlsx2csv", "csv2latex") if everything else ()
    for name in (*slow, *quick):
        tool = tools / name
        tool.write_text(f"#!/bin/bash\n{answer if name in slow else 'echo 1.0'}\n")
        tool.chmod(0o755)
    # no way out through the TeX container this machine may have
    for name in ("apptainer", "singularity", "docker"):
        (tools / name).write_text("#!/bin/bash\nexit 1\n")
        (tools / name).chmod(0o755)
    env = dict(
        os.environ,
        PATH=f"{tools}{os.pathsep}{os.environ['PATH']}",
        SCITEX_WRITER_DOC_TYPE="manuscript",
        SCITEX_WRITER_TOOL_PROBE_SECONDS=str(limit),
    )
    run = subprocess.run(
        ["bash", str(CHECK)], cwd=ROOT, env=env, capture_output=True, text=True
    )
    return run.returncode, run.stdout + run.stderr


def test_a_slow_tool_is_reported_as_slow(tmp_path):
    # Arrange
    limit = 1
    # Act
    _, report = _report(tmp_path, limit)
    # Assert
    assert "- pdflatex: installed, but no answer within 1 s" in report


def test_a_slow_tool_gets_no_advice_to_install_it(tmp_path):
    # Arrange
    limit = 1
    # Act
    _, report = _report(tmp_path, limit)
    # Assert
    assert "texlive-latex-base" not in report


def test_a_slow_tool_passes_within_the_limit(tmp_path):
    # Arrange
    limit = 60
    # Act
    _, report = _report(tmp_path, limit)
    # Assert
    assert "- pdflatex" not in report


def test_a_broken_tool_is_still_missing(tmp_path):
    # Arrange: answers --version once for the resolver, then fails for the check
    answer = 'f="$0.seen"; [ -e "$f" ] && exit 1; touch "$f"; echo pdfTeX 3.14'
    # Act
    _, report = _report(tmp_path, 60, answer)
    # Assert
    assert "- pdflatex\n" in report


def test_only_slow_tools_give_the_code_for_try_again(tmp_path):
    # Arrange: every TeX tool is there and slow, so nothing is missing
    limit = 1
    # Act
    code, report = _report(tmp_path, limit, everything=True)
    # Assert
    assert code == 75, report


def test_a_missing_tool_gives_the_ordinary_code(tmp_path):
    # Arrange
    answer = 'f="$0.seen"; [ -e "$f" ] && exit 1; touch "$f"; echo pdfTeX 3.14'
    # Act
    code, report = _report(tmp_path, 60, answer)
    # Assert
    assert code == 1, report
