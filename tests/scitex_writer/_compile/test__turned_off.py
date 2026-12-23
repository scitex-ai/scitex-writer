#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_compile/test__turned_off.py

"""Compiling can be turned off on a server: no way to compile starts an engine.

``ENTRY_POINTS`` lists every way to start a compile. Each runs against a real
engine tree whose scripts (real processes) write their name to a file, with
``latexmk`` and ``latexdiff`` first on PATH doing the same. Turned off, the
file is never written; not turned off, the same call writes it, which shows
that the check can fail. The shell engine's own scripts are run as they are.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("django")
import django  # noqa: E402
from django.conf import settings  # noqa: E402

if not settings.configured:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "scitex_writer._django.settings")
    django.setup()
from django.test import RequestFactory  # noqa: E402

import scitex_writer  # noqa: E402
from scitex_writer._compile._event_log import read_events  # noqa: E402
from scitex_writer._compile._turned_off import (  # noqa: E402
    COMPILE_OFF_ENV,
    EXIT_COMPILE_OFF,
    TURNED_OFF_SENTENCE,
    compiling_is_off,
    says_turned_off,
)
from scitex_writer.workspace_layout import ENGINE_ROOT_ENV  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
SRC = Path(scitex_writer.__file__).resolve().parents[1]
SECTION = "01_manuscript/contents/abstract.tex"
DOC_TYPES = ("manuscript", "supplementary", "revision")
DIFF_CONFIG = (
    "paths:\n"
    '  doc_log_dir: "./01_manuscript/logs"\n'
    '  compiled_tex: "./01_manuscript/manuscript.tex"\n'
    '  compiled_pdf: "./01_manuscript/manuscript.pdf"\n'
    '  diff_tex: "./01_manuscript/manuscript_diff.tex"\n'
    '  diff_pdf: "./01_manuscript/manuscript_diff.pdf"\n'
    '  archive_dir: "./01_manuscript/archive"\n'
)


@pytest.fixture
def environ():
    """The process environment, put back afterwards."""
    saved = dict(os.environ)
    os.environ.pop(COMPILE_OFF_ENV, None)
    try:
        yield os.environ
    finally:
        os.environ.clear()
        os.environ.update(saved)


def _script(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)
    path.chmod(0o755)


@pytest.fixture
def started(valid_project, tmp_path_factory, environ):
    """The file every engine process writes its name to when it starts."""
    root = tmp_path_factory.mktemp("engine")
    record = root / "started.txt"
    note = f'#!/bin/bash\necho "$(basename "$0")" >>"{record}"\nexit 1\n'
    engine = root / "engine"
    shell = [f"scripts/shell/compile_{name}.sh" for name in (*DOC_TYPES, "content")]
    for name in ("compile.sh", "scripts/shell/export_arxiv.sh", *shell):
        _script(engine / name, note)
    _script(
        engine / "scripts/python/tex_snippet2full.py",
        f"open({str(record)!r}, 'a').write('tex_snippet2full.py\\n')\n"
        "raise SystemExit(1)\n",
    )
    for tool in ("latexmk", "latexdiff"):
        _script(root / "bin" / tool, note)
    environ["PATH"] = f"{root / 'bin'}{os.pathsep}{environ['PATH']}"
    environ[ENGINE_ROOT_ENV] = str(engine)
    return record


@pytest.fixture
def project(valid_project):
    """A workspace with a section and two committed versions of its TeX."""
    (valid_project / SECTION).write_text("A short abstract.\n")
    (valid_project / "config/config_manuscript.yaml").write_text(DIFF_CONFIG)

    def git(*args):
        subprocess.run(["git", "-C", str(valid_project), *args], check=True)

    git("init", "-q")
    git("config", "user.email", "tester@example.com")
    git("config", "user.name", "Tester")
    for text in ("one", "two"):
        (valid_project / "01_manuscript/manuscript.tex").write_text(
            f"\\documentclass{{article}}\\begin{{document}}{text}\\end{{document}}\n"
        )
        git("add", "-A")
        git("commit", "-q", "-m", text)
    return valid_project


# --- every way to start a compile --------------------------------------------


def _python_api(name, *args, **kwargs):
    def start(project):
        from scitex_writer import compile as api

        return getattr(api, name)(*args, project_dir=str(project), **kwargs)

    return start


def _runner(name):
    def start(project):
        from scitex_writer import _compile

        return getattr(_compile, f"compile_{name}")(project)

    return start


def _runner_with_live_log(project):
    from scitex_writer._compile import run_compile

    lines = []
    return run_compile("manuscript", project, log_callback=lines.append)


def _runner_async(project):
    from scitex_writer._compile._compile_async import compile_all_async

    return asyncio.run(compile_all_async(project))


def _export(project):
    from scitex_writer import export

    return export.manuscript(str(project))


def _article(project):
    from scitex_writer import compile as api

    return api.content("Hello", name="article", latex_program="xelatex")


def _mcp(tool, **arguments):
    def start(project):
        from scitex_writer._mcp_server import mcp

        if "latex_content" not in arguments:
            arguments["project_dir"] = str(project)
        return asyncio.run(mcp.call_tool(tool, arguments))

    return start


def _cli(*args):
    def start(project):
        command = [sys.executable, "-m", "scitex_writer", *args]
        # The release container keeps the dependencies in a folder named there.
        paths = filter(None, (str(SRC), os.environ.get("PYTHONPATH")))
        return subprocess.run(
            [str(project) if arg == "PROJECT" else arg for arg in command],
            input="Hello",
            capture_output=True,
            text=True,
            timeout=300,
            env={**os.environ, "PYTHONPATH": os.pathsep.join(paths)},
        )

    return start


def _post(path, body):
    return RequestFactory().post(
        path, data=json.dumps(body), content_type="application/json"
    )


def _editor_compile(doc_type):
    def start(project):
        from scitex_writer._django.handlers.compile import (
            handle_compile,
            handle_compile_status,
        )
        from scitex_writer._django.services import ProjectState

        state = ProjectState(project)
        handle_compile(_post("/api/compile", {"doc_type": doc_type}), state)
        deadline = time.monotonic() + 120
        while state._compiling and time.monotonic() < deadline:
            time.sleep(0.05)
        response = handle_compile_status(
            RequestFactory().get("/api/compile/status"), state
        )
        return json.loads(response.content)

    return start


def _editor_preview(project):
    from scitex_writer._django.handlers.preview import handle_section_preview
    from scitex_writer._django.services import ProjectState

    body = {"section_path": SECTION, "content": "Unsaved text."}
    response = handle_section_preview(
        _post("/api/preview", body), ProjectState(project)
    )
    return json.loads(response.content)


def _rest_worker(project):
    from scitex_writer._rest import _pool

    spool = project / "spool"
    now = _pool.iso(_pool.utcnow())
    record = {
        "id": "j" * 24,
        "owner": "o",
        "pool": "public",
        "priority_class": "public",
        "state": "queued",
        "main": "main.tex",
        "created_at": now,
        "updated_at": now,
        "wall_seconds": 60,
        "max_pages": 5,
        "max_pdf_bytes": 1000,
    }
    _pool.submit(spool, "public", record, [("main.tex", b"Hello")], None)
    subprocess.run(
        [sys.executable, "-I", _pool.__file__, "--spool", str(spool), "--once"],
        check=True,
        timeout=120,
    )
    return _pool.find_job(spool, record["id"])[1]


ENTRY_POINTS = {
    **{f"python-{d}": _python_api(d) for d in DOC_TYPES},
    "python-content": _python_api("content", "Hello"),
    "python-diff": _python_api("diff"),
    "python-export": _export,
    "python-article": _article,
    **{f"runner-{d}": _runner(d) for d in DOC_TYPES},
    "runner-live-log": _runner_with_live_log,
    "runner-async-all": _runner_async,
    **{f"mcp-{d}": _mcp(f"writer_compile_{d}") for d in DOC_TYPES},
    "mcp-content": _mcp("writer_compile_content", latex_content="Hello"),
    "mcp-diff": _mcp("writer_compile_diff"),
    "mcp-export": _mcp("writer_export_manuscript"),
    **{f"cli-{d}": _cli("compile", d, "-p", "PROJECT") for d in DOC_TYPES},
    "cli-content": _cli("compile", "content"),
    "cli-diff": _cli("compile", "diff", "-p", "PROJECT"),
    "cli-export": _cli("export", "manuscript", "PROJECT"),
    **{f"editor-{d}": _editor_compile(d) for d in DOC_TYPES},
    "editor-preview": _editor_preview,
    "rest-worker": _rest_worker,
}


@pytest.mark.parametrize("name", sorted(ENTRY_POINTS))
def test_no_entry_point_starts_an_engine_while_turned_off(
    name, project, started, environ
):
    # Arrange
    environ[COMPILE_OFF_ENV] = "1"
    # Act
    ENTRY_POINTS[name](project)
    # Assert
    assert not started.exists(), started.read_text()


@pytest.mark.parametrize("name", sorted(ENTRY_POINTS))
def test_the_same_entry_point_starts_an_engine_otherwise(name, project, started):
    # Arrange
    start = ENTRY_POINTS[name]
    # Act
    start(project)
    # Assert
    assert started.exists()


# --- the setting -------------------------------------------------------------


@pytest.mark.parametrize("value", ["", " ", "0", "false", "False", "no", "OFF"])
def test_these_values_mean_that_compiling_works(environ, value):
    # Arrange
    environ[COMPILE_OFF_ENV] = value
    # Act
    off = compiling_is_off()
    # Assert
    assert off is False


@pytest.mark.parametrize("value", ["1", "true", "yes", "until tomorrow"])
def test_any_other_value_turns_compiling_off(environ, value):
    # Arrange
    environ[COMPILE_OFF_ENV] = value
    # Act
    off = compiling_is_off()
    # Assert
    assert off is True


# --- what the refusal says ---------------------------------------------------


@pytest.mark.parametrize("name", ["python-manuscript", "python-diff", "python-export"])
def test_the_refusal_names_the_reason_and_the_exit_code(name, project, environ):
    # Arrange
    environ[COMPILE_OFF_ENV] = "1"
    # Act
    answer = ENTRY_POINTS[name](project)
    # Assert
    assert (answer["reason"], answer["exit_code"], answer["error"]) == (
        "turned-off",
        EXIT_COMPILE_OFF,
        TURNED_OFF_SENTENCE,
    )


@pytest.mark.parametrize("name", ["runner-manuscript", "python-content"])
def test_the_result_object_carries_the_sentence(name, project, environ):
    # Arrange
    environ[COMPILE_OFF_ENV] = "1"
    # Act
    result = ENTRY_POINTS[name](project)
    # Assert
    assert (result.success, result.exit_code, result.message) == (
        False,
        EXIT_COMPILE_OFF,
        TURNED_OFF_SENTENCE,
    )


@pytest.mark.parametrize("name", ["python-manuscript", "runner-manuscript"])
def test_the_event_log_holds_one_refusal(name, project, environ):
    # Arrange
    environ[COMPILE_OFF_ENV] = "1"
    # Act
    ENTRY_POINTS[name](project)
    # Assert
    assert [(e["kind"], e["reason"]) for e in read_events(project)] == [
        ("refusal", "turned-off")
    ]


def test_claims_that_cannot_be_rendered_do_not_hide_the_notice(project, environ):
    # Arrange
    (project / "00_shared/claims.json").write_text("{ not json")
    environ[COMPILE_OFF_ENV] = "1"
    # Act
    answer = ENTRY_POINTS["python-manuscript"](project)
    # Assert
    assert answer["reason"] == "turned-off"


@pytest.mark.parametrize("name", ["cli-manuscript", "cli-content", "cli-export"])
def test_the_command_line_prints_the_sentence_and_fails(name, project, environ):
    # Arrange
    environ[COMPILE_OFF_ENV] = "1"
    # Act
    done = ENTRY_POINTS[name](project)
    # Assert
    assert (done.returncode, TURNED_OFF_SENTENCE in done.stderr) == (1, True)


def test_a_queued_api_job_ends_with_the_sentence(project, environ):
    # Arrange
    environ[COMPILE_OFF_ENV] = "1"
    # Act
    job = _rest_worker(project)
    # Assert
    assert (job["state"], job["error"]["detail"], job["error"]["retryable"]) == (
        "failed",
        TURNED_OFF_SENTENCE,
        True,
    )


# --- an engine script that refuses by itself, without the setting ------------


@pytest.fixture
def refusing_engine(started):
    """The engine's start scripts answer with the sentence and exit 1."""
    engine = Path(os.environ[ENGINE_ROOT_ENV])
    for script in (engine / "compile.sh", *engine.glob("scripts/shell/*.sh")):
        _script(
            script, f'#!/bin/bash\necho "ERROR: {TURNED_OFF_SENTENCE}" >&2\nexit 1\n'
        )
    shutil.copytree(
        REPO / "scripts/python", engine / "scripts/python", dirs_exist_ok=True
    )
    # The document builder reads the confinement rule beside the engine.
    (engine / "_compile").mkdir()
    shutil.copy(SRC / "scitex_writer/_compile/_confine.py", engine / "_compile")
    return engine


