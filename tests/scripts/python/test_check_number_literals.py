#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: check_number_literals.py (issue #517)

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

from check_number_literals import typed_numbers  # noqa: E402

_SCRIPT = ROOT_DIR / "scripts" / "python" / "check_number_literals.py"
_RESULTS = "01_manuscript/contents/results.tex"


def _numbers(text, **kwargs):
    return [number for _, number in typed_numbers(text, **kwargs)[0]]


def _project(tmp_path, files):
    for rel, content in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return tmp_path


def _run(project, *extra):
    env = {**os.environ, "HOME": str(project)}
    env.pop("SCITEX_WRITER_NUMBER_LITERALS", None)
    return subprocess.run(
        [sys.executable, str(_SCRIPT), str(project), *extra],
        capture_output=True,
        text=True,
        env=env,
    )


@pytest.mark.parametrize(
    "text, expected",
    [
        ("found 12 in the logs", ["12"]),  # "in" is a word here, not inches
        ("a shift of 3 mm", ["3"]),
        ("1.47x faster in 18s", ["1.47", "18"]),
        ("a slope of $-0.35$", ["0.35"]),
        ("from 0.018--0.2", ["0.018", "0.2"]),
        (r"$\approx18$", ["18"]),
        ("1,002 files", ["1,002"]),
        (r"\textbf{42}", ["42"]),
        (r"\SI{5}{ms}", ["5"]),
        (r"\sclaim{s1}{n2}{We got 9.}", ["9"]),
    ],
)
def test_a_typed_result_is_reported(text, expected):
    # Arrange
    # Act
    numbers = _numbers(text)
    # Assert
    assert numbers == expected


@pytest.mark.parametrize(
    "text",
    [
        r"\vclaim[apa]{n_12}",
        r"\noclaim{level \textbf{1}}",
        r"\cite{smith2020} and \ref{fig:01_a}",
        "E2-1, SHA-256, v2.44 and H1",
        "Fig.~2 and Table 3",
        r"\includegraphics[width=0.5\textwidth]{f1.pdf}",
        r"\begin{tabular}{p{0.3\linewidth}l} a \\[2pt]",
        "text % 7 in a comment",
        "\\begin{equation}\nx = 3\n\\end{equation}",
        "$x_{12}$",
    ],
)
def test_a_number_that_is_no_running_text_is_not_reported(text):
    # Arrange
    # Act
    numbers = _numbers(text)
    # Assert
    assert numbers == []


def test_the_line_is_the_line_in_the_source():
    # Arrange: a claim whose argument spans two lines comes first
    text = "\\noclaim{one\n2 three}\nfour 5\n"
    # Act
    found, _ = typed_numbers(text)
    # Assert
    assert found == [(3, "5")]


def test_an_own_mark_macro_can_have_a_label_and_text():
    # Arrange
    text = r"\mymark{id_1 2}{the 7 runs}"
    # Act
    numbers = _numbers(text, claim_macros={"mymark": 1})
    # Assert
    assert numbers == ["7"]


_ALLOW = """number_literals:
  level: error
  allow:
    - kind: software versions
      patterns: ['Ubuntu~24\\.04']
"""


def test_an_allowed_kind_passes(tmp_path):
    # Arrange
    project = _project(
        tmp_path, {_RESULTS: "We used Ubuntu~24.04.\n", "config.yaml": _ALLOW}
    )
    # Act
    result = _run(project)
    # Assert
    assert result.returncode == 0


def test_a_number_beside_an_allowed_kind_fails_at_error_level(tmp_path):
    # Arrange
    project = _project(
        tmp_path, {_RESULTS: "Ubuntu~24.04 took 18 s.\n", "config.yaml": _ALLOW}
    )
    # Act
    result = _run(project)
    # Assert
    assert result.returncode == 1 and f"{_RESULTS}:1: 18" in result.stdout


def test_a_pattern_that_matches_nothing_is_named(tmp_path):
    # Arrange
    project = _project(tmp_path, {_RESULTS: "No digits.\n", "config.yaml": _ALLOW})
    # Act
    result = _run(project)
    # Assert
    assert "matches nothing any more (software versions)" in result.stdout


def test_an_entry_without_a_kind_fails_even_at_warn(tmp_path):
    # Arrange
    config = "number_literals:\n  level: warn\n  allow:\n    - patterns: ['.*']\n"
    project = _project(tmp_path, {_RESULTS: "18 s\n", "config.yaml": config})
    # Act
    result = _run(project)
    # Assert
    assert result.returncode == 1


def test_a_project_without_sources_is_not_a_pass(tmp_path):
    # Arrange
    # Act
    result = _run(tmp_path, "--level", "error")
    # Assert
    assert result.returncode == 1


def test_the_check_is_off_by_default(tmp_path):
    # Arrange
    project = _project(tmp_path, {_RESULTS: "18 s\n"})
    # Act
    result = _run(project)
    # Assert
    assert result.returncode == 0 and "NOT checked" in result.stdout
