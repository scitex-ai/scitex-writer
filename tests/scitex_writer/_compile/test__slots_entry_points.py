#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A server with compile places: no way to compile starts an engine there.

The entry points are those of ``test__turned_off.py``. The host's engine
(scripts, ``latexmk`` and ``latexdiff`` first on PATH) writes ``started`` when
any of it runs. The compile place is a real worker process with an engine of
its own, which writes ``placed``: so each way is seen to go there, or to say
plainly that it is not available.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import scitex_writer
from scitex_writer._compile._slot_words import NOT_IN_A_PLACE
from scitex_writer._compile._turned_off import (
    COMPILE_OFF_ENV,
    COMPILE_SLOTS_ENV,
    EngineStaysOut,
    compiling_is_off,
)
from scitex_writer._utils._latexmk import compile_tex

from ._slot_support import new_slot, workers, write_script
from .test__turned_off import (  # noqa: F401 -- fixtures and the list of ways
    ENTRY_POINTS,
    SECTION,
    SHELL_COMMANDS,
    _post,
    _run_shell,
    environ,
    project,
    started,
)

REPO = Path(__file__).resolve().parents[3]
#: What needs this process: the project's history, or a folder outside.
REFUSED = {
    name for name in ENTRY_POINTS if name.rpartition("-")[2] in ("diff", "export")
}
#: The public API has its own workers; they follow the switch alone.
OWN_WORKERS = {"rest-worker"}
PLACED = sorted(set(ENTRY_POINTS) - REFUSED - OWN_WORKERS)

#: These start the package in a Python of their own that reads no PYTHONPATH.
#: Where only PYTHONPATH holds what the package needs, they cannot run.
OWN_PYTHON = {"cli-content", "mcp-content", "python-content", "python-article"}
OWN_PYTHON |= {"editor-preview"}


def _alone_it_finds_the_package() -> bool:
    code = "import sys; sys.path.insert(0, sys.argv[1]); import scitex_writer._compile"
    package = Path(scitex_writer.__file__).parents[1]
    command = [sys.executable, "-I", "-c", code, str(package)]
    return subprocess.run(command, capture_output=True).returncode == 0


needs_own_python = pytest.mark.skipif(
    not _alone_it_finds_the_package(),
    reason="what the package needs is only on PYTHONPATH here",
)

PDF = b"%PDF-1.4\n1 0 obj<</Type/Page>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"
COMPILE = """#!/bin/bash
echo "compile $*" >>"{record}"
case "$1" in
    manuscript) cp "{pdf}" "$PROJECT_ROOT/01_manuscript/manuscript.pdf" ;;
    supplementary) cp "{pdf}" "$PROJECT_ROOT/02_supplementary/supplementary.pdf" ;;
    revision) cp "{pdf}" "$PROJECT_ROOT/03_revision/revision.pdf" ;;
esac
"""
CONTENT = """#!/bin/bash
echo content >>"{record}"
while [ $# -gt 0 ]; do
    case "$1" in
        --tex-file) tex="$2" ;;
    esac
    shift
done
cp "{pdf}" "${{tex%.tex}}.pdf"
echo "This is a log" >"${{tex%.tex}}.log"
"""


@pytest.fixture
def placed(tmp_path_factory, started, environ):  # noqa: F811
    """The file the compile place's engine writes to; its place is configured."""
    root = tmp_path_factory.mktemp("place")
    record, pdf, engine = root / "placed.txt", root / "made.pdf", root / "engine"
    pdf.write_bytes(PDF)
    names = {"record": record, "pdf": pdf}
    write_script(engine / "compile.sh", COMPILE.format(**names))
    write_script(engine / "scripts/shell/compile_content.sh", CONTENT.format(**names))
    shutil.copytree(REPO / "scripts/python", engine / "scripts/python")
    (engine / "_compile").mkdir()
    rule = Path(scitex_writer.__file__).parent / "_compile/_confine.py"
    shutil.copy(rule, engine / "_compile")
    slot = new_slot(root / "slot")
    saved = {name: environ.pop(name, None) for name in ("SCITEX_WRITER_ENGINE_ROOT",)}
    with workers(slot, engine, root / "work"):
        environ.update({k: v for k, v in saved.items() if v})
        environ[COMPILE_SLOTS_ENV] = str(slot)
        yield record


@pytest.mark.parametrize(
    "name",
    [
        pytest.param(name, marks=needs_own_python) if name in OWN_PYTHON else name
        for name in PLACED
    ],
)
@pytest.mark.parametrize("switch", ["", "1"], ids=["switch-unset", "switch-set"])
def test_the_engine_runs_in_the_place_and_never_here(
    name,
    switch,
    project,  # noqa: F811
    started,  # noqa: F811
    placed,
    environ,  # noqa: F811
):
    # Arrange
    environ[COMPILE_OFF_ENV] = switch
    # Act
    ENTRY_POINTS[name](project)
    # Assert
    assert (started.exists(), placed.exists()) == (False, True)


