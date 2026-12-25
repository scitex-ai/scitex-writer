#!/usr/bin/env python3
# File: tests/scripts/python/test_no_text_is_left_out.py

r"""A PDF never silently lacks the text of an \input.

A mistyped ``\input{mehtods_statistics}`` and the second ``\input`` of one file
became a comment, and the PDF was made without that text. The real flattener on
made-up papers.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts" / "python"


def _flatten(tmp_path: Path, **files: str):
    """(process, flattened text) of a paper with these ``contents`` files."""
    contents = tmp_path / "paper" / "01_manuscript" / "contents"
    contents.mkdir(parents=True)
    for name, text in files.items():
        (contents / f"{name}.tex").write_text(text, encoding="utf-8")
    base = contents.parent / "base.tex"
    sections = [n for n in files if n in ("methods", "results")]
    base.write_text(
        "\\documentclass{article}\n\\begin{document}\n"
        + "".join(f"\\input{{./01_manuscript/contents/{n}}}\n" for n in sections)
        + "\\end{document}\n",
        encoding="utf-8",
    )
    done = subprocess.run(
        [sys.executable, str(_SCRIPTS / "compile_tex_structure.py"),
         "01_manuscript/base.tex", "01_manuscript/out.tex", "--quiet"],
        cwd=tmp_path / "paper", capture_output=True, text=True,
    )  # fmt: skip
    out = contents.parent / "out.tex"
    return done, out.read_text(encoding="utf-8") if out.is_file() else ""


def test_a_mistyped_input_stops_the_compile_and_is_named(tmp_path):
    # Arrange
    methods = "We counted.\n\\input{mehtods_statistics}\n"
    # Act
    done, _ = _flatten(tmp_path, methods=methods, methods_statistics="A t-test.")
    # Assert
    assert (done.returncode, "\\input{mehtods_statistics}" in done.stderr) == (1, True)


def test_a_file_input_twice_is_printed_twice(tmp_path):
    # Arrange
    section = "Text.\n\\input{note}\n"
    # Act
    _, text = _flatten(
        tmp_path, methods=section, results=section, note="Two mice were excluded."
    )
    # Assert
    assert text.count("Two mice were excluded.") == 2


def test_files_that_input_each_other_stop_the_compile(tmp_path):
    # Arrange
    files = {"methods": "\\input{one}", "one": "\\input{two}", "two": "\\input{one}"}
    # Act
    done, _ = _flatten(tmp_path, **files)
    # Assert
    assert (done.returncode, "circular reference" in done.stderr) == (1, True)


def test_a_file_that_is_not_utf8_stops_the_compile(tmp_path):
    # Arrange
    files = {"methods": "\\input{old}", "old": ""}
    old = tmp_path / "old.tex"
    old.write_bytes("Das Gedächtnis".encode("latin-1"))
    contents = tmp_path / "paper" / "01_manuscript" / "contents"
    # Act
    _flatten(tmp_path / "warm_up", **files)
    contents.mkdir(parents=True)
    (contents / "old.tex").write_bytes(old.read_bytes())
    (contents.parent / "base.tex").write_text("\\input{contents/old}\n")
    done = subprocess.run(
        [sys.executable, str(_SCRIPTS / "compile_tex_structure.py"),
         "01_manuscript/base.tex", "01_manuscript/out.tex", "--quiet"],
        cwd=tmp_path / "paper", capture_output=True, text=True,
    )  # fmt: skip
    # Assert
    assert (done.returncode, "old.tex" in done.stderr) == (1, True)


@pytest.mark.parametrize(
    "line",
    [
        "\\iffalse\n\\input{gone}\n\\fi",
        "\\ifdraft \\input{gone} \\else x \\fi",
        "\\begin{comment}\n\\input{gone}\n\\end{comment}",
        "\\begin{verbatim}\n\\input{gone}\n\\end{verbatim}",
        "\\input{glyphtounicode}",
    ],
    ids=["iffalse", "switch", "comment", "verbatim", "of TeX"],
)
def test_what_latex_may_not_read_or_finds_itself_is_left_to_latex(tmp_path, line):
    # Arrange
    methods = f"We counted.\n{line}\nThe end.\n"
    # Act
    _, text = _flatten(tmp_path, methods=methods)
    # Assert
    assert line in text


def test_an_input_behind_a_closed_switch_is_named(tmp_path):
    # Arrange
    methods = "\\ifdraft a \\fi $a \\iff b$ \\input{gone}\n"
    # Act
    done, _ = _flatten(tmp_path, methods=methods)
    # Assert
    assert done.returncode == 1


def test_a_style_file_is_read_once(tmp_path):
    # Arrange
    styles = tmp_path / "paper" / "00_shared" / "latex_styles"
    styles.mkdir(parents=True)
    (styles / "mine.tex").write_text("\\newcommand{\\mine}{x}")
    twice = "\\input{./00_shared/latex_styles/mine}\n" * 2
    # Act
    done, text = _flatten(tmp_path, methods=twice)
    # Assert
    assert (done.returncode, text.count("\\newcommand{\\mine}")) == (0, 1)


@pytest.mark.parametrize(
    "folder, name",
    [
        ("01_manuscript", "manuscript"),
        ("02_supplementary", "supplementary"),
        ("03_revision", "revision"),
    ],
)
def test_the_template_as_shipped_is_not_stopped(tmp_path, folder, name):
    # Arrange
    parts = ("00_shared", "01_manuscript", "02_supplementary", "03_revision")
    for part in parts:
        shutil.copytree(_SCRIPTS.parents[1] / part, tmp_path / part, symlinks=True)
    for compiled in tmp_path.glob("0*/contents/tables/compiled/[0-9]*.tex"):
        compiled.unlink()
    # Act
    done = subprocess.run(
        [sys.executable, str(_SCRIPTS / "compile_tex_structure.py"),
         f"{folder}/base.tex", f"{folder}/{name}.tex"],
        cwd=tmp_path, capture_output=True, text=True,
    )  # fmt: skip
    # Assert
    assert done.returncode == 0, done.stderr


def test_a_mistyped_name_in_a_revision_is_still_named(tmp_path):
    # Arrange
    (tmp_path / "03_revision").mkdir()
    (tmp_path / "03_revision/base.tex").write_text(
        "\\input{./03_revision/contents/reviewer1/R1_01_respnse}\n", encoding="utf-8"
    )
    # Act
    done = subprocess.run(
        [sys.executable, str(_SCRIPTS / "compile_tex_structure.py"),
         "03_revision/base.tex", "03_revision/revision.tex"],
        cwd=tmp_path, capture_output=True, text=True,
    )  # fmt: skip
    # Assert
    assert done.returncode == 1 and "R1_01_respnse" in done.stdout + done.stderr


# EOF