@pytest.mark.parametrize("name", ["editor-manuscript", "editor-preview"])
def test_the_editor_reads_the_scripts_own_refusal(name, project, refusing_engine):
    # Arrange
    start = ENTRY_POINTS[name]
    # Act
    answer = start(project)
    # Assert
    assert answer["failure"]["title"] == (
        "Compiling is turned off on this server for now"
    )


@pytest.mark.parametrize("name", ["runner-manuscript", "runner-live-log"])
def test_the_runner_reads_the_scripts_own_refusal(name, project, refusing_engine):
    # Arrange
    start = ENTRY_POINTS[name]
    # Act
    result = start(project)
    # Assert
    assert result.message == TURNED_OFF_SENTENCE


def test_the_sentence_inside_another_line_is_no_refusal():
    # Arrange
    stderr = f"l.12 {TURNED_OFF_SENTENCE}"
    # Act
    refused = says_turned_off(stderr)
    # Assert
    assert refused is False


# --- the shell engine as it ships --------------------------------------------

SHELL_COMMANDS = {
    "compile.sh": ["compile.sh", "manuscript"],
    "compile.sh-watch": ["compile.sh", "-m", "-w"],
    "compile.sh-all": ["compile.sh", "all"],
    **{d: [f"scripts/shell/compile_{d}.sh"] for d in DOC_TYPES},
    "content": [
        "scripts/shell/compile_content.sh",
        "--tex-file",
        "main.tex",
        "--output-dir",
        ".",
    ],
    "export": ["scripts/shell/export_arxiv.sh"],
    "watch": ["scripts/shell/watch_compile.sh"],
}


