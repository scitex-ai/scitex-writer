#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/shell/test_settings_are_read_as_data.py

"""Settings are read as data.

The engine's own scripts run in a small project. What stands in its settings,
its file names and its folders is taken as written. Where a test asks whether
something was started, that something only makes an empty file (``marker``).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
MODULES = ROOT / "scripts" / "shell" / "modules"
LOADER = ROOT / "config" / "load_config.sh"
CONFIG = "config/config_manuscript.yaml"
MEDIA = "01_manuscript/contents/figures/caption_and_media"
BIBLIOGRAPHY = "00_shared/latex_styles/bibliography.tex"
STYLE = "}/e touch marker;#"

needs_yq = pytest.mark.skipif(shutil.which("yq") is None, reason="needs yq")


@pytest.fixture
def project(tmp_path) -> Path:
    """A project with the template's settings and an empty figure folder."""
    root = tmp_path / "paper"
    (root / "config").mkdir(parents=True)
    shutil.copy(ROOT / CONFIG, root / CONFIG)
    (root / MEDIA / "jpg_for_compilation").mkdir(parents=True)
    (root / "01_manuscript" / "logs").mkdir()
    (tmp_path / "logs").mkdir()
    (tmp_path / "bin").mkdir()
    return root


def _environment(project: Path, **more) -> dict:
    """What the compile gives its scripts, for ``project``."""
    dropped = (
        "BASH_ENV",
        "CONFIG_LOADED",
        "CONFIG_FILE",
        "PYTHONPATH",
        "SCITEX_WRITER_CONFINE_LINKS",
    )
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in dropped and not k.startswith("GIT_CONFIG_")
    }
    env.update(
        PATH=f"{project.parent / 'bin'}{os.pathsep}{env['PATH']}",
        PROJECT_ROOT=str(project),
        SCITEX_WRITER_PROJECT_ROOT=str(project),
        SCITEX_WRITER_ENGINE_ROOT=str(ROOT),
        SCITEX_WRITER_LOG_DIR=str(project.parent / "logs"),
        SCITEX_WRITER_DOC_TYPE="manuscript",
        SCITEX_WRITER_PYTHON=sys.executable,
    )
    env.update(more)
    return env


def _bash(project: Path, *command: str, **more) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", *command],
        cwd=project,
        env=_environment(project, **more),
        capture_output=True,
        text=True,
        timeout=180,
    )


def _load(project: Path, name: str = "", **more) -> subprocess.CompletedProcess:
    """Load the settings; print the variable ``name`` last."""
    text = 'source "$1" manuscript >&2; printf %s "${!2}"'
    return _bash(project, "-c", text, "load", str(LOADER), name or "HOME", **more)


def _set(project: Path, key: str, value: str) -> None:
    """Write ``value`` for ``key`` into the project's settings."""
    path = project / CONFIG
    quoted = value.replace("'", "''")
    lines = [
        f"{line.split(key)[0]}{key}: '{quoted}'"
        if line.strip().startswith(f"{key}:")
        else line
        for line in path.read_text(encoding="utf-8").splitlines()
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _program(project: Path, name: str, body: str) -> None:
    """A program of this name, first on the PATH."""
    path = project.parent / "bin" / name
    path.write_text(f"#!/bin/bash\n{body}\n")
    path.chmod(0o755)


def _planted(project: Path, name: str) -> None:
    """A Python file of this name in the project's folder."""
    (project / f"{name}.py").write_text("open('marker', 'w').close()\n")


# -- values -----------------------------------------------------------------


@needs_yq
@pytest.mark.parametrize(
    "value",
    [
        "$(touch marker)",
        "`touch marker`",
        'x"; touch marker; "',
        "${x:=$(touch marker)}",
        "a[$(touch marker)]",
    ],
)
def test_a_value_starts_nothing(project, value):
    # Arrange
    _set(project, "archive_dir", value)
    # Act
    _load(project)
    # Assert
    assert not (project / "marker").exists()


@needs_yq
@pytest.mark.parametrize("key", ["style", "max_height_frac", "background"])
def test_a_value_that_is_not_a_path_starts_nothing(project, key):
    # Arrange
    _set(project, key, "$(touch marker)")
    # Act
    _load(project)
    # Assert
    assert not (project / "marker").exists()


@needs_yq
def test_a_value_that_cannot_be_used_is_named(project):
    # Arrange
    _set(project, "archive_dir", "$(touch marker)")
    # Act
    done = _load(project)
    # Assert
    assert "paths.archive_dir is not a usable path" in done.stderr


@needs_yq
def test_a_value_that_cannot_be_used_ends_the_step(project):
    # Arrange
    _set(project, "compiled_tex", "-pdflatex=touch marker")
    # Act
    done = _load(project)
    # Assert
    assert done.returncode == 1


@needs_yq
def test_a_value_of_two_lines_ends_the_step(project):
    # Arrange
    path = project / CONFIG
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace('"./01_manuscript/archive"', '"a\\nb"'))
    # Act
    done = _load(project)
    # Assert
    assert "every setting has to be one line of text" in done.stderr


