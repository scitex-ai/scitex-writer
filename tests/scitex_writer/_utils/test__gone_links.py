#!/usr/bin/env python3
# File: tests/scitex_writer/_utils/test__gone_links.py

"""A linked table or figure whose file is gone stops the compile, by name.

Invented projects in a temporary folder, with the engine's own settings.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from scitex_writer import figures, tables
from scitex_writer._compile._diagnostics import diagnose_compile
from scitex_writer._compile._slots import run_in_slot

_REPO = Path(__file__).resolve().parents[3]
_DOCS = {
    "manuscript": "01_manuscript",
    "supplementary": "02_supplementary",
    "revision": "03_revision",
}
_CAPTION = "\\caption{\\textbf{A title.} A legend.}\n"
_RENDER = {"tables": tables.render, "figures": figures.render}


@pytest.fixture
def project(tmp_path):
    root = tmp_path.resolve() / "project"
    paper = root / ".scitex/writer"
    (paper / "00_shared").mkdir(parents=True)
    shutil.copytree(_REPO / "config", paper / "config")
    for folder in _DOCS.values():
        for kind in ("tables", "figures"):
            (paper / folder / "contents" / kind / "caption_and_media").mkdir(parents=True)
    (root / "scripts/out").mkdir(parents=True)
    return root


def _media(project: Path, kind: str, doc_type: str = "manuscript") -> Path:
    paper = project / ".scitex/writer"
    return paper / _DOCS[doc_type] / "contents" / kind / "caption_and_media"


def _link(folder: Path, name: str, to: Path) -> Path:
    """A link ``name`` to ``to``, relative as the commands make it."""
    link = folder / name
    link.symlink_to(os.path.relpath(to, folder))
    return link


def _said(project: Path, kind: str, name: str, doc: str = "01_manuscript") -> str:
    what = "Caption of the " + kind[:-1] if name.endswith(".tex") else kind[:-1].capitalize()
    return (
        f"{what} {doc}/contents/{kind}/caption_and_media/{name} is a link to "
        f"scripts/out/{name}, and that file is gone. Make the file again with your "
        "script, put a copy of it in the place of the link, or remove the link when "
        "you no longer need it."
    )


# --- a compile stops ---------------------------------------------------------------


@pytest.mark.parametrize("doc_type", list(_DOCS))
@pytest.mark.parametrize(
    ("kind", "name"),
    [("tables", f"03_x{ending}") for ending in (".csv", ".xlsx", ".xls", ".tex")]
    + [
        ("figures", f"03_x{ending}")
        for ending in ".png .jpg .jpeg .tif .tiff .pdf .svg .eps .gif .pptx .mmd .tex".split()
    ],
)
def test_a_link_whose_file_is_gone_stops_the_step(project, doc_type, kind, name):
    # Arrange
    _link(_media(project, kind, doc_type), name, project / "scripts/out" / name)
    # Act
    answer = _RENDER[kind](str(project), doc_type)
    # Assert
    assert answer.get("error") == _said(project, kind, name, _DOCS[doc_type])


def _good_file(path: Path) -> None:
    if path.suffix == ".csv":
        path.write_text("a,b\n1,2\n", encoding="utf-8")
    else:
        Image.new("RGB", (30, 20), (200, 0, 0)).save(path)


@pytest.mark.parametrize(
    ("kind", "good", "dead"),
    [("tables", "03_x.csv", "03_x.xlsx"), ("figures", "03_x.png", "03_x.tif")],
)
def test_a_link_nobody_needs_stops_until_it_is_removed(project, kind, good, dead):
    # Arrange
    media = _media(project, kind)
    _good_file(media / good)
    link = _link(media, dead, project / "scripts/out" / dead)
    # Act
    before = _RENDER[kind](str(project)).get("error")
    link.unlink()
    after = _RENDER[kind](str(project))
    # Assert
    assert (before, after["success"], after.get(f"{kind}_compiled")) == (
        _said(project, kind, dead),
        True,
        1,
    )


def test_no_grey_picture_is_written_through_the_link(project):
    # Arrange
    media, out = _media(project, "figures"), project / "scripts/out"
    _link(media, "03_x.jpg", out / "03_x.jpg")
    (media / "03_x.tex").write_text(_CAPTION, encoding="utf-8")
    # Act
    figures.render(str(project))
    # Assert
    assert list(out.iterdir()) == []


def test_a_link_to_a_folder_stops_the_step(project):
    # Arrange
    (project / "scripts/out/03_x.csv").mkdir()
    _link(_media(project, "tables"), "03_x.csv", project / "scripts/out/03_x.csv")
    # Act
    answer = tables.render(str(project))
    # Assert
    assert "scripts/out/03_x.csv, and that is a folder." in str(answer.get("error"))


@pytest.mark.skipif(os.geteuid() == 0, reason="root may read every file")
@pytest.mark.parametrize(("kind", "ending"), [("tables", ".csv"), ("figures", ".jpg")])
def test_a_link_to_a_file_that_cannot_be_read_stops_the_step(project, kind, ending):
    # Arrange
    made = project / "scripts/out" / f"03_x{ending}"
    made.write_text("a,b\n1,2\n", encoding="utf-8")
    made.chmod(0)
    _link(_media(project, kind), made.name, made)
    # Act
    answer = _RENDER[kind](str(project))
    # Assert
    assert "and that file cannot be read (Permission denied)" in str(answer.get("error"))


def test_links_that_lead_to_each_other_stop_the_step(project):
    # Arrange
    media = _media(project, "tables")
    (media / "03_x.csv").symlink_to("03_y.csv")
    (media / "03_y.csv").symlink_to("03_x.csv")
    # Act
    answer = tables.render(str(project))
    # Assert
    assert str(answer.get("error")).count("that file cannot be read") == 2


def test_a_long_list_of_links_is_cut(project):
    # Arrange
    for number in range(10, 17):
        name = f"{number}_x.csv"
        _link(_media(project, "tables"), name, project / "scripts/out" / name)
    # Act
    error = str(tables.render(str(project)).get("error"))
    # Assert
    assert (error.count("that file is gone"), "(and 2 more)" in error) == (5, True)


def test_a_linked_table_whose_file_is_there_is_printed(project):
    # Arrange
    made = project / "scripts/out/03_x.csv"
    made.write_text("a,b\n1,2\n", encoding="utf-8")
    _link(_media(project, "tables"), made.name, made)
    # Act
    answer = tables.render(str(project))
    # Assert
    assert (answer["success"], answer["tables_compiled"]) == (True, 1)


def test_a_linked_figure_whose_file_is_there_is_printed(project):
    # Arrange
    made = project / "scripts/out/03_x.png"
    Image.new("RGB", (30, 20), (200, 0, 0)).save(made)
    _link(_media(project, "figures"), made.name, made)
    # Act
    answer = figures.render(str(project))
    # Assert
    assert (answer["success"], answer["figures_compiled"]) == (True, 1)


def test_a_draft_without_figures_does_not_need_the_pictures(project):
    # Arrange
    media = _media(project, "figures")
    _link(media, "03_x.png", project / "scripts/out/03_x.png")
    (media / "03_x.tex").write_text(_CAPTION, encoding="utf-8")
    # Act
    answer = figures.render(str(project), no_figs=True)
    # Assert
    assert answer["success"] is True


def test_the_short_error_of_a_compile_is_that_line(project):
    # Arrange
    line = "Error: " + _said(project, "tables", "03_x.csv")
    console = f"{line}\nERRO: Python tables pipeline failed (exit 1)\n"
    # Act
    found = diagnose_compile(
        project / ".scitex/writer", "manuscript",
        exit_code=1, compile_failed=True, stdout=console,
    )  # fmt: skip
    # Assert
    assert [(item["cause"], item["message"]) for item in found["items"]] == [
        ("check-failed", line)
    ]


@pytest.mark.parametrize("kind", ["tables", "figures"])
def test_a_compile_place_is_not_taken_for_a_link_that_leads_nowhere(project, kind):
    # Arrange: the copy for a compile place leaves such a link out
    name = "03_x.csv" if kind == "tables" else "03_x.jpg"
    _link(_media(project, kind), name, project / "scripts/out" / name)
    # Act
    done = run_in_slot(
        project / ".scitex/writer", "manuscript", [], {}, 5, slots=[], queue_seconds=0
    )
    # Assert
    assert (done.returncode, done.stderr) == (1, f"Error: {_said(project, kind, name)}")


# --- the lists name it, and it can be taken away -----------------------------------


@pytest.mark.parametrize("ending", [".csv", ".xlsx", ".xls", ".tex"])
def test_the_list_of_tables_names_the_link(project, ending):
    # Arrange
    name = f"03_x{ending}"
    _link(_media(project, "tables"), name, project / "scripts/out" / name)
    # Act
    listed = tables.list(str(project))["tables"]
    # Assert
    assert [(t["name"], t.get("problem", "") + ".") for t in listed] == [
        ("03_x", _said(project, "tables", name).split(" Make")[0])
    ]


def test_a_link_to_a_folder_does_not_hide_the_other_tables(project):
    # Arrange
    media = _media(project, "tables")
    (media / "01_first.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    _link(media, "03_x.csv", project / "scripts/out")
    # Act
    listed = tables.list(str(project)).get("tables", [])
    # Assert
    assert [(t["name"], "problem" in t) for t in listed] == [("01_first", False), ("03_x", True)]


@pytest.mark.parametrize("ending", [".png", ".jpg", ".gif", ".pptx", ".tex"])
def test_the_list_of_figures_names_the_link(project, ending):
    # Arrange
    name = f"03_x{ending}"
    _link(_media(project, "figures"), name, project / "scripts/out" / name)
    # Act
    listed = figures.list(str(project)).get("figures", [])
    # Assert
    assert [(f["name"], f.get("problem", "") + ".") for f in listed] == [
        (name, _said(project, "figures", name).split(" Make")[0])
    ]


@pytest.mark.parametrize("take_away", [tables.remove, tables.archive])
def test_a_table_whose_file_is_gone_can_be_taken_away(project, take_away):
    # Arrange
    link = _link(_media(project, "tables"), "03_x.csv", project / "scripts/out/03_x.csv")
    # Act
    answer = take_away(str(project), "03_x")
    # Assert
    assert (answer["success"], link.is_symlink()) == (True, False)


# --- the commands ------------------------------------------------------------------


def _command(project: Path, *words: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "scitex_writer", *words, "-p", str(project)],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(_REPO / "src")},
    )


@pytest.mark.parametrize("kind", ["tables", "figures"])
def test_the_list_command_says_what_to_do(project, kind):
    # Arrange
    name = "03_x.csv" if kind == "tables" else "03_x.png"
    _link(_media(project, kind), name, project / "scripts/out" / name)
    # Act
    done = _command(project, kind, "list")
    # Assert
    assert done.stderr.strip().splitlines()[-1:] == [
        f"Warning: {_said(project, kind, name)}"
    ]


@pytest.mark.parametrize("kind", ["tables", "figures"])
def test_the_add_command_says_that_the_file_is_linked(project, kind):
    # Arrange
    made = project / "scripts/out" / ("x.csv" if kind == "tables" else "x.png")
    made.write_bytes(b"a,b\n1,2\n")
    # Act
    done = _command(project, kind, "add", "03_x", str(made), "A legend.")
    # Assert
    assert f"  Linked, not copied: {made} (keep it there)" in done.stdout.splitlines()


def test_the_add_command_says_nothing_of_a_link_for_a_copy(project, tmp_path):
    # Arrange
    given = tmp_path / "x.csv"
    given.write_text("a,b\n1,2\n", encoding="utf-8")
    # Act
    done = _command(project, "tables", "add", "03_x", str(given), "A legend.")
    # Assert
    assert (done.returncode, "Linked" in done.stdout) == (0, False)


# EOF
