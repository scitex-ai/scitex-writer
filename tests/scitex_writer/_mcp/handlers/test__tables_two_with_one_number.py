#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_mcp/handlers/test__tables_two_with_one_number.py

"""Two tables or two figures with the same number are both printed."""

import pytest

from scitex_writer._mcp.handlers import _figures_tex, _tables_pipeline


@pytest.fixture
def tables(tmp_path):
    compiled = tmp_path / "compiled"
    compiled.mkdir()
    for name in ("01_age", "01_dose", "02_sex"):
        (compiled / f"{name}.tex").write_text(f"TABLE {name}\n", encoding="utf-8")
    result = _tables_pipeline.gather_table_tex_files(compiled, compiled / "FINAL.tex")
    return compiled, result


@pytest.fixture
def figures(tmp_path):
    compiled, media, jpg = (tmp_path / d for d in ("compiled", "media", "jpg"))
    for folder in (compiled, media, jpg):
        folder.mkdir()
    for name in ("01_age", "01_dose"):
        caption = f"\\caption{{FIGURE {name}}}\n"
        (compiled / f"{name}.tex").write_text(caption, encoding="utf-8")
        (media / f"{name}.tex").write_text(caption, encoding="utf-8")
        (jpg / f"{name}.jpg").write_bytes(b"")
    result = _figures_tex.compile_figure_tex_files(
        media, jpg, compiled, compiled / "FINAL.tex", "0.7"
    )
    return compiled, result


def test_the_place_of_a_table_number_prints_all_its_tables(tables):
    # Arrange
    compiled, _ = tables
    # Act
    text = (compiled / "_placeable/01.tex").read_text(encoding="utf-8")
    # Assert
    assert "TABLE 01_age" in text and "TABLE 01_dose" in text


def test_the_tables_are_named(tables):
    # Arrange
    _, result = tables
    # Act
    warnings = result["warnings"]
    # Assert
    assert len(warnings) == 1 and "number 01: 01_age, 01_dose" in warnings[0]


def test_the_place_of_a_figure_number_prints_all_its_figures(figures):
    # Arrange
    compiled, _ = figures
    # Act
    text = (compiled / "_placeable/01.tex").read_text(encoding="utf-8")
    # Assert
    assert "FIGURE 01_age" in text and "FIGURE 01_dose" in text


def test_the_figures_are_named(figures):
    # Arrange
    _, result = figures
    # Act
    warnings = result["warnings"]
    # Assert
    assert len(warnings) == 1 and "number 01: 01_age, 01_dose" in warnings[0]


# EOF
