#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_utils/test__pdf_layout.py

"""Layout findings on real PDFs that each test draws with pdfium itself."""

import ctypes
from threading import Thread

import pypdfium2 as pdfium
import pypdfium2.raw as raw
import pytest

from scitex_writer._utils._pdf_images import _PDFIUM_LOCK
from scitex_writer._utils._pdf_layout import layout_findings

WIDTH, HEIGHT, TOP, STEP = 400, 700, 600, 14


def _text(pdf, page, x, y, text, font="Helvetica", size=10):
    item = raw.FPDFPageObj_NewTextObj(pdf.raw, font.encode(), ctypes.c_float(size))
    data = (text + "\0").encode("utf-16-le")
    raw.FPDFText_SetText(item, ctypes.cast(data, ctypes.POINTER(raw.FPDF_WCHAR)))
    raw.FPDFPageObj_Transform(item, 1, 0, 0, 1, x, y)
    raw.FPDFPage_InsertObject(page.raw, item)


def _rule(page, x, low, high):
    _bar(page, x, low, 0.5, high - low)


def _bar(page, x, y, width, height):
    item = raw.FPDFPageObj_CreateNewRect(x, y, width, height)
    raw.FPDFPath_SetDrawMode(item, raw.FPDF_FILLMODE_WINDING, False)
    raw.FPDFPage_InsertObject(page.raw, item)


def _bold(pdf, page, x, y, text):
    _text(pdf, page, x, y, text, font="Helvetica-Bold")


@pytest.fixture
def draw(tmp_path):
    """Return a function that writes one PDF from one drawing step per page."""

    def write(*steps, footer=True):
        pdf = pdfium.PdfDocument.new()
        for number, step in enumerate(steps, 1):
            page = pdf.new_page(WIDTH, HEIGHT)
            step(pdf, page)
            if footer:
                _text(pdf, page, 190, 20, f"{number} / {len(steps)}", size=8)
            page.gen_content()
        target = tmp_path / "paper.pdf"
        pdf.save(target)
        return target

    return write


def _body(lines, last_heading=None):
    def step(pdf, page):
        for n in range(lines):
            _text(pdf, page, 40, TOP - n * STEP, f"Plain sentence number {n}.")
        if last_heading:
            _bold(pdf, page, 40, TOP - lines * STEP, last_heading)

    return step


def _table(edges, columns, head=0, word="word", ruled=False):
    """Columns of text between vertical rules; ``columns`` holds line counts.

    ``ruled`` draws a rule above and below, which makes each column one cell.
    """

    def step(pdf, page):
        for n in range(head):
            _text(pdf, page, 40, TOP - n * STEP, "Lead-in sentence.")
        top = TOP - head * STEP + 12
        low = top - max(columns) * STEP - 8
        for x in edges:
            _rule(page, x, low, top)
        for y in (low, top) if ruled else ():
            _bar(page, edges[0], y, edges[-1] - edges[0], 0.5)
        for left, count in zip(edges, columns):
            for n in range(count):
                _text(pdf, page, left + 3, top - 12 - n * STEP, word)

    return step


def _kinds(path):
    return [(f.page, f.kind) for f in layout_findings(path)]


def _errors(path):
    return [(f.page, f.kind) for f in layout_findings(path) if f.level == "error"]


def test_plain_pages_have_no_findings(draw):
    # Arrange
    path = draw(_body(30), _body(12))
    # Act
    found = _kinds(path)
    # Assert
    assert found == []


def test_heading_alone_at_the_foot_of_a_page_is_reported(draw):
    # Arrange
    path = draw(_body(30, last_heading="4. How we compare"), _body(12))
    # Act
    found = _kinds(path)
    # Assert
    assert found == [(1, "lone-heading")]


def test_larger_plain_heading_at_the_foot_is_reported(draw):
    # Arrange
    def step(pdf, page):
        _body(30)(pdf, page)
        _text(pdf, page, 40, TOP - 31 * STEP, "Methods", size=14)

    path = draw(step, _body(12))
    # Act
    found = _kinds(path)
    # Assert
    assert found == [(1, "lone-heading")]


def test_heading_only_a_tenth_larger_than_the_text_is_reported(draw):
    """Browsers store some fonts without a name, so only the size tells."""

    # Arrange
    def step(pdf, page):
        _body(30)(pdf, page)
        _text(pdf, page, 40, TOP - 31 * STEP, "Methods", size=11)

    path = draw(step, _body(12))
    # Act
    found = _kinds(path)
    # Assert
    assert found == [(1, "lone-heading")]