@pytest.mark.parametrize("name", sorted(REFUSED))
def test_what_cannot_run_in_a_place_starts_nothing(
    name,
    project,  # noqa: F811
    started,  # noqa: F811
    placed,
):
    # Arrange
    start = ENTRY_POINTS[name]
    # Act
    start(project)
    # Assert
    assert (started.exists(), placed.exists()) == (False, False)


@pytest.mark.parametrize("name", ["python-diff", "python-export"])
def test_and_says_so_plainly(name, project, placed):  # noqa: F811
    # Arrange
    # Act
    answer = ENTRY_POINTS[name](project)
    # Assert
    assert (answer["reason"], "not available on this server" in answer["error"]) == (
        NOT_IN_A_PLACE,
        True,
    )


def test_an_archive_copy_is_refused_the_same_way(project, placed):  # noqa: F811
    # Arrange
    from scitex_writer import compile as api

    # Act
    answer = api.archive(str(project))
    # Assert
    assert answer["reason"] == NOT_IN_A_PLACE


def test_the_public_api_stays_off_with_the_switch(
    project,  # noqa: F811
    started,  # noqa: F811
    placed,
    environ,  # noqa: F811
):
    # Arrange
    environ[COMPILE_OFF_ENV] = "1"
    # Act
    ENTRY_POINTS["rest-worker"](project)
    # Assert
    assert not started.exists()


def test_the_last_check_stops_an_engine_nobody_asked_about(
    project,  # noqa: F811
    placed,
    tmp_path,
):
    # Arrange
    tex = project / "01_manuscript/manuscript.tex"
    # Act
    # Assert
    with pytest.raises(EngineStaysOut):
        compile_tex(tex, tmp_path / "out", project_root=project)


@pytest.mark.parametrize("name", sorted(SHELL_COMMANDS))
def test_the_shell_scripts_refuse_where_places_are_named(name, tmp_path):
    # Arrange
    command = SHELL_COMMANDS[name]
    # Act
    done = _run_shell(tmp_path, *command, **{COMPILE_SLOTS_ENV: "/slots/1"})
    # Assert
    assert (done.returncode, list(tmp_path.iterdir())) == (69, [])


@pytest.mark.parametrize("doc_type", ["manuscript", "supplementary", "revision"])
def test_a_script_is_given_only_options_it_has(doc_type, project, placed):  # noqa: F811
    # Arrange
    script = REPO / f"scripts/shell/compile_{doc_type}.sh"
    parser = script.read_text().split("parse_arguments()", 1)[1].split("esac", 1)[0]
    # Act
    ENTRY_POINTS[f"python-{doc_type}"](project)
    # Assert
    given = placed.read_text().splitlines()[-1].split()[2:]
    unknown = [o for o in given if f"{o.replace('_', '-')})" not in parser]
    assert unknown == []


# --- what comes of it ---------------------------------------------------------


@pytest.mark.parametrize("name", ["python-manuscript", "mcp-manuscript"])
def test_the_paper_has_its_pdf(name, project, placed):  # noqa: F811
    # Arrange
    made = project / "01_manuscript/manuscript.pdf"
    # Act
    ENTRY_POINTS[name](project)
    # Assert
    assert made.read_bytes() == PDF


@needs_own_python
def test_the_preview_has_its_pdf(project, placed):  # noqa: F811
    # Arrange
    # Act
    answer = ENTRY_POINTS["editor-preview"](project)
    # Assert
    made = project / f".preview/section-{answer['preview_id']}.pdf"
    assert (answer["success"], made.read_bytes()) == (True, PDF)


def test_the_log_says_that_no_comparison_is_made(project, placed):  # noqa: F811
    # Arrange
    # Act
    answer = ENTRY_POINTS["editor-manuscript"](project)
    # Assert
    assert "no comparison with an earlier version" in answer["log"]


def test_the_page_offers_its_buttons_although_the_switch_is_set(
    project,  # noqa: F811
    placed,
    environ,  # noqa: F811
):
    # Arrange
    environ[COMPILE_OFF_ENV] = "1"
    # Act
    off = compiling_is_off()
    # Assert
    assert off is False


def test_a_preview_nobody_took_says_whose_fault_it_is(
    project,  # noqa: F811
    tmp_path_factory,
    environ,  # noqa: F811
):
    # Arrange: a place without a worker, for long.
    slot = new_slot(tmp_path_factory.mktemp("empty") / "slot")
    os.utime(slot / "out", (0, 0))
    environ[COMPILE_SLOTS_ENV] = str(slot)
    # Act
    answer = ENTRY_POINTS["editor-preview"](project)
    # Assert
    assert (
        answer["failure"]["reason"],
        "our fault" in answer["failure"]["next_step"],
    ) == (
        "compile-place-down",
        True,
    )