@needs_yq
@pytest.mark.parametrize(
    "value",
    [
        "./01_manuscript/archive",
        "./原稿/保存した版",
        "./it's (old) & kept; 50% #1",
        "./two  spaces/*",
        "~/papers",
    ],
)
def test_a_path_is_taken_as_written(project, value):
    # Arrange
    _set(project, "archive_dir", value)
    # Act
    done = _load(project, "SCITEX_WRITER_VERSIONS_DIR")
    # Assert
    assert done.stdout == value, done.stderr[-2000:]


@needs_yq
@pytest.mark.parametrize(
    "name, value",
    [
        ("SCITEX_WRITER_VERBOSE_PDFLATEX", "true"),
        ("SCITEX_WRITER_CITATION_STYLE", "unsrtnat"),
        ("LOG_DIR", "./01_manuscript/logs"),
        ("SCITEX_WRITER_FIGURE_MAX_HEIGHT_FRAC", "0.78"),
        ("SCITEX_WRITER_FIGURE_TEMPLATE_TEX", "null"),
        ("SCITEX_WRITER_DARK_LINK_URL", "DEB887"),
    ],
)
def test_the_settings_of_the_template_are_loaded(project, name, value):
    # Arrange
    loaded = _load(project, name)
    # Act
    found = loaded.stdout
    # Assert
    assert found == value, loaded.stderr[-2000:]


@needs_yq
@pytest.mark.parametrize("doc_type", ["manuscript", "supplementary", "revision"])
def test_the_settings_of_every_document_load(project, doc_type):
    # Arrange
    name = f"config/config_{doc_type}.yaml"
    shutil.copy(ROOT / name, project / name)
    # Act
    done = _bash(project, "-c", f'source "{LOADER}" {doc_type}')
    # Assert
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-2000:]


# -- a server that compiles its users' projects -------------------------------


@needs_yq
@pytest.mark.parametrize("value", ["../other/archive", "/etc"])
def test_on_a_server_a_path_stays_in_the_project(project, value):
    # Arrange
    _set(project, "archive_dir", value)
    # Act
    done = _load(project, SCITEX_WRITER_CONFINE_LINKS="refuse")
    # Assert
    assert "paths.archive_dir leads outside the project" in done.stderr


@needs_yq
def test_on_a_server_the_template_loads(project):
    # Arrange
    server = {"SCITEX_WRITER_CONFINE_LINKS": "refuse"}
    # Act
    done = _load(project, "SCITEX_WRITER_VERSIONS_DIR", **server)
    # Assert
    assert done.stdout == "./01_manuscript/archive", done.stderr[-2000:]


@needs_yq
def test_in_the_standalone_editor_the_image_is_the_persons(project):
    # Arrange
    _set(project, "texlive_apptainer_sif", "/home/a/own.sif")
    editor = {"SCITEX_WRITER_CONFINE_LINKS": "refuse", "SCITEX_WRITER_LIBRARY_LINK": "own"}
    # Act
    done = _load(project, "SCITEX_WRITER_TEXLIVE_APPTAINER_SIF", **editor)
    # Assert
    assert done.stdout == "/home/a/own.sif"


@needs_yq
def test_on_a_server_the_image_is_the_servers(project):
    # Arrange
    _set(project, "texlive_apptainer_sif", str(project / "own.sif"))
    server = {
        "SCITEX_WRITER_CONFINE_LINKS": "refuse",
        "SCITEX_WRITER_TEXLIVE_APPTAINER_SIF": "/srv/texlive.sif",
    }
    # Act
    done = _load(project, "SCITEX_WRITER_TEXLIVE_APPTAINER_SIF", **server)
    # Assert
    assert done.stdout == "/srv/texlive.sif"


# -- an image named in the environment -----------------------------------------


IMAGES = [
    "SCITEX_WRITER_TEXLIVE_APPTAINER_SIF",
    "SCITEX_WRITER_MERMAID_APPTAINER_SIF",
]