def test_text_larger_than_a_long_small_table_is_not_a_heading(draw):
    # Arrange
    def step(pdf, page):
        for n in range(30):
            _text(pdf, page, 40, TOP - n * STEP, f"Small table text {n}", size=8)
        for n in range(30, 33):
            _text(pdf, page, 40, TOP - n * STEP, f"Plain sentence number {n}.")

    path = draw(step, step)
    # Act
    found = _kinds(path)
    # Assert
    assert found == []


def test_heading_at_the_end_of_the_last_page_is_not_reported(draw):
    # Arrange
    path = draw(_body(30), _body(12, last_heading="End"))
    # Act
    found = _kinds(path)
    # Assert
    assert found == []


def test_title_page_with_only_large_text_is_not_a_lone_heading(draw):
    # Arrange
    def title(pdf, page):
        for n in range(4):
            _bold(pdf, page, 40, TOP - n * 30, f"Title line {n}")

    path = draw(title, _body(30))
    # Act
    found = _kinds(path)
    # Assert
    assert found == []


def test_bold_total_row_of_a_table_is_not_a_lone_heading(draw):
    # Arrange
    def step(pdf, page):
        _table([40, 200, 360], [9, 10], head=3)(pdf, page)
        _bold(pdf, page, 43, TOP - 12 * STEP, "Total")

    path = draw(step, _body(12))
    # Act
    found = _kinds(path)
    # Assert
    assert found == []


def test_heading_with_a_drawing_below_it_is_not_reported(draw):
    # Arrange
    def step(pdf, page):
        _body(10, last_heading="Figure 1")(pdf, page)
        item = raw.FPDFPageObj_CreateNewRect(40, 100, 300, 200)
        raw.FPDFPath_SetDrawMode(item, raw.FPDF_FILLMODE_WINDING, False)
        raw.FPDFPage_InsertObject(page.raw, item)

    path = draw(step, _body(12))
    # Act
    found = _kinds(path)
    # Assert
    assert found == []


def test_page_that_holds_one_left_over_line_is_reported(draw):
    # Arrange
    path = draw(_body(30), _body(1), _body(12))
    # Act
    found = _kinds(path)
    # Assert
    assert found == [(2, "nearly-empty-page")]


def test_page_number_does_not_hide_a_nearly_empty_page(draw):
    # Arrange
    path = draw(_body(30), _body(1), _body(12), footer=True)
    without = draw(_body(30), _body(1), _body(12), footer=False)
    # Act
    both = (_kinds(path), _kinds(without))
    # Assert
    assert both[0] == both[1]


def test_narrow_column_with_most_of_the_text_is_reported(draw):
    # Arrange
    path = draw(_table([40, 260, 340], [10, 34], word="long wrapped"))
    # Act
    found = _kinds(path)
    # Assert
    assert found == [(1, "squeezed-column")]


def test_columns_as_wide_as_their_text_needs_are_not_reported(draw):
    # Arrange
    path = draw(_table([40, 190, 340], [30, 34], word="a line that fills its cell"))
    # Act
    found = _kinds(path)
    # Assert
    assert found == []


def test_narrow_column_with_little_text_is_not_reported(draw):
    # Arrange
    path = draw(_table([40, 80, 340], [10, 34]))
    # Act
    found = _kinds(path)
    # Assert
    assert found == []


def _figure_file(path):
    """A vector figure as LaTeX includes it: a PDF of its own, with axes."""
    pdf = pdfium.PdfDocument.new()
    page = pdf.new_page(300, 200)
    for x in (20, 90, 160, 230, 290):
        _rule(page, x, 10, 190)
    item = raw.FPDFPageObj_CreateNewRect(30, 20, 200, 120)
    raw.FPDFPath_SetDrawMode(item, raw.FPDF_FILLMODE_WINDING, False)
    raw.FPDFPage_InsertObject(page.raw, item)
    page.gen_content()
    pdf.save(path)
    return pdfium.PdfDocument(path)


def _place(pdf, page, figure, x, y):
    source = raw.FPDF_NewXObjectFromPage(pdf.raw, figure.raw, 0)
    item = raw.FPDF_NewFormObjectFromXObject(source)
    raw.FPDFPageObj_Transform(item, 1, 0, 0, 1, x, y)
    raw.FPDFPage_InsertObject(page.raw, item)
    raw.FPDF_CloseXObject(source)


def test_page_with_one_included_figure_and_its_caption_is_not_empty(draw, tmp_path):
    # Arrange
    figure = _figure_file(tmp_path / "figure.pdf")

    def step(pdf, page):
        _place(pdf, page, figure, 40, 300)
        _text(pdf, page, 40, 280, "Figure 1. An invented example.")

    path = draw(_body(30), step, _body(12))
    # Act
    found = _kinds(path)
    # Assert
    assert found == []


