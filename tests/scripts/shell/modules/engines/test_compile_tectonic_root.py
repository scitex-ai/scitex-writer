#!/usr/bin/env python3
# File: tests/scripts/shell/modules/engines/test_compile_tectonic_root.py

"""The folder of links Tectonic starts in."""

import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[5]
_ENGINE = _REPO / "scripts/shell/modules/engines/compile_tectonic.sh"
_TEX = "\\input{01_manuscript/part}\\bibliography{01_manuscript/contents/refs,other}\n"


pytestmark = pytest.mark.skipif(
    shutil.which("yq") is None, reason="the engine needs yq"
)


def _fill(tmp_path):
    """``tectonic_root`` on a project; (exit code, what it said, the folder)."""
    project, folder = tmp_path / "日本語 paper", tmp_path / "folder"
    folder.mkdir()
    done = subprocess.run(
        ["bash", "-c", f"source '{_ENGINE}'; tectonic_root 01_manuscript/m.tex '{folder}'"],
        cwd=project, capture_output=True, text=True,
        env={**os.environ, "SCITEX_WRITER_ENGINE_ROOT": str(_REPO),
             "SCITEX_WRITER_PROJECT_ROOT": str(project),
             "SCITEX_WRITER_DOC_TYPE": "manuscript"},
    )  # fmt: skip
    return done.returncode, done.stdout + done.stderr, folder


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "日本語 paper"
    (root / "01_manuscript").mkdir(parents=True)
    shutil.copytree(_REPO / "config", root / "config", symlinks=True)
    (root / "図 1.txt").write_text("a figure\n", encoding="utf-8")
    (root / "01_manuscript" / "m.tex").write_text(_TEX)
    return root


def test_names_with_spaces_and_japanese_are_linked(tmp_path, project):
    # Arrange
    name = "図 1.txt"
    # Act
    _, _, folder = _fill(tmp_path)
    # Assert
    assert (folder / name).read_text(encoding="utf-8") == "a figure\n"


def test_a_link_of_the_project_is_linked_too(tmp_path, project):
    # Arrange
    (project / "again").symlink_to("01_manuscript")
    # Act
    code, _, folder = _fill(tmp_path)
    # Assert
    assert (code, (folder / "again" / "m.tex").is_file()) == (0, True)


def test_the_copy_of_the_bibliography_is_named_in_the_text(tmp_path, project):
    # Arrange
    copy = project / "00_shared/made_by_compile/01_manuscript/contents/refs.bib"
    copy.parent.mkdir(parents=True)
    copy.write_text("% a copy\n")
    named = (
        "\\bibliography{00_shared/made_by_compile/01_manuscript/contents/refs,other}"
    )
    # Act
    _, _, folder = _fill(tmp_path)
    # Assert
    assert named in (folder / "m.tex").read_text()


def test_the_text_of_the_project_is_not_changed(tmp_path, project):
    # Arrange
    text = project / "01_manuscript" / "m.tex"
    # Act
    _fill(tmp_path)
    # Assert
    assert text.read_text() == _TEX


def _clear(project, name, *own_files, links=True):
    """What is left of the two days old folder ``name`` in the log folder."""
    folder = project / "01_manuscript" / "logs" / name
    folder.mkdir(parents=True)
    if links:
        target = project / "config" if links is True else links
        (folder / "config").symlink_to(target)
    for own in own_files:
        (folder / own).write_text("written by hand\n")
    old = time.time() - 2 * 86400
    os.utime(folder, (old, old))
    subprocess.run(
        ["bash", "-c", f"source '{_ENGINE}'; tectonic_clear_left_over '{folder.parent}'"],
        cwd=project, capture_output=True, text=True,
        env={**os.environ, "SCITEX_WRITER_ENGINE_ROOT": str(_REPO),
             "SCITEX_WRITER_PROJECT_ROOT": str(project),
             "SCITEX_WRITER_DOC_TYPE": "manuscript"},
    )  # fmt: skip
    return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else None


def test_a_left_over_folder_goes_and_the_project_stays(project):
    # Arrange
    before = sorted(p.name for p in (project / "config").iterdir())
    # Act
    left = _clear(project, "tectonic_4711_815", "m.tex")
    # Assert
    assert (left, sorted(p.name for p in (project / "config").iterdir())) == (
        None,
        before,
    )


@pytest.mark.parametrize(
    "name, own_files, links",
    [
        ("tectonic_notes", ["m.tex"], True),
        ("tectonic_4711", ["m.tex"], True),
        ("tectonic_4711_815_old", ["m.tex"], True),
        ("tectonic_2026_12", ["m.tex", "result.csv"], True),
        ("tectonic_2026_12", ["a.tex", "b.tex"], True),
        ("tectonic_2026_12", [".notes"], True),
        ("tectonic_2026_12", [".notes.tex"], True),
        ("tectonic_2026_12", ["m.tex"], False),
    ],
)
def test_a_folder_of_the_author_stays_as_it_is(project, name, own_files, links):
    # Arrange
    wanted = sorted(own_files + ["config"] * links)
    # Act
    left = _clear(project, name, *own_files, links=links)
    # Assert
    assert left == wanted


def test_a_folder_with_a_link_to_another_place_stays(tmp_path, project):
    # Arrange
    elsewhere = tmp_path / "data"
    # Act
    left = _clear(project, "tectonic_2026_12", links=elsewhere)
    # Assert
    assert left == ["config"]


@pytest.mark.parametrize("name", ["a&b", "a.b[1]", "a|b", "a^b$c*"])
def test_a_bibliography_is_found_by_any_name(name, tmp_path, project):
    # Arrange
    copy = project / f"00_shared/made_by_compile/01_manuscript/contents/{name}.bib"
    copy.parent.mkdir(parents=True)
    copy.write_text("% a copy\n")
    asked = f"\\bibliography{{01_manuscript/contents/{name},other}}\n"
    (project / "01_manuscript" / "m.tex").write_text(asked)
    # Act
    _, _, folder = _fill(tmp_path)
    # Assert
    made = asked.replace("01_", "00_shared/made_by_compile/01_")
    assert (folder / "m.tex").read_text() == made


def test_a_crash_of_the_program_is_passed_on_in_its_own_words(tmp_path, project):
    # Arrange: 0.16.9 ended like this on a new paper; no "error", no "warning"
    programs, logs = tmp_path / "programs", project / "01_manuscript" / "logs"
    programs.mkdir()
    logs.mkdir()
    program = programs / "tectonic"
    program.write_text(
        '#!/bin/bash\n[ "$1" = --version ] && exit 0\n'
        "echo 'free(): invalid pointer'\nkill -ABRT $$\n"
    )
    program.chmod(0o755)
    script = (
        f"source '{_ENGINE}'; LOG_DIR=./01_manuscript/logs;"
        "compile_with_tectonic ./01_manuscript/m.tex"
    )
    # Act
    done = subprocess.run(
        ["bash", "-c", script], cwd=project, capture_output=True, text=True,
        env={**os.environ, "PATH": f"{programs}:{os.environ['PATH']}",
             "SCITEX_WRITER_ENGINE_ROOT": str(_REPO),
             "SCITEX_WRITER_PROJECT_ROOT": str(project),
             "SCITEX_WRITER_DOC_TYPE": "manuscript"},
    )  # fmt: skip
    # Assert
    assert (done.returncode, "free(): invalid pointer" in done.stdout) == (1, True)


# EOF
