"""The page on which each section of a paper begins, from the PDF's own headings."""

import io

import pytest
from pypdf import PdfWriter

from scitex_writer._utils._pdf_places import headings, places


def _pdf(*titles):
    """A PDF with one page for each title; a title in a tuple stands below the one before."""
    writer = PdfWriter()
    above = None
    for page, title in enumerate(titles):
        writer.add_blank_page(width=200, height=200)
        if isinstance(title, tuple):
            writer.add_outline_item(title[0], page, parent=above)
        elif title:
            above = writer.add_outline_item(title, page)
    data = io.BytesIO()
    writer.write(data)
    data.seek(0)
    return data


def test_each_section_has_the_page_of_its_heading():
    # Arrange
    pdf = _pdf("Abstract", None, "1 Introduction", "Results")
    texts = [
        ("abstract.tex", r"\pdfbookmark[1]{Abstract}{abstract} We rested."),
        ("introduction.tex", "\\section{Introduction}\nText."),
        ("results.tex", r"\section*{Results}"),
    ]
    # Act
    found = [(place["path"], place["page"]) for place in places(pdf, texts)]
    # Assert
    assert found == [("abstract.tex", 1), ("introduction.tex", 3), ("results.tex", 4)]


@pytest.mark.parametrize(
    "printed, written",
    [
        ("はじめに", r"\section{はじめに}"),
        ("Sleep and rest", r"\section{Sleep and \textit{rest}}"),
        ("2.1 Methods", r"\section[Short]{Methods}"),
        ("Results", "% \\section{Older}\n\\section{Results}"),
    ],
    ids=["Japanese", "command", "number", "comment"],
)
def test_a_title_is_found_however_it_is_written(printed, written):
    # Arrange
    pdf = _pdf(None, printed)
    # Act
    found = places(pdf, [("a.tex", written)])
    # Assert
    assert found == [{"path": "a.tex", "page": 2}]


def test_a_section_that_is_not_in_the_list_is_left_out():
    # Arrange
    pdf = _pdf("Introduction")
    # Act
    found = places(pdf, [("title.tex", r"\title{Rest}"), ("m.tex", r"\section{Methods}")])
    # Assert
    assert found == []


def test_headings_below_others_are_read_too():
    # Arrange
    pdf = _pdf("Paper", ("Methods",))
    # Act
    found = headings(pdf)
    # Assert
    assert found == [("Paper", 1), ("Methods", 2)]


def test_a_file_that_is_no_pdf_has_no_headings():
    # Arrange
    broken = io.BytesIO(b"no pdf")
    # Act
    found = headings(broken)
    # Assert
    assert found == []
