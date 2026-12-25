#!/usr/bin/env python3
# File: tests/scitex_writer/test_writer_workspace_lookup.py

"""Every command finds the writer folder from the project folder.

The paper of a project lies in ``<project>/.scitex/writer``. A command that is
given ``<project>`` reads and writes there, never beside it.
"""

import asyncio
import os
import subprocess
import sys
from pathlib import Path

import pytest

from scitex_writer import bib, figures, tables
from scitex_writer.workspace_layout import resolve_workspace

_SRC = Path(__file__).resolve().parents[2] / "src"
_TABLES = "01_manuscript/contents/tables/caption_and_media"
_FIGURES = "01_manuscript/contents/figures/caption_and_media"
_BIB = "00_shared/bib_files"
_CSV = "k,v\nx,1\n"
_ENTRY = "@article{Roe2019,\n  title = {A title},\n}"


def _workspace(root: Path) -> Path:
    """The writer folder of an invented project at ``root``."""
    workspace = root / ".scitex" / "writer"
    for folder in (_TABLES, _FIGURES, _BIB, "config"):
        (workspace / folder).mkdir(parents=True)
    (workspace / "01_manuscript/base.tex").write_text("Text.\n", encoding="utf-8")
    config = workspace / "config/config_manuscript.yaml"
    config.write_text("overflow:\n  level: warn\n", encoding="utf-8")
    (workspace / _TABLES / "01_first.csv").write_text(_CSV, encoding="utf-8")
    (workspace / _TABLES / "01_first.tex").write_text("\\caption{A.}\n", encoding="utf-8")
    return workspace


@pytest.fixture
def project(tmp_path):
    root = tmp_path.resolve() / "project"
    _workspace(root)
    return root


def _outside(root: Path) -> list:
    """What lies in the project beside the writer folder."""
    return sorted(path.name for path in root.iterdir() if path.name != ".scitex")