def test_a_preview_no_engine_saw_lists_no_error_of_the_text(
    project,  # noqa: F811
    tmp_path_factory,
    environ,  # noqa: F811
):
    # Arrange
    slot = new_slot(tmp_path_factory.mktemp("empty") / "slot")
    os.utime(slot / "out", (0, 0))
    environ[COMPILE_SLOTS_ENV] = str(slot)
    # Act
    answer = ENTRY_POINTS["editor-preview"](project)
    # Assert
    assert answer["diagnostics"]["items"] == []


def test_the_place_is_told_that_the_claims_are_rendered(
    project,  # noqa: F811
    placed,
    environ,  # noqa: F811
):  # noqa: F811
    # Arrange: no store is in reach, neither here nor there.
    environ["SCITEX_WRITER_CLAIMS_STORE"] = "unavailable"
    (project / "00_shared/claims.json").write_text(json.dumps({"claims": {}}))
    seen = project / "seen.txt"
    engine = placed.parent / "engine" / "compile.sh"
    engine.write_text('#!/bin/bash\nenv | grep PRERENDERED >"$PROJECT_ROOT/seen.txt"\n')
    # Act
    ENTRY_POINTS["python-manuscript"](project)
    # Assert
    assert seen.read_text().startswith("SCITEX_WRITER_CLAIMS_PRERENDERED_SHA256=")


def test_the_status_tells_the_place_in_the_queue(
    project,  # noqa: F811
    tmp_path,
    environ,  # noqa: F811
):
    # Arrange
    from django.test import RequestFactory

    from scitex_writer._compile._slot_queue import Ticket
    from scitex_writer._django.handlers.compile import handle_compile_status
    from scitex_writer._django.services import ProjectState

    slot = new_slot(tmp_path / "waiting-slot")
    line = slot / "in/.private/queue"
    line.mkdir(parents=True)
    environ[COMPILE_SLOTS_ENV] = str(slot)
    Ticket(line, "/somebody/else", "document", "manuscript")
    Ticket(line, project.resolve(), "document", "manuscript")
    request = RequestFactory().get("/api/compile/status")
    # Act
    status = json.loads(handle_compile_status(request, ProjectState(project)).content)
    # Assert
    assert (status["queue"], status["preview_queue"]) == (
        {"place": 2, "waiting": 2, "behind_own": False, "coming_back": True},
        None,
    )


def test_the_section_file_is_not_touched_by_its_preview(project, placed):  # noqa: F811
    # Arrange
    before = (project / SECTION).read_text()
    # Act
    ENTRY_POINTS["editor-preview"](project)
    # Assert
    assert (project / SECTION).read_text() == before


def _capture_preview_picture(placed, name):
    seen = placed.parent / "picture-seen"
    script = placed.parent / "engine/scripts/shell/compile_content.sh"
    original = script.read_text()
    test_engine = original.replace(
        f'cp "{placed.parent / "made.pdf"}"',
        f'cat "$(dirname "${{tex}}")/{name}" >"{seen}" || exit 1\n'
        f'cp "{placed.parent / "made.pdf"}"',
    )
    write_script(script, test_engine)
    return seen


@pytest.mark.parametrize(
    ("name", "figures", "expected"),
    [
        ("picture.png", None, b"workspace picture"),
        ("figures/measurements/picture.png", None, b"workspace picture"),
        ("figures/picture.png", {"picture.png": b"caller picture"}, b"caller picture"),
        ("figures/plot.v2.png", None, b"workspace picture"),
    ],
)
@needs_own_python
def test_the_preview_worker_receives_the_selected_picture(
    project,  # noqa: F811
    placed,
    name,
    figures,
    expected,
):
    # Arrange
    from scitex_writer._compile.content import compile_content

    source = project / name
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_bytes(b"workspace picture")
    seen = _capture_preview_picture(placed, name)
    # Act
    result = compile_content(
        rf"\includegraphics{{{name}}}", project_dir=str(project), figures=figures
    )
    # Assert
    assert (result.success, seen.read_bytes()) == (True, expected), result.message


@pytest.mark.parametrize(
    "name", ["figures/picture.png", "figures/measurements/picture.png"]
)
@needs_own_python
def test_the_preview_worker_receives_pictures_through_a_workspace_link(
    project,  # noqa: F811
    placed,
    name,
):
    # Arrange
    from scitex_writer._compile.content import compile_content

    (project / "measurements").mkdir()
    (project / "figures").symlink_to("measurements", target_is_directory=True)
    source = project / name
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_bytes(b"workspace picture")
    seen = _capture_preview_picture(placed, name)
    # Act
    result = compile_content(rf"\includegraphics{{{name}}}", project_dir=str(project))
    # Assert
    assert (result.success, seen.read_bytes()) == (True, b"workspace picture"), (
        result.message
    )


# EOF
