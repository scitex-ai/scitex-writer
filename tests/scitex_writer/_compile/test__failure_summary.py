#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_compile/test__failure_summary.py

"""A failed compile names its first reasons (dog-food 2026-12-06).

The result used to be ``Compilation failed with exit code 1`` with
``errors: null``: the engine logs to STDOUT and LaTeX errors live in the doc
log, and neither reached the caller.
"""

from __future__ import annotations

from scitex_writer._compile._failure_summary import (
    engine_failure_lines,
    failure_summary,
)

_STDOUT = (
    "\x1b[0;34m▸\x1b[0m PDF Generation\n"
    "\x1b[0;31mERRO:     latexmk compilation failed (exit code: 12)\x1b[0m\n"
    "  \x1b[0;32m[PASS]\x1b[0m 2 figure(s) referenced, 2 embedded\n"
    "  \x1b[0;31m[FAIL]\x1b[0m front matter shows 0 tables but the compile counted 2\n"
)
_DIAGNOSTICS = {
    "items": [
        {
            "severity": "warning",
            "message": "Citation `x' undefined",
            "file": None,
            "line": None,
        },
        {
            "severity": "error",
            "message": "Package titlesec Error: No format for this command.",
            "file": "01_manuscript/manuscript.tex",
            "line": 2152,
        },
    ],
    "log_path": "01_manuscript/logs/manuscript.log",
}


def test_engine_failure_lines_are_found_in_stdout_without_ansi():
    # Arrange
    # Act
    lines = engine_failure_lines(_STDOUT)
    # Assert
    assert lines == [
        "ERRO:     latexmk compilation failed (exit code: 12)",
        "[FAIL] front matter shows 0 tables but the compile counted 2",
    ]


def test_latex_error_comes_first_with_its_location():
    # Arrange
    # Act
    lines = failure_summary(_STDOUT, "", _DIAGNOSTICS)
    # Assert
    assert lines[0] == (
        "01_manuscript/manuscript.tex:2152: "
        "Package titlesec Error: No format for this command."
    )


def test_warnings_are_not_reported_as_failure_reasons():
    # Arrange
    # Act
    lines = failure_summary(_STDOUT, "", _DIAGNOSTICS)
    # Assert
    assert not any("undefined" in line for line in lines)


def test_nothing_to_report_gives_an_empty_list():
    # Arrange
    # Act
    lines = failure_summary("all good\n", "", {"items": []})
    # Assert
    assert lines == []


# EOF