def _put(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _left_over(root: Path) -> Path:
    """A table and an entry beside the writer folder, as 2.63.0 wrote them."""
    _put(root / _TABLES / "07_lost.csv", _CSV)
    _put(root / _BIB / "custom.bib", _ENTRY)
    return root


def _run(*arguments, cwd: Path, rule: str = "off"):
    """The command line in a process of its own."""
    env = {**os.environ, "PYTHONPATH": str(_SRC), "SCITEX_WRITER_MEDIA_PROVENANCE": rule}
    command = [sys.executable, "-m", "scitex_writer", *map(str, arguments)]
    return subprocess.run(
        command, cwd=cwd, env=env, capture_output=True, text=True, timeout=120
    )


# --- the functions -------------------------------------------------------------


def test_an_added_table_goes_to_the_writer_folder(project):
    # Arrange
    wanted = project / ".scitex/writer" / _TABLES / "02_new.csv"
    # Act
    tables.add(str(project), "02_new", _CSV, "New.")
    # Assert
    assert (wanted.is_file(), _outside(project)) == (True, [])


def test_an_added_figure_goes_to_the_writer_folder(project, tmp_path):
    # Arrange
    picture = tmp_path / "plot.png"
    picture.write_bytes(b"picture")
    # Act
    figures.add(str(project), "02_new", str(picture), "New.")
    # Assert
    wanted = project / ".scitex/writer" / _FIGURES / "02_new.png"
    assert (wanted.is_file(), _outside(project)) == (True, [])


def test_an_added_entry_goes_to_the_writer_folder(project):
    # Arrange
    wanted = project / ".scitex/writer" / _BIB / "custom.bib"
    # Act
    bib.add(str(project), _ENTRY)
    # Assert
    assert (wanted.is_file(), _outside(project)) == (True, [])


def test_archiving_a_table_that_is_not_there_makes_no_folder(project):
    # Arrange
    name = "09_none"
    # Act
    tables.archive(str(project), name)
    # Assert
    assert _outside(project) == []


def test_a_folder_that_holds_no_paper_is_refused(tmp_path):
    # Arrange
    folder = tmp_path / "empty"
    folder.mkdir()
    # Act
    answer = tables.add(str(folder), "01_new", _CSV, "New.")
    # Assert
    assert (answer["success"], list(folder.iterdir())) == (False, [])


# --- the command line ------------------------------------------------------------


@pytest.mark.parametrize("given", ["cwd", "option"])
@pytest.mark.parametrize(
    "command",
    [
        ("tables", "list"),
        ("tables", "archive", "09_none", "-y"),
        ("figures", "archive", "09_none", "-y"),
        ("bib", "list-files"),
        ("bib", "add", _ENTRY, "-y"),
        ("check-references",),
        ("clean-artifacts",),
    ],
    ids=lambda command: "-".join(command[:2]),
)
def test_a_command_answers_as_in_the_writer_folder(project, tmp_path, command, given):
    # Arrange
    other = tmp_path.resolve() / "other"
    workspace = _workspace(other)
    wanted = _run(*command, cwd=workspace)
    at, more = (project, ()) if given == "cwd" else (tmp_path, ("-p", project))
    # Act
    got = _run(*command, *more, cwd=at)
    # Assert
    said = got.returncode, got.stdout.replace(str(project), str(other)), _outside(project)
    assert said == (wanted.returncode, wanted.stdout, [])


def test_a_csv_file_that_is_missing_is_an_error(project):
    # Arrange
    command = ("tables", "add", "02_new", "nothing.csv", "New.", "-y")
    # Act
    done = _run(*command, cwd=project / ".scitex/writer")
    # Assert
    assert (done.returncode, "CSV file not found: nothing.csv" in done.stderr) == (1, True)


# --- the tools of an agent ---------------------------------------------------------


@pytest.fixture
def server():
    fastmcp = pytest.importorskip("fastmcp")
    from scitex_writer._mcp.tools import register_all_tools

    mcp = fastmcp.FastMCP("writer")
    register_all_tools(mcp)
    return mcp


def _call(server, tool: str, **arguments) -> dict:
    return asyncio.run(server.call_tool(tool, arguments)).structured_content


def test_the_table_tool_writes_into_the_writer_folder(server, project):
    # Arrange
    new = {"name": "02_new", "csv_content": _CSV, "caption": "New."}
    # Act
    answer = _call(server, "writer_tables_add", project_dir=str(project), **new)
    # Assert
    assert (".scitex/writer/" in answer["csv_path"], _outside(project)) == (True, [])


def test_a_tool_names_left_over_files_in_its_first_answer_only(server, project):
    # Arrange
    _left_over(project)
    # Act
    answers = [
        _call(server, "writer_tables_list", project_dir=str(project)) for _ in range(2)
    ]
    # Assert
    told = ["07_lost.csv" in "".join(a.get("notices", [])) for a in answers]
    assert told == [True, False]


# --- files in both places ----------------------------------------------------------


def test_left_over_shared_files_do_not_hide_the_paper(project):
    # Arrange
    _left_over(project)
    # Act
    found = resolve_workspace(project)
    # Assert
    assert found == project / ".scitex/writer"


def test_a_project_with_its_paper_at_the_top_keeps_it(project):
    # Arrange
    _left_over(project)
    _put(project / "01_manuscript/base.tex", "Text.\n")
    # Act
    found = resolve_workspace(project)
    # Assert
    assert found == project


def test_a_folder_of_run_data_is_not_taken_for_the_paper(tmp_path):
    # Arrange: a paper at the top, and what a compile noted under .scitex/writer
    _put(tmp_path / "01_manuscript/base.tex", "Text.\n")
    _put(tmp_path / ".scitex/writer/runtime/builds/builds.json", "{}")
    # Act
    found = resolve_workspace(tmp_path)
    # Assert
    assert found == tmp_path


def test_a_command_names_the_left_over_files_once(project):
    # Arrange
    _left_over(project)
    # Act
    done = _run("tables", "list", cwd=project)
    # Assert
    said = done.stdout + done.stderr
    lost = [project / _TABLES / "07_lost.csv", project / _BIB / "custom.bib"]
    assert [said.count(f"  {path}\n") for path in lost] == [1, 1]


def test_a_command_moves_no_left_over_file(project):
    # Arrange
    _left_over(project)
    # Act
    _run("tables", "list", cwd=project)
    # Assert
    kept = (project / _TABLES / "07_lost.csv").read_text(encoding="utf-8")
    brought = (project / ".scitex/writer" / _TABLES / "07_lost.csv").exists()
    assert (kept, brought) == (_CSV, False)


def test_the_given_command_brings_the_files_over(project):
    # Arrange
    from scitex_writer.workspace_layout import misplaced_files, misplaced_notice

    line = next(
        line
        for line in misplaced_notice(_left_over(project)).splitlines()
        if line.startswith("To bring them over: ")
    )
    # Act
    subprocess.run(line.split(": ", 1)[1], shell=True, check=True, timeout=30)
    # Assert
    assert misplaced_files(project) == []


def test_the_given_command_brings_only_the_named_files(project):
    # Arrange
    from scitex_writer.workspace_layout import misplaced_notice

    _put(_left_over(project) / "01_manuscript/contents/notes.txt", "Mine.")
    line = next(
        line
        for line in misplaced_notice(project).splitlines()
        if line.startswith("To bring them over: ")
    )
    # Act
    subprocess.run(line.split(": ", 1)[1], shell=True, check=True, timeout=30)
    # Assert
    workspace = project / ".scitex/writer"
    names = (f"{_TABLES}/07_lost.csv", "01_manuscript/contents/notes.txt")
    assert [(workspace / name).exists() for name in names] == [True, False]


def test_a_name_that_is_taken_is_named_and_gets_no_copy_command(project):
    # Arrange
    from scitex_writer.workspace_layout import misplaced_notice

    _put(project / _TABLES / "01_first.csv", "k,v\nother,2\n")
    # Act
    said = misplaced_notice(project)
    # Assert
    assert ("compare them by hand" in said, "cp -n" in said) == (True, False)


def test_an_empty_folder_says_which_command_makes_a_project(tmp_path):
    # Arrange
    folder = tmp_path
    # Act
    answer = tables.add(str(folder), "01_new", _CSV, "New.")
    # Assert
    assert "scitex-writer create-project" in answer["error"]


# --- what is added passes the compile ------------------------------------------------


@pytest.fixture
def made(project):
    """A file that the author's code wrote."""
    path = project / "scripts" / "made.csv"
    _put(path, _CSV)
    return path


def test_a_table_from_scripts_is_linked_not_copied(project, made):
    # Arrange
    entry = project / ".scitex/writer" / _TABLES / "02_new.csv"
    # Act
    _run("tables", "add", "02_new", made, "New.", "-y", cwd=project)
    # Assert
    assert (entry.is_symlink(), entry.resolve()) == (True, made.resolve())


def test_content_that_differs_from_its_source_is_kept_as_a_copy(project, made):
    # Arrange
    content = "k,v\nx,2\n"
    # Act
    answer = tables.add(str(project), "02_new", content, "New.", source=str(made))
    # Assert
    entry = Path(answer["csv_path"])
    found = entry.is_symlink(), entry.read_text(encoding="utf-8"), "differs from" in answer.get("warning", "")
    assert found == (False, content, True)


def test_other_line_ends_do_not_count_as_a_difference(project, made):
    # Arrange
    content = _CSV.replace("\n", "\r\n")
    # Act
    answer = tables.add(str(project), "02_new", content, "New.", source=str(made))
    # Assert
    assert Path(answer["csv_path"]).is_symlink()


def test_a_figure_from_scripts_is_linked_not_copied(project):
    # Arrange
    picture = project / "scripts" / "plot.png"
    _put(picture, "picture")
    # Act
    figures.add(str(project), "02_new", str(picture), "New.")
    # Assert
    entry = project / ".scitex/writer" / _FIGURES / "02_new.png"
    assert (entry.is_symlink(), entry.resolve()) == (True, picture.resolve())


def test_the_link_holds_when_the_project_is_moved(project, made, tmp_path):
    # Arrange
    tables.add(str(project), "02_new", _CSV, "New.", source=str(made))
    # Act
    moved = project.rename(tmp_path / "moved")
    # Assert
    entry = moved / ".scitex/writer" / _TABLES / "02_new.csv"
    assert entry.read_text(encoding="utf-8") == _CSV


@pytest.mark.parametrize("rule, warned", [("error", True), ("off", False)])
def test_a_copy_the_compile_will_refuse_is_named_at_once(
    project, tmp_path, rule, warned
):
    # Arrange
    _put(tmp_path / "elsewhere.csv", _CSV)
    command = ("tables", "add", "02_new", tmp_path / "elsewhere.csv", "New.", "-y")
    # Act
    done = _run(*command, cwd=project, rule=rule)
    # Assert
    assert ("next compile will stop" in done.stderr) == warned


# EOF
