"""The tools of one container image are checked in one start of the container.

A small program named ``apptainer`` stands in for the container runtime: it
writes down each start with the image, then runs the command with the tools of
that "image" first on PATH. No TeX and no container is needed.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
CHECK = ROOT / "scripts/shell/modules/check_dependancy_commands.sh"

APPTAINER = """#!/bin/bash
shift
while [[ "$1" == --* ]]; do shift 2; done
echo "$(basename "$1")" >>"{starts}"
{before}
image="$1"; shift
PATH="$image.tools:$PATH" exec "$@"
"""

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

#: The tools of the image. latexdiff comes from the machine here: one that is
#: installed is always taken from there.
TEX = ("pdflatex", "bibtex", "texcount")
NOT_FROM_HERE = {*TEX, "mmdc", "yq", "apptainer", "singularity", "module"}


def _program(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


def _commands_of_this_machine(folder):
    """A link to every command on PATH except TeX, yq and the containers."""
    folder.mkdir()
    for place in os.environ["PATH"].split(os.pathsep):
        names = os.listdir(place) if os.path.isdir(place) else []
        for name in set(names) - NOT_FROM_HERE - set(os.listdir(folder)):
            (folder / name).symlink_to(Path(place) / name)
    return folder


def _check(tmp_path, limit=60, before="", **answers):
    """Run the real check; ``answers`` replaces what a TeX tool of the image does.

    ``None`` takes the tool out of the image. Returns the exit code, the report
    and the images that were started.
    """
    starts = tmp_path / "starts"
    starts.touch()
    images = tmp_path / ".scitex/writer/containers"
    images.mkdir(parents=True)
    (images / "texlive.sif").touch()
    for name in TEX:
        answer = answers.get(name, f"echo {name} 3.14")
        if answer is not None:
            _program(images / f"texlive.sif.tools/{name}", f"#!/bin/bash\n{answer}\n")
    tools = tmp_path / "bin"
    _program(tools / "apptainer", APPTAINER.format(starts=starts, before=before))
    for name in ("latexdiff", "xlsx2csv", "csv2latex", "parallel"):
        _program(tools / name, "#!/bin/bash\necho 1.0\n")
    _program(tools / "yq.py", YQ)
    _program(tools / "yq", f'#!/bin/bash\nexec "{sys.executable}" "{tools}/yq.py" "$@"\n')
    _program(tools / "python3", f'#!/bin/bash\nexec "{sys.executable}" "$@"\n')
    env = dict(
        os.environ,
        PATH=f"{tools}{os.pathsep}{_commands_of_this_machine(tmp_path / 'here')}",
        SCITEX_WRITER_DOC_TYPE="manuscript",
        SCITEX_WRITER_LOG_DIR=str(tmp_path),
        SCITEX_WRITER_TOOL_PROBE_SECONDS=str(limit),
        HOME=str(tmp_path),
    )
    run = subprocess.run(
        ["bash", str(CHECK)], cwd=ROOT, env=env, capture_output=True, text=True
    )
    return run.returncode, run.stdout + run.stderr, starts.read_text().split()


def test_all_tools_of_an_image_take_one_start(tmp_path):
    # Arrange
    limit = 60
    # Act
    code, report, starts = _check(tmp_path, limit)
    # Assert
    assert (code, starts) == (0, ["texlive.sif"]), report


def test_a_tool_that_is_not_in_the_image_is_missing(tmp_path):
    # Arrange
    texcount = None
    # Act
    code, report, _ = _check(tmp_path, texcount=texcount)
    # Assert
    assert (code, "- texcount\n" in report, "- bibtex" in report) == (1, True, False)


def test_a_tool_with_another_exit_code_runs_when_it_names_its_version(tmp_path):
    # Arrange: as latexdiff 1.3.1a does on --version
    texcount = "echo TeXcount version 3.2; exit 255"
    # Act
    code, report, _ = _check(tmp_path, texcount=texcount)
    # Assert
    assert code == 0, report


def test_a_tool_that_hangs_leaves_the_others_their_answer(tmp_path):
    # Arrange
    texcount = "sleep 60"
    # Act
    code, report, _ = _check(tmp_path, limit=5, texcount=texcount)
    # Assert
    assert (
        code,
        "- texcount: the check took longer than 5 s" in report,
        "- bibtex" in report,
    ) == (75, True, False)


def test_a_container_that_starts_slowly_has_no_missing_tools(tmp_path):
    # Arrange
    before = "sleep 60"
    # Act
    code, report, _ = _check(tmp_path, limit=1, before=before)
    # Assert
    assert (code, "Missing required tools" in report) == (75, False)


@pytest.mark.parametrize("tool", ["pdflatex", "bibtex", "texcount"])
def test_a_container_that_cannot_start_has_no_working_tool(tmp_path, tool):
    # Arrange
    before = 'echo "FATAL: container creation failed 1.4.5"; exit 255'
    # Act
    _, report, _ = _check(tmp_path, before=before)
    # Assert
    assert f"- {tool}\n" in report