@needs_yq
@pytest.mark.parametrize("name", IMAGES)
def test_an_image_named_in_the_environment_wins(project, name):
    # Arrange
    _set(project, "texlive_apptainer_sif", "/opt/project.sif")
    _set(project, "mermaid_apptainer_sif", "/opt/project.sif")
    image = project.parent / "mine.sif"
    image.touch()
    # Act
    done = _load(project, name, **{name: str(image)})
    # Assert
    assert done.stdout == str(image), done.stderr[-2000:]


@needs_yq
@pytest.mark.parametrize("name", IMAGES)
def test_without_a_variable_the_image_is_the_projects(project, name):
    # Arrange
    _set(project, "texlive_apptainer_sif", "/opt/project.sif")
    _set(project, "mermaid_apptainer_sif", "/opt/project.sif")
    # Act
    done = _load(project, name, **{name: ""})
    # Assert
    assert done.stdout == "/opt/project.sif", done.stderr[-2000:]


@needs_yq
@pytest.mark.parametrize("name", IMAGES)
def test_an_image_variable_without_its_file_is_named(project, name):
    # Arrange
    missing = str(project.parent / "typo.sif")
    # Act
    done = _load(project, name, **{name: missing})
    # Assert
    assert f"{name} names no file: {missing}" in done.stderr


@needs_yq
@pytest.mark.parametrize("name", IMAGES)
def test_a_mistyped_image_is_not_replaced_by_the_projects(project, name):
    # Arrange
    _set(project, "texlive_apptainer_sif", "/opt/project.sif")
    _set(project, "mermaid_apptainer_sif", "/opt/project.sif")
    missing = str(project.parent / "typo.sif")
    # Act
    done = _load(project, name, **{name: missing})
    # Assert
    assert done.stdout == missing, done.stderr[-2000:]


# -- file names ---------------------------------------------------------------


@needs_yq
def test_the_name_of_a_diagram_starts_nothing(project):
    # Arrange
    _program(project, "mmdc", '[ "$1" = -i ] && : >"$4"; exit 0')
    _program(project, "magick", "exit 0")
    _program(project, "python3", "exit 0")
    (project / MEDIA / "01_$(touch marker).mmd").write_text("graph TD; A-->B\n")
    # Act
    _bash(project, str(MODULES / "mmd2png_all.sh"))
    # Assert
    assert not (project / "marker").exists()


@needs_yq
def test_a_diagram_is_still_drawn(project):
    # Arrange
    _program(project, "mmdc", '[ "$1" = -i ] && : >"$4"; exit 0')
    _program(project, "magick", 'cp "$1" "$2"')
    _program(project, "python3", "exit 0")
    (project / MEDIA / "01_流れ図 it's.mmd").write_text("graph TD; A-->B\n")
    # Act
    _bash(project, str(MODULES / "mmd2png_all.sh"))
    # Assert
    assert (project / MEDIA / "jpg_for_compilation" / "01_流れ図 it's.jpg").is_file()


@needs_yq
def test_the_name_of_the_paper_starts_nothing(project):
    # Arrange
    _program(project, "pdflatex", "exit 0")
    _program(project, "bibtex", "exit 0")
    text = f'source "{MODULES}/engines/compile_3pass.sh"; compile_with_3pass "$1"'
    # Act
    _bash(project, "-c", text, "paper", "./a.tex;touch marker")
    # Assert
    assert not (project / "marker").exists()


@needs_yq
def test_the_three_passes_get_the_name_whole(project):
    # Arrange
    _program(project, "pdflatex", 'printf "%s\\n" "${@: -1}" >>names')
    _program(project, "bibtex", "exit 0")
    text = f'source "{MODULES}/engines/compile_3pass.sh"; compile_with_3pass "$1"'
    # Act
    _bash(project, "-c", text, "paper", "./私の 論文.tex")
    # Assert
    assert (project / "names").read_text().splitlines()[-3:] == ["./私の 論文.tex"] * 3


# -- the reference style --------------------------------------------------------


def _style_applied(project: Path, style: str) -> str:
    """The style file after the step that applies ``style``."""
    path = project / BIBLIOGRAPHY
    path.parent.mkdir(parents=True)
    path.write_text(
        "\\bibliographystyle{unsrtnat}\n"
        "% \\bibliographystyle{plainnat} % by author\n"
        f"% \\bibliographystyle{{{STYLE}}}\n"
    )
    _bash(
        project,
        str(MODULES / "apply_citation_style.sh"),
        SCITEX_WRITER_CITATION_STYLE=style,
    )
    return path.read_text()


def test_the_name_of_a_style_starts_nothing(project):
    # Arrange
    style = STYLE
    # Act
    _style_applied(project, style)
    # Assert
    assert not (project / "marker").exists()