def _run_shell(project, *command, **env):
    base = {k: v for k, v in os.environ.items() if k != ENGINE_ROOT_ENV}
    return subprocess.run(
        ["bash", str(REPO / command[0]), *command[1:]],
        cwd=project,
        env={
            **base,
            "SCITEX_WRITER_PROJECT_ROOT": str(project),
            "PROJECT_ROOT": str(project),
            **env,
        },
        capture_output=True,
        text=True,
        timeout=60,
    )


@pytest.mark.parametrize("name", sorted(SHELL_COMMANDS))
def test_every_start_script_refuses_with_one_line(name, tmp_path):
    # Arrange
    command = SHELL_COMMANDS[name]
    # Act
    done = _run_shell(tmp_path, *command, SCITEX_WRITER_COMPILE_OFF="1")
    # Assert
    assert (done.returncode, done.stdout, done.stderr) == (
        EXIT_COMPILE_OFF,
        "",
        f"ERROR: {TURNED_OFF_SENTENCE}\n",
    )


@pytest.mark.parametrize("name", sorted(SHELL_COMMANDS))
def test_a_refusing_start_script_writes_nothing(name, tmp_path):
    # Arrange
    command = SHELL_COMMANDS[name]
    # Act
    _run_shell(tmp_path, *command, SCITEX_WRITER_COMPILE_OFF="1")
    # Assert
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("value", ["", "0", "false", "no", "Off"])
def test_a_start_script_goes_on_with_these_values(value, tmp_path):
    # Arrange
    command = SHELL_COMMANDS["content"]
    # Act
    done = _run_shell(tmp_path, *command, SCITEX_WRITER_COMPILE_OFF=value)
    # Assert
    assert "TeX file not found" in done.stderr


