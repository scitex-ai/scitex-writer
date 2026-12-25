#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_utils/test__csv_table_as_written.py

"""A table prints what the CSV says: names stay names, every row is there."""

import importlib.util
from pathlib import Path

import pytest

from scitex_writer._utils._csv_table import render_csv_table

_SCRIPT = Path(__file__).resolve().parents[3] / "scripts/python/csv_to_latex.py"


def _package(csv_file, tmp_path):
    return render_csv_table(csv_file)


def _script(csv_file, tmp_path):
    spec = importlib.util.spec_from_file_location("csv_to_latex_script", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.csv_to_latex(str(csv_file), str(tmp_path / "out.tex"))
    return (tmp_path / "out.tex").read_text(encoding="utf-8")


@pytest.fixture(params=[_package, _script], ids=["package", "script"])
def rows(request, tmp_path):
    """The data rows of a table made from this CSV text."""

    def made(text):
        csv_file = tmp_path / "01_demo.csv"
        csv_file.write_text(text, encoding="utf-8")
        tex = request.param(csv_file, tmp_path)
        body = tex.split("\\midrule", 1)[1].split("\\bottomrule")[0]
        return [
            line.removesuffix(" \\\\").split(" & ")
            for line in body.splitlines()
            if line and not line.startswith(("\\rowcolor", "\\midrule"))
        ]

    return made


@pytest.mark.parametrize(
    "written", ["007", "1e5", "20240115123456789", "NA", "None", "+3", "1E10"]
)
def test_a_name_is_printed_as_it_is_written(rows, written):
    # Arrange
    text = f"Subject,Deaths\n{written},1\n12,2\n"
    # Act
    found = rows(text)
    # Assert
    assert found[0] == [written, "1"]


def test_a_row_of_dots_is_a_row(rows):
    # Arrange
    text = "Group,N\nPlacebo,40\n...,41\nDrug,42\n"
    # Act
    found = rows(text)
    # Assert
    assert found == [["Placebo", "40"], ["...", "41"], ["Drug", "42"]]


def test_the_omitted_rows_are_counted(rows):
    # Arrange
    text = "Group,N\n" + "".join(f"g{n},{n}\n" for n in range(40))
    # Act
    found = rows(text)
    # Assert
    assert (len(found), "... 10 rows omitted ..." in found[28][0]) == (31, True)


def test_numbers_of_a_column_are_still_lined_up(rows):
    # Arrange
    text = "Group,Mean\na,0.5\nb,0.25\nc,3\nd,\n"
    # Act
    found = rows(text)
    # Assert
    assert [row[1] for row in found] == ["0.50", "0.25", "3.00", "--"]


# EOF