def test_a_style_of_the_file_is_switched_on(project):
    # Arrange
    style = "plainnat"
    # Act
    text = _style_applied(project, style)
    # Assert
    assert text.splitlines()[:2] == [
        "% \\bibliographystyle{unsrtnat}",
        "\\bibliographystyle{plainnat} % by author",
    ]


def test_a_style_that_is_not_in_the_file_is_added(project):
    # Arrange
    style = "IEEEtran"
    # Act
    text = _style_applied(project, style)
    # Assert
    assert text.splitlines()[-1] == "\\bibliographystyle{IEEEtran}"


# -- Python finds installed modules only -----------------------------------------


def test_the_engine_is_not_looked_for_in_the_project(project):
    # Arrange
    _planted(project, "scitex_writer")
    # Act
    _bash(project, str(MODULES / "run_python_pipeline.sh"), "tables")
    # Assert
    assert not (project / "marker").exists()


def test_the_engine_is_found(project):
    # Arrange
    _planted(project, "scitex_writer")
    # Act
    done = _bash(
        project,
        str(MODULES / "run_python_pipeline.sh"),
        "tables",
        "true",
        PYTHONPATH=os.environ.get("PYTHONPATH", ""),  # may be where the package is
    )
    # Assert
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-2000:]


@needs_yq
@pytest.mark.parametrize("name", ["cv2", "numpy", "bibtexparser"])
def test_a_dependency_is_not_looked_for_in_the_project(project, name):
    # Arrange
    _planted(project, name)
    # Act
    _bash(project, str(MODULES / "check_dependancy_commands.sh"))
    # Assert
    assert not (project / "marker").exists()


@pytest.mark.parametrize("entry", ["", ".", "lib", "{project}", "{project}/lib"])
def test_a_python_path_in_the_project_is_left_out(project, entry):
    # Arrange
    folders = f"{entry.format(project=project)}:/srv/site"
    text = f'source "{MODULES / "confine.src"}"; printf %s "$PYTHONPATH"'
    # Act
    done = _bash(project, "-c", text, PYTHONPATH=folders)
    # Assert
    assert done.stdout == "/srv/site"


def test_the_library_command_is_not_looked_for_in_the_project(project):
    # Arrange
    from scitex_writer._ports.scholar_cli import _RUN_INSTALLED

    _planted(project, "runpy")
    # Act
    subprocess.run(
        [sys.executable, "-c", _RUN_INSTALLED, "json.tool", "--help"],
        cwd=project,
        capture_output=True,
        timeout=60,
    )
    # Assert
    assert not (project / "marker").exists()


# -- git ------------------------------------------------------------------------

SHELL_GIT = f'source "{MODULES / "confine.src"}"; stxw_git "$@"'
SERVER = {"SCITEX_WRITER_CONFINE_LINKS": "refuse"}
PERSON = {"SCITEX_WRITER_CONFINE_LINKS": "allow"}
#: Settings of a project that name a program, and what makes git use them.
NAMED = {
    "core.fsmonitor": ["diff", "--quiet", "HEAD"],
    "filter.any.clean": ["diff", "--quiet", "HEAD"],
    "filter.any.process": ["add", "paper.tex"],
    "diff.external": ["diff", "HEAD"],
    "diff.any.command": ["diff", "HEAD"],
    "diff.any.textconv": ["diff", "HEAD"],
    "gpg.program": ["commit", "-qam", "second"],
}


@pytest.fixture
def repository(project) -> Path:
    """The project under git: one commit, then a change in the paper."""

    def run(*args):
        subprocess.run(["git", *args], cwd=project, check=True, capture_output=True)

    (project / ".gitattributes").write_text("*.tex filter=any diff=any\n")
    (project / "paper.tex").write_text("one\n")
    run("init", "-q")
    run("config", "user.name", "a")
    run("config", "user.email", "a@b.invalid")
    run("add", "-A")
    run("commit", "-qm", "first")
    (project / "paper.tex").write_text("two\n")
    return project


def _name(repository: Path, key: str) -> None:
    """Let the project's git settings name a program that makes the marker."""
    program = repository.parent / "bin" / "named"
    program.write_text(f"#!/bin/bash\n: >{repository}/marker\ncat\n")
    program.chmod(0o755)
    settings = {key: str(program)}
    if key == "gpg.program":
        settings["commit.gpgSign"] = "true"
    for name, value in settings.items():
        subprocess.run(["git", "config", name, value], cwd=repository, check=True)