@pytest.mark.parametrize(
    "script",
    [
        "compile.sh",
        *(
            f"scripts/shell/{n}"
            for n in ("compile_manuscript.sh", "compile_content.sh", "export_arxiv.sh")
        ),
    ],
)
def test_help_is_still_shown_while_turned_off(script, tmp_path):
    # Arrange
    # Act
    done = _run_shell(tmp_path, script, "--help", SCITEX_WRITER_COMPILE_OFF="1")
    # Assert
    assert (done.returncode, Path(script).name in done.stdout) == (0, True)


# --- the editor's requests ---------------------------------------------------


@pytest.mark.parametrize("value,expected", [("1", True), ("0", False)])
def test_project_info_tells_the_page(value, expected, project, environ):
    # Arrange
    from scitex_writer._django.handlers.core import handle_project_info
    from scitex_writer._django.services import ProjectState

    environ[COMPILE_OFF_ENV] = value
    request = RequestFactory().get("/api/project-info")
    # Act
    info = json.loads(handle_project_info(request, ProjectState(project)).content)
    # Assert
    assert info["compile_off"] is expected


def test_asking_for_an_existing_preview_never_compiles(project, started):
    # Arrange
    from scitex_writer._django.handlers.preview import handle_section_preview
    from scitex_writer._django.services import ProjectState

    body = {"section_path": SECTION, "content": "New text.", "existing_only": True}
    # Act
    handle_section_preview(_post("/api/preview", body), ProjectState(project))
    # Assert
    assert not started.exists()


# EOF
