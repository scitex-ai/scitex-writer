#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_utils/test__csv_table_thousands.py

"""1000 is printed as 1,000 where it is an amount, and stays 1000 where it is a name."""

import pytest

from scitex_writer._utils._csv_table import group_thousands, render_csv_table


def _second_column(tmp_path, header, cells):
    csv_file = tmp_path / "01_demo.csv"
    lines = [f"Row,{header}"] + [f'r{i},"{c}"' for i, c in enumerate(cells)]
    csv_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    body = render_csv_table(csv_file).split("\\midrule", 1)[1].split("\\bottomrule")[0]
    return [
        line.removesuffix(" \\\\").split(" & ")[1]
        for line in body.splitlines()
        if " & " in line
    ]


@pytest.mark.parametrize(
    "written, printed",
    [
        ("1000", "1,000"),
        ("21212", "21,212"),
        ("1234567.50", "1,234,567.50"),
        ("-4000", "-4,000"),
        ("999", "999"),
        ("0.12345", "0.12345"),
        ("1,497", "1,497"),
        ("1e5", "1e5"),
        ("007", "007"),
    ],
)
def test_only_the_whole_part_of_a_long_number_is_grouped(written, printed):
    # Arrange
    text = written
    # Act
    found = group_thousands(text)
    # Assert
    assert found == printed


def test_an_amount_column_is_grouped(tmp_path):
    # Arrange
    cells = ["980", "1497", "21212"]
    # Act
    found = _second_column(tmp_path, "Windows", cells)
    # Assert
    assert found == ["980", "1,497", "21,212"]


def test_an_amount_that_looks_like_a_year_is_grouped_beside_others(tmp_path):
    # Arrange
    cells = ["2024", "3216"]
    # Act
    found = _second_column(tmp_path, "Windows", cells)
    # Assert
    assert found == ["2,024", "3,216"]


@pytest.mark.parametrize(
    "header, cells",
    [
        ("Year", ["2024", "2150"]),
        ("Published", ["1998", "2024"]),
        ("PMID", ["31452104", "9377276"]),
        ("job_id", ["37943000", "62937499"]),
        ("patientID", ["10021", "10022"]),
        ("Windows", ["1497", "many"]),
        ("Windows", [r"\textbf{1497}", "2911 $n$"]),
    ],
)
def test_names_and_authored_cells_stay_as_written(tmp_path, header, cells):
    # Arrange
    written = list(cells)
    # Act
    found = _second_column(tmp_path, header, cells)
    # Assert
    assert found == written


def test_the_first_column_names_the_rows(tmp_path):
    # Arrange
    csv_file = tmp_path / "01_demo.csv"
    csv_file.write_text("Subject,Windows\n10021,1497\n", encoding="utf-8")
    # Act
    tex = render_csv_table(csv_file)
    # Assert
    assert "10021 & 1,497" in tex
