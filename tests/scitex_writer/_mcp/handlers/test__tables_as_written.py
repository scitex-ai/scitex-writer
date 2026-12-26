#!/usr/bin/env python3
# File: tests/scitex_writer/_mcp/handlers/test__tables_as_written.py

"""The compile prints a table's numbers as they are, and says what changed."""

import datetime

import pytest

from scitex_writer._mcp.handlers import _tables_pipeline

_TABLES = "01_manuscript/contents/tables"
_CONFIG = f"""tables:
  dir: "./{_TABLES}"
  caption_media_dir: "./{_TABLES}/caption_and_media"
  compiled_dir: "./{_TABLES}/compiled"
  compiled_file: "./{_TABLES}/compiled/FINAL.tex"
"""


@pytest.fixture
def project(tmp_path):
    """A paper whose last compile, with an older writer, rounded its table."""
    for folder in ("config", f"{_TABLES}/caption_and_media", f"{_TABLES}/compiled"):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "config/config_manuscript.yaml").write_text(_CONFIG)
    (tmp_path / _TABLES / "caption_and_media/01_tests.csv").write_text(
        "Test,p\nage,0.04996\ndose,0.5\n"
    )
    (tmp_path / _TABLES / "compiled/01_tests.tex").write_text(
        "\\begin{tabular}{lr}\nage & 0.05 \\\\\ndose & 0.50 \\\\\n\\end{tabular}\n"
    )
    return tmp_path


def test_the_compiled_table_has_the_numbers_of_the_csv(project):
    # Arrange
    compiled = project / _TABLES / "compiled/01_tests.tex"
    # Act
    _tables_pipeline.process(str(project))
    # Assert
    text = compiled.read_text()
    assert "age & 0.04996 \\\\" in text and "dose & 0.5 \\\\" in text


def test_the_compile_says_once_that_the_numbers_changed(project):
    # Arrange
    expected = "01_tests: 1 number(s) are now printed as the CSV has them."
    # Act
    said = [_tables_pipeline.process(str(project))["warnings"] for _ in range(2)]
    # Assert
    assert [[expected in line for line in lines] for lines in said] == [[True], []]


def test_an_excel_sheet_keeps_whole_numbers_and_all_digits(tmp_path):
    # Arrange
    pd = pytest.importorskip("pandas")
    pytest.importorskip("openpyxl")
    sheet = tmp_path / "01_a.xlsx"
    pd.DataFrame({"n": [5, None], "p": [0.04996, 0.1 + 0.2], "id": ["NA", "x"]}).to_excel(
        sheet, index=False
    )
    # Act
    _tables_pipeline.xlsx_to_csv(sheet, tmp_path / "01_a.csv")
    # Assert
    assert (tmp_path / "01_a.csv").read_text() == "n,p,id\n5,0.04996,NA\n,0.3,x\n"


@pytest.mark.parametrize(
    ("number", "shown_as", "written"),
    [
        (0.4, "0.00", "0.40"),
        (0.4, "General", "0.4"),
        (5, "0.0", "5.0"),
        (1000, "#,##0.00", "1000.00"),
        (0.04996, "0.00", "0.04996"),
        (-0.5, "0.000", "-0.500"),
        (0.25, "0.0%", "0.25"),
        ("0.4", "0.00", "0.4"),
    ],
)
def test_an_excel_number_keeps_the_zeros_excel_shows(
    tmp_path, number, shown_as, written
):
    # Arrange
    openpyxl = pytest.importorskip("openpyxl")
    pytest.importorskip("pandas")
    book = openpyxl.Workbook()
    book.active.append(["id", "p"])
    book.active.append(["a", number])
    book.active["B2"].number_format = shown_as
    book.save(tmp_path / "01_a.xlsx")
    # Act
    _tables_pipeline.xlsx_to_csv(tmp_path / "01_a.xlsx", tmp_path / "01_a.csv")
    # Assert
    assert (tmp_path / "01_a.csv").read_text() == f"id,p\na,{written}\n"


@pytest.mark.parametrize(
    ("second", "written"),
    [
        (None, "a,2020-01-01\nb,\n"),
        (datetime.date(2020, 1, 2), "a,2020-01-01\nb,2020-01-02\n"),
        ("unknown", "a,2020-01-01\nb,unknown\n"),
        (datetime.datetime(2020, 1, 2, 9, 30), "a,2020-01-01 00:00:00\nb,2020-01-02 09:30:00\n"),
    ],
    ids=["empty", "date", "text", "time"],
)
def test_an_excel_date_gets_no_time(tmp_path, second, written):
    # Arrange
    pd = pytest.importorskip("pandas")
    pytest.importorskip("openpyxl")
    sheet = tmp_path / "01_a.xlsx"
    days = [datetime.date(2020, 1, 1), second]
    frame = pd.DataFrame({"id": ["a", "b"], "day": pd.Series(days, dtype=object)})
    frame.to_excel(sheet, index=False)
    # Act
    _tables_pipeline.xlsx_to_csv(sheet, tmp_path / "01_a.csv")
    # Assert
    assert (tmp_path / "01_a.csv").read_text() == f"id,day\n{written}"


# EOF
