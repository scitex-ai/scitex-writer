#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test__unwritten_rule.py

"""The engine's scripts leave out what nobody wrote."""

import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[3]
SCRIPT = ROOT_DIR / "scripts" / "python" / "_unwritten_rule.py"
FLATTEN = ROOT_DIR / "scripts" / "python" / "compile_tex_structure.py"
SAMPLE = "The authors declare that they have no competing interests."


def paper(root, folder="01_manuscript"):
    contents = root / folder / "contents"
    contents.mkdir(parents=True)
    (contents / "additional_info.tex").write_text(
        f"\\section*{{Declaration of Interests}}\n{SAMPLE}\n"
    )
    (root / folder / "base.tex").write_text(
        "\\documentclass{article}\n\\begin{document}\nWe ran.\n"
        f"\\input{{./{folder}/contents/additional_info.tex}}\n\\end{{document}}\n"
    )
    return root


def run(script, *args, cwd):
    return subprocess.run(
        [sys.executable, str(script), *map(str, args)],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def flattened(root, folder="01_manuscript"):
    run(FLATTEN, f"./{folder}/base.tex", "out.tex", "-q", cwd=paper(root, folder))
    return (root / "out.tex").read_text()


def test_the_program_prints_heading_and_file(tmp_path):
    # Arrange
    project = paper(tmp_path)
    # Act
    result = run(SCRIPT, project, "manuscript", cwd=tmp_path)
    # Assert
    assert result == (
        "Declaration of Interests\t01_manuscript/contents/additional_info.tex\n"
    )


def test_the_flattened_paper_declares_nothing(tmp_path):
    # Arrange
    folder = "01_manuscript"
    # Act
    result = flattened(tmp_path, folder)
    # Assert
    assert SAMPLE not in result


def test_a_letter_to_the_reviewers_is_not_touched(tmp_path):
    # Arrange
    folder = "03_revision"
    # Act
    result = flattened(tmp_path, folder)
    # Assert
    assert SAMPLE in result


# EOF