def test_heading_above_an_included_figure_is_not_reported(draw, tmp_path):
    # Arrange
    figure = _figure_file(tmp_path / "figure.pdf")

    def step(pdf, page):
        _body(10, last_heading="Results")(pdf, page)
        _place(pdf, page, figure, 40, 100)

    path = draw(step, _body(12))
    # Act
    found = _kinds(path)
    # Assert
    assert found == []


def test_plot_with_grid_lines_and_dense_labels_is_no_table(draw, tmp_path):
    # Arrange
    figure = _figure_file(tmp_path / "figure.pdf")

    def step(pdf, page):
        _body(8)(pdf, page)
        _place(pdf, page, figure, 40, 200)
        for n in range(16):
            _text(pdf, page, 42, 380 - n * 11, f"{n}.0", size=6)
        _text(pdf, page, 40, 180, "Figure 1. An invented example.")

    path = draw(step, _body(12))
    # Act
    found = _kinds(path)
    # Assert
    assert found == []


def test_heading_at_the_foot_of_the_left_of_two_columns_is_reported(draw):
    # Arrange
    def step(pdf, page):
        for n in range(30):
            _text(pdf, page, 40, TOP - n * STEP, "Plain words on the left", size=9)
            _text(pdf, page, 215, TOP - n * STEP, "Plain words on the right", size=9)
        _text(pdf, page, 215, TOP - 30 * STEP, "Plain words on the right", size=9)
        _bold(pdf, page, 40, TOP - 30 * STEP, "Methods")

    path = draw(step, _body(12))
    # Act
    found = _kinds(path)
    # Assert
    assert found == [(1, "lone-heading")]


def test_heading_with_text_below_it_in_the_left_of_two_columns_is_fine(draw):
    # Arrange
    def step(pdf, page):
        for n in range(30):
            _text(pdf, page, 215, TOP - n * STEP, "Plain words on the right", size=9)
            if n != 28:
                _text(pdf, page, 40, TOP - n * STEP, "Plain words on the left", size=9)
        _bold(pdf, page, 40, TOP - 28 * STEP, "Methods")

    path = draw(step, _body(12))
    # Act
    found = _kinds(path)
    # Assert
    assert found == []


def test_bold_first_cell_in_the_last_row_of_a_table_without_rules_is_fine(draw):
    # Arrange
    def step(pdf, page):
        for n in range(20):
            _text(pdf, page, 40, TOP - n * STEP, "Item" + " and more" * (n % 4), size=9)
            _text(pdf, page, 300, TOP - n * STEP, str(10 ** (n % 5)), size=9)
        _text(pdf, page, 40, TOP - 20 * STEP, "Total", "Helvetica-Bold", 9)
        _text(pdf, page, 300, TOP - 20 * STEP, "99", size=9)

    path = draw(step, _body(12))
    # Act
    found = _kinds(path)
    # Assert
    assert found == []


def _entries(pdf, page):
    """A narrow column of short entries beside a wide, nearly empty one."""
    for x in (40, 80, 360):
        _rule(page, x, 300, 620)
    for n in range(20):
        _text(pdf, page, 43, TOP - n * STEP, f"{n}.12")
    _text(pdf, page, 83, TOP, "The same for all rows.")


def _last_line(text, font="Helvetica-Bold", size=10):
    def step(pdf, page):
        _body(30)(pdf, page)
        _text(pdf, page, 40, TOP - 31 * STEP, text, font, size)

    return step


def _part_with_subtitle(pdf, page):
    _text(pdf, page, 150, 400, "Part II", "Helvetica-Bold", 20)
    _text(pdf, page, 150, 370, "What came after")


BAD = {
    "heading at the foot": [_last_line("Discussion"), _body(12)],
    "heading with a sample size": [_last_line("Second analysis (n = 9)"), _body(12)],
    "heading with a full stop": [_last_line("2. Methods."), _body(12)],
    "one line left over": [_body(30), _body(1)],
    "narrow column": [_table([40, 80, 360], [30, 2], word="wrapped")],
    "narrow cell": [_table([40, 80, 360], [30, 2], word="wrapped", ruled=True)],
}
GOOD = {
    "plain pages": [_body(30), _body(12)],
    "bold sentence at the foot": [_last_line("All was read twice."), _body(12)],
    "equation at the foot": [_last_line("a = b + c", "Helvetica", 16), _body(12)],
    "expression at the foot": [_last_line("a(x) + b(x)", "Helvetica", 16), _body(12)],
    "divider": [_body(30), _body(0, last_heading="Appendix"), _body(12)],
    "divider with a subtitle": [_body(30), _part_with_subtitle, _body(12)],
    "colophon": [_body(30), _body(12), _body(1)],
    "back cover": [_body(30), _body(0, last_heading="Thank you")],
    "column of numbers": [_entries],
}


