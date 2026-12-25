"""A TeX tool that answers slowly is reported as slow, never as missing.

The tests bring every tool the check needs, so they mean the same on a machine
without yq and GNU parallel (the release container) as on one with them.
"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CHECK = ROOT / "scripts/shell/modules/check_dependancy_commands.sh"
SECONDS = 3

# As much of yq as load_config.sh uses: yq --version, yq -r .a.b FILE
YQ = """import sys, yaml
if sys.argv[1] == "--version":
    raise SystemExit(print("yq 4.0"))
settings = yaml.safe_load(open(sys.argv[3]))
for path in sys.argv[2].split(", "):
    value = settings
    for key in path.strip(".").split("."):
        value = value.get(key) if isinstance(value, dict) else None
    print({None: "null", True: "true", False: "false"}.get(value, value) if not isinstance(value, (dict, list)) else "null")
"""
# As much of GNU parallel: parallel -k --colsep : 'COMMAND {1} {2}' ::: A:B ...
PARALLEL = """import subprocess, sys
at = sys.argv.index(":::")
for item in sys.argv[at + 1 :]:
    command = sys.argv[at - 1]
    for n, part in enumerate(item.split(":"), 1):
        command = command.replace("{%d}" % n, part)
    subprocess.run(["bash", "-c", command])
"""


def _report(
    tmp_path,
    limit,
    answer=f"sleep {SECONDS}; echo pdfTeX 3.14",
    everything=False,
    path=None,
):
    """Run the real check with a pdflatex that needs SECONDS for its version.

    ``everything`` makes all TeX tools slow and lets the other tools answer.
    """
    tools = tmp_path / "bin"
    tools.mkdir()
    slow = ("pdflatex", "bibtex", "latexdiff", "texcount") if everything else ("pdflatex",)
    quick = ("xlsx2csv",) if everything else ()
    for name in (*slow, *quick):
        tool = tools / name
        tool.write_text(f"#!/bin/bash\n{answer if name in slow else 'echo 1.0'}\n")
        tool.chmod(0o755)
    for name, code in (("yq", YQ), ("parallel", PARALLEL)):
        (tools / f"{name}.py").write_text(code)
        (tools / name).write_text(
            f'#!/bin/bash\nexec "{sys.executable}" "{tools}/{name}.py" "$@"\n'
        )
        (tools / name).chmod(0o755)
    (tools / "python3").write_text(f'#!/bin/bash\nexec "{sys.executable}" "$@"\n')
    (tools / "python3").chmod(0o755)
    # no way out through the TeX container this machine may have
    for name in ("apptainer", "singularity", "docker"):
        (tools / name).write_text("#!/bin/bash\nexit 1\n")
        (tools / name).chmod(0o755)
    if path is not None:
        (tools / "parallel").unlink()
    env = dict(
        os.environ,
        PATH=f"{tools}{os.pathsep}{path or os.environ['PATH']}",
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
    assert "- pdflatex: the check took longer than 1 s" in report


def test_slow_tools_do_not_stand_under_missing_tools(tmp_path):
    # Arrange
    limit = 1
    # Act
    _, report = _report(tmp_path, limit, everything=True)
    # Assert
    assert "Missing required tools" not in report


def test_the_first_line_names_the_slow_tools(tmp_path):
    # Arrange
    limit = 1
    # Act
    _, report = _report(tmp_path, limit, everything=True)
    # Assert
    assert "took too long: pdflatex, bibtex, latexdiff, texcount" in report


def test_the_first_line_names_the_missing_tools(tmp_path):
    # Arrange: tools that answer with an error
    limit = 5
    # Act
    _, report = _report(tmp_path, limit, answer="exit 1", everything=True)
    # Assert
    line = next(line for line in report.splitlines() if "Missing required tools" in line)
    assert "pdflatex, bibtex" in line


def test_a_slow_tool_comes_with_what_to_do(tmp_path):
    # Arrange
    limit = 1
    # Act
    _, report = _report(tmp_path, limit)
    # Assert
    assert "give the check more time: SCITEX_WRITER_TOOL_PROBE_SECONDS" in report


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


# A process of its own that the tool leaves behind, as a TeX container on a busy
# machine does. It keeps the tool's output open for a minute, then leaves a mark.
LEFT_BEHIND = 'setsid bash -c "sleep 60; touch $0.left" & '


def test_a_process_left_behind_does_not_hold_the_check(tmp_path):
    # Arrange
    answer = LEFT_BEHIND + "echo pdfTeX 3.14"
    # Act
    _report(tmp_path, 30, answer)
    # Assert: the check ended before that process did
    assert not (tmp_path / "bin/pdflatex.left").exists()


def test_the_limit_holds_when_a_process_is_left_behind(tmp_path):
    # Arrange
    answer = LEFT_BEHIND + "sleep 60"
    # Act
    _, report = _report(tmp_path, 1, answer)
    # Assert
    assert (
        "took longer than 1 s" in report,
        (tmp_path / "bin/pdflatex.left").exists(),
    ) == (True, False)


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


def _path_without_parallel(folder):
    """One folder with a link to every command on PATH except GNU parallel."""
    folder.mkdir()
    for place in os.environ["PATH"].split(os.pathsep):
        names = os.listdir(place) if os.path.isdir(place) else []
        for name in set(names) - {"parallel"} - set(os.listdir(folder)):
            (folder / name).symlink_to(Path(place) / name)
    return folder


def test_a_compile_does_not_need_gnu_parallel(tmp_path):
    # Arrange
    path = _path_without_parallel(tmp_path / "all")
    # Act
    code, report = _report(
        tmp_path, 30, answer="echo tool 3.14", everything=True, path=path
    )
    # Assert
    assert code == 0, report
