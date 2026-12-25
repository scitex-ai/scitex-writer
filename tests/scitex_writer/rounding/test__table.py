#!/usr/bin/env python3
# File: tests/scitex_writer/rounding/test__table.py

"""The table cells that writers 2.0.0 to 2.63.0 printed rounded are named."""

import json

import pytest

from scitex_writer import checks, rounding
from scitex_writer.rounding._table import cells, printed_before

_CSV = "Test,p\nage,0.04996\n\ndose,0.5\nsex,0.0012345\nn,3\n"
_NAME = "01_manuscript/contents/tables/caption_and_media/01_tests.csv"


@pytest.fixture
def project(tmp_path):
    for name, text in (("01_manuscript/base.tex", "Text."), (_NAME, _CSV)):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    return tmp_path


@pytest.mark.parametrize(
    ("column", "printed"),
    [
        (["0.04996", "0.5", "3", "a", ""], ["0.05", "0.50", "3.00", None, None]),
        (["0.04996", "0.333"], ["0.050", "0.333"]),
        (["0.05", "0.5"], ["0.05", "0.50"]),
        (["0.0004996", "0.5"], ["5.00e-04", "0.5"]),
        (["288", "12"], ["288", "12"]),
        (["-1234.5678", "$p<0.001$"], ["-1234.568", None]),
        (["1e999", "nan", "0.1.2"], [None, None, None]),
    ],
)
def test_a_column_is_printed_as_older_writers_did(column, printed):
    # Arrange
    given = list(column)
    # Act
    found = printed_before(given)
    # Assert
    assert found == printed


def test_a_changed_cell_has_its_file_line_and_both_forms(project):
    # Arrange
    expected = [(2, "0.04996", "0.05"), (5, "0.0012345", "1.23e-03")]
    # Act
    report = rounding.printed_numbers(project)
    # Assert
    found = [(e["line"], e["written"], e["printed"]) for e in report["cells_changed"]]
    assert (found, {e["file"] for e in report["cells_changed"]}) == (expected, {_NAME})


def test_other_zeros_are_a_list_of_their_own(project):
    # Arrange
    expected = [("0.5", "0.50"), ("3", "3.00")]
    # Act
    report = rounding.printed_numbers(project)
    # Assert
    assert [(e["written"], e["printed"]) for e in report["cells_zeros"]] == expected


def test_a_row_the_table_left_out_is_not_named():
    # Arrange
    text = "p\n" + "".join(f"0.{n}4996\n" for n in range(100, 140))
    # Act
    lines = [cell["line"] for cell in cells(text)]
    # Assert
    assert lines == [*range(2, 30), 40, 41]


def _built(project, *builds):
    """The list of builds that the compile keeps, with these entries."""
    store = project / ".scitex/writer/runtime/builds/builds.json"
    store.parent.mkdir(parents=True)
    store.write_text(json.dumps({"builds": list(builds)}))


_OLD = {"build_id": "a1", "doc_type": "manuscript"}


@pytest.mark.parametrize(
    "builds", [(), ({**_OLD, "writer": "2.64.0"},)], ids=["empty-list", "only-this-version"]
)
def test_without_an_older_compile_it_says_what_would_have_been(project, builds):
    # Arrange
    _built(project, *builds)
    # Act
    said = checks.printed_numbers(project)["stdout"]
    # Assert
    found = [
        part in said
        for part in ("0.04996 would have been printed as 0.05", "was printed", "compile again")
    ]
    assert found == [True, False, False]


def test_a_paper_never_compiled_here_was_not_printed(project):
    # Arrange
    expected = False
    # Act
    report = rounding.printed_numbers(project)
    # Assert
    assert report["compiled_before"] is expected


def test_a_new_compile_does_not_hide_the_older_one(project):
    # Arrange
    _built(project, _OLD, {**_OLD, "writer": "2.64.0"})
    # Act
    report = rounding.printed_numbers(project)
    # Assert
    assert report["compiled_before"] is True


def test_the_command_names_the_cells_and_the_versions(project):
    # Arrange
    _built(project, _OLD)
    expected = [
        "All numbers are printed as they are written.",
        "PDF made with writer 2.0.0 to 2.63.0",
        f"{_NAME}:2  0.04996 was printed as 0.05",
    ]
    # Act
    said = checks.printed_numbers(project)["stdout"]
    # Assert
    assert [part for part in expected if part not in said] == []


def test_a_cell_is_no_error_because_it_is_printed_right_now(project):
    # Arrange
    strict = True
    # Act
    result = checks.printed_numbers(project, strict=strict)
    # Assert
    assert result["exit_code"] == 0


def test_the_cells_are_counted(project):
    # Arrange
    names = ("cells_changed", "cells_zeros", "values_changed", "failed")
    # Act
    counts = rounding.count_numbers(project)
    # Assert
    assert [counts[name] for name in names] == [2, 2, 0, 0]


# EOF