def _python_git(repository: Path, *args: str, **more) -> subprocess.CompletedProcess:
    """The package's own way to start git, in a process of its own."""
    code = (
        "import sys; from scitex_writer._utils._git_run import run_git; "
        "sys.exit(run_git(sys.argv[1:], '.', stdin=-3).returncode)"
    )
    source = os.pathsep.join(p for p in sys.path if p)
    return subprocess.run(
        [sys.executable, "-c", code, *args],
        cwd=repository,
        env=_environment(repository, PYTHONPATH=source, **more),
        capture_output=True,
        text=True,
        timeout=60,
    )


@pytest.mark.parametrize("key", NAMED)
def test_on_a_server_the_shell_starts_no_program_of_the_project(repository, key):
    # Arrange
    _name(repository, key)
    # Act
    _bash(repository, "-c", SHELL_GIT, "git", *NAMED[key], **SERVER)
    # Assert
    assert not (repository / "marker").exists()


@pytest.mark.parametrize("key", NAMED)
def test_on_a_server_the_package_starts_no_program_of_the_project(repository, key):
    # Arrange
    _name(repository, key)
    # Act
    _python_git(repository, *NAMED[key], **SERVER)
    # Assert
    assert not (repository / "marker").exists()


def _shell_git(cwd, *args, **env):
    return _bash(cwd, "-c", SHELL_GIT, "git", *args, **env)


@pytest.mark.parametrize("start_git", [_shell_git, _python_git])
def test_on_a_server_a_commit_runs_no_hook_of_the_project(repository, start_git):
    # Arrange
    hook = repository / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/bash\n: >marker\n")
    hook.chmod(0o755)
    # Act
    start_git(repository, "commit", "-qam", "second", **SERVER)
    # Assert
    assert not (repository / "marker").exists()


def test_on_a_server_a_commit_is_still_made(repository):
    # Arrange
    _name(repository, "gpg.program")
    # Act
    _python_git(repository, "commit", "-qam", "second", **SERVER)
    # Assert
    log = subprocess.run(
        ["git", "log", "--format=%s"], cwd=repository, capture_output=True, text=True
    )
    assert log.stdout.split() == ["second", "first"]


@pytest.mark.parametrize("key", ["diff.external", "diff.any.command"])
def test_a_comparison_is_gits_own_for_a_person_too(repository, key):
    # Arrange
    _name(repository, key)
    # Act
    done = _bash(repository, "-c", SHELL_GIT, "git", "diff", "HEAD", **PERSON)
    # Assert
    assert "+two" in done.stdout


@pytest.mark.parametrize("start_git", [_shell_git, _python_git])
def test_a_person_keeps_the_filters_of_the_project(repository, start_git):
    # Arrange
    _name(repository, "filter.any.clean")
    # Act
    start_git(repository, "add", "paper.tex", **PERSON)
    # Assert
    assert (repository / "marker").exists()


def test_the_shell_and_the_package_use_the_same_settings(project):
    # Arrange
    from scitex_writer._utils._git_run import SERVER_SETTINGS

    show = (
        f'source "{MODULES / "confine.src"}"; '
        'for ((i = 0; i < GIT_CONFIG_COUNT; i++)); do '
        'k="GIT_CONFIG_KEY_$i"; v="GIT_CONFIG_VALUE_$i"; echo "${!k}=${!v}"; done'
    )
    # Act
    done = _bash(project, "-c", show, **SERVER)
    # Assert
    fixed = [line for line in done.stdout.splitlines() if line[:7] != "filter."]
    assert fixed == [f"{k}={v}" for k, v in SERVER_SETTINGS]


@pytest.mark.parametrize("ref", ["--output=marker", "-p"])
def test_a_reference_is_never_an_option(repository, ref):
    # Arrange
    from scitex_writer._dataclasses.core._DocumentSection import DocumentSection

    section = DocumentSection(repository / "paper.tex", git_root=repository)
    # Act
    answers = (section.diff(ref), section.diff_between(ref, "HEAD"), section.checkout(ref))
    # Assert
    assert (answers, (repository / "marker").exists()) == (("", "", False), False)


# -- latexmk ----------------------------------------------------------------------


@needs_yq
@pytest.mark.parametrize("name", [".latexmkrc", "latexmkrc"])
@pytest.mark.skipif(shutil.which("latexmk") is None, reason="needs latexmk")
def test_latexmk_does_not_read_the_projects_own_file(project, name):
    # Arrange
    (project / name).write_text("system('touch marker');\n")
    (project / "a.tex").write_text(
        "\\documentclass{article}\\begin{document}a\\end{document}\n"
    )
    text = f'source "{MODULES}/engines/compile_latexmk.sh"; compile_with_latexmk "$1"'
    # Act
    _bash(project, "-c", text, "paper", "./a.tex")
    # Assert
    assert not (project / "marker").exists()


# EOF
