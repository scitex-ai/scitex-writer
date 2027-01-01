"""The other language by the path of the editor, the Hub and the tools.

A real worker process with a small engine in place of LaTeX (``_slot_support``):
it writes a one-page PDF with the texts it was given, and the language it was
told, behind the page.
"""

import json

import pytest
from pypdf import PdfWriter

from scitex_writer import compile as port
from scitex_writer._compile import _slot_queue as queue
from scitex_writer._compile._language_turn import copy_turn
from scitex_writer._compile._slot_files import SlotUnavailable
from scitex_writer._compile._turned_off import COMPILE_SLOTS_ENV

from ._slot_support import new_slot, workers

ENGINE = """#!/bin/bash
cd "$PROJECT_ROOT"
[ -e fail ] && { echo broken >&2; exit 3; }
{ cat "$(dirname "$0")/page.pdf"; cat 01_manuscript/contents/title.tex; cat .writer-language 2>/dev/null; } \\
  > 01_manuscript/manuscript.pdf
echo '{}' > 01_manuscript/manuscript.pdf-anchors.json
"""


@pytest.fixture
def paper(tmp_path):
    root = tmp_path / "paper"
    for folder in ("", "languages/ja/"):
        (root / folder / "01_manuscript/contents").mkdir(parents=True)
    (root / "00_shared").mkdir()
    (root / "config.yaml").write_text("languages: {original: en, others: [ja]}\n")
    (root / "01_manuscript/contents/title.tex").write_text("Light\n")
    (root / "01_manuscript/manuscript.pdf").write_text("the English PDF")
    (root / "languages/ja/01_manuscript/contents/title.tex").write_text("light, ja\n")
    return root


@pytest.fixture
def place(tmp_path):
    """A running compile place, named by the variable a server names it with."""
    import os

    engine = tmp_path / "engine"
    engine.mkdir()
    page = PdfWriter()
    page.add_blank_page(width=100, height=100)
    page.write(engine / "page.pdf")
    (engine / "compile.sh").write_text(ENGINE)
    slot, before = new_slot(tmp_path / "slot"), os.environ.get(COMPILE_SLOTS_ENV)
    os.environ[COMPILE_SLOTS_ENV] = str(slot)
    try:
        with workers(slot, engine, tmp_path / "work"):
            yield slot
    finally:
        if before is None:
            del os.environ[COMPILE_SLOTS_ENV]
        else:
            os.environ[COMPILE_SLOTS_ENV] = before


def test_the_texts_and_the_language_reach_the_compile_place(paper, place):
    # Arrange
    pdf = paper / "01_manuscript/manuscript.ja.pdf"
    # Act
    answer = port.manuscript(str(paper), language="ja")
    # Assert
    assert (answer.get("output_pdf"), pdf.read_bytes()[-13:]) == (
        str(pdf),
        b"light, ja\nja\n",
    )


def test_the_original_pdf_stays(paper, place):
    # Arrange
    pdf = paper / "01_manuscript/manuscript.pdf"
    # Act
    port.manuscript(str(paper), language="ja")
    # Assert
    assert pdf.read_text() == "the English PDF"


def test_the_version_says_its_language(paper, place):
    # Arrange
    note = paper / "01_manuscript/manuscript.ja.pdf-translation.json"
    # Act
    port.manuscript(str(paper), language="ja")
    # Assert
    assert json.loads(note.read_text())["language"] == "ja"


def test_a_failed_compile_brings_nothing_back(paper, place):
    # Arrange
    (paper / "fail").write_text("")
    # Act
    answer = port.manuscript(str(paper), language="ja")
    # Assert
    assert (answer["success"], (paper / "01_manuscript/manuscript.ja.pdf-translation.json").exists()) == (
        False,
        False,
    )


def test_a_language_the_paper_does_not_have_is_answered_in_words(paper, place):
    # Arrange
    asked = "fr"
    # Act
    answer = port.manuscript(str(paper), language=asked)
    # Assert
    assert (answer["reason"], "'fr'" in answer["error"]) == ("unknown-language", True)


def test_a_copy_stands_in_the_queue_under_its_paper(paper, tmp_path):
    # Arrange
    copy = tmp_path / "copy"
    # Act
    with queue.standing_for(paper, "manuscript ja"):
        inside = queue.asked_for(copy, "manuscript")
    # Assert
    assert (inside, queue.asked_for(copy, "manuscript")) == (
        (paper.resolve(), "manuscript ja"),
        (copy, "manuscript"),
    )


def test_a_version_is_behind_a_new_text_not_behind_a_new_pdf(paper, place):
    # Arrange
    port.manuscript(str(paper), language="ja")
    # Act
    seen = []
    for changed in ("01_manuscript/manuscript.pdf", "01_manuscript/contents/title.tex"):
        (paper / changed).write_text("new")
        [version] = port.language_versions(str(paper))
        seen.append(version["texts_unchanged"])
    # Assert
    assert seen == [True, False]


def test_a_version_has_the_names_of_the_original(paper, place):
    # Arrange
    port.manuscript(str(paper), language="ja")
    # Act
    [version] = port.language_versions(str(paper))
    # Assert
    assert sorted(version["files"]) == [
        "manuscript.pdf",
        "manuscript.pdf-anchors.json",
        "manuscript.pdf-translation.json",
    ]


# EOF


# ---- a copy of the paper takes room on the server's disk


def test_a_paper_that_is_too_large_is_not_copied(paper, place):
    # Arrange
    with open(paper / "01_manuscript/film.mp4", "wb") as film:
        film.truncate(401 * 1024**2)  # takes no room itself
    # Act
    answer = port.manuscript(str(paper), language="ja")
    # Assert
    assert answer["reason"] == "project-too-large"


def test_a_person_has_one_copy_at_a_time(paper, place):
    # Arrange
    second = copy_turn(paper, wait_seconds=0.3)
    # Act
    # Assert
    with copy_turn(paper), pytest.raises(SlotUnavailable, match="Many people"):
        second.__enter__()


def test_there_are_no_more_copies_than_compile_places(paper, place):
    # Arrange
    second = copy_turn(paper, wait_seconds=0.3)
    # Act
    # Assert
    with queue.compiling_for("ada"), copy_turn(paper):
        with queue.compiling_for("bob"), pytest.raises(SlotUnavailable):
            second.__enter__()


def test_the_next_copy_begins_when_the_one_before_has_ended(paper, place):
    # Arrange
    with copy_turn(paper):
        pass
    # Act
    with copy_turn(paper, wait_seconds=0.3) as has_a_turn:
        pass
    # Assert
    assert has_a_turn is True


def test_on_the_persons_own_computer_nobody_waits(paper):
    # Arrange
    second = copy_turn(paper, wait_seconds=0)
    # Act
    with copy_turn(paper), second as has_a_turn:
        pass
    # Assert
    assert has_a_turn is True