@pytest.mark.parametrize("steps", BAD.values(), ids=BAD)
def test_every_bad_paper_is_at_least_a_place_to_look_at(draw, steps):
    # Arrange
    path = draw(*steps)
    # Act
    found = _kinds(path)
    # Assert
    assert found


@pytest.mark.parametrize("steps", GOOD.values(), ids=GOOD)
def test_no_good_paper_has_an_error(draw, steps):
    # Arrange
    path = draw(*steps)
    # Act
    found = _errors(path)
    # Assert
    assert found == []


def test_text_wrapped_in_a_narrow_cell_between_rules_is_an_error(draw):
    # Arrange
    path = draw(*BAD["narrow cell"])
    # Act
    found = _errors(path)
    # Assert
    assert found == [(1, "squeezed-column")]


def test_long_narrow_column_without_rules_is_only_a_place_to_look_at(draw):
    # Arrange
    path = draw(*BAD["narrow column"])
    # Act
    found = [(f.level, f.kind) for f in layout_findings(path)]
    # Assert
    assert found == [("look", "squeezed-column")]


def test_last_page_with_one_line_left_over_is_only_a_place_to_look_at(draw):
    # Arrange
    path = draw(*BAD["one line left over"])
    # Act
    found = [(f.level, f.page, f.kind) for f in layout_findings(path)]
    # Assert
    assert found == [("look", 2, "left-over-lines")]


@pytest.mark.parametrize("x, y", [(300, 400), (-8, 300), (40, -4), (40, 696)])
def test_line_that_runs_off_any_side_of_the_page_is_an_error(draw, x, y):
    # Arrange
    def step(pdf, page):
        _body(20)(pdf, page)
        _text(pdf, page, x, y, "A line that is too long for its place")

    path = draw(step)
    # Act
    found = _errors(path)
    # Assert
    assert found == [(1, "text-cut-off")]


def test_text_wholly_outside_the_page_is_not_cut_off(draw):
    """Printers put marks beside the page; no reader misses them."""

    # Arrange
    def step(pdf, page):
        _body(20)(pdf, page)
        _text(pdf, page, WIDTH + 20, 295, "proof 7")

    path = draw(step)
    # Act
    found = _errors(path)
    # Assert
    assert found == []


def _over(text, dx=2, dy=3, size=10, mode=None):
    """Print ``text`` over the first of twenty lines of text."""

    def step(pdf, page):
        _body(20)(pdf, page)
        _text(pdf, page, 40 + dx, TOP + dy, text, size=size)
        if mode is not None:
            item = raw.FPDFPage_GetObject(page.raw, raw.FPDFPage_CountObjects(page) - 1)
            raw.FPDFTextObj_SetTextRenderMode(item, mode)

    return step


def test_text_printed_over_other_text_is_an_error(draw):
    # Arrange
    path = draw(_over("Another remark in the same place"))
    # Act
    found = _errors(path)
    # Assert
    assert found == [(1, "text-overlap")]


@pytest.mark.parametrize(
    "step",
    [
        _over("Plain sentence number 0.", dx=0.3, dy=0),
        _over("DRAFT", dx=10, dy=-20, size=60),
        _over("Another remark", mode=raw.FPDF_TEXTRENDERMODE_INVISIBLE),
    ],
    ids=["printed twice to look bold", "watermark", "invisible text of a scan"],
)
def test_letters_that_overlap_on_purpose_are_no_error(draw, step):
    # Arrange
    path = draw(step)
    # Act
    found = _errors(path)
    # Assert
    assert found == []


def test_reading_waits_while_another_thread_uses_pdfium(draw):
    # Arrange
    path = draw(_body(30), _body(1), _body(12))
    found = []
    reader = Thread(target=lambda: found.extend(_kinds(path)))
    # Act
    with _PDFIUM_LOCK:
        reader.start()
        reader.join(0.3)
        waited = reader.is_alive() and not found
    reader.join(10)
    # Assert
    assert (waited, found) == (True, [(2, "nearly-empty-page")])


def test_message_names_the_heading(draw):
    # Arrange
    path = draw(_body(30, last_heading="4. How we compare"), _body(12))
    # Act
    message = layout_findings(path)[0].message
    # Assert
    assert "4. How we compare" in message


def test_file_that_is_no_pdf_raises(tmp_path):
    # Arrange
    path = tmp_path / "broken.pdf"
    path.write_text("not a PDF")
    # Act
    call = pytest.raises(ValueError, match="broken.pdf")
    # Assert
    with call:
        layout_findings(path)
