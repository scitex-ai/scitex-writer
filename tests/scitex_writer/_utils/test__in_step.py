"""Which changes of people the original of a paper has not got yet."""

from contextlib import suppress

import pytest
from scitex_sdk.file_versions import FileChanged

from scitex_writer._utils._in_step import (
    begin_from_original,
    changed_paragraphs,
    mark_in_step,
    waiting,
)
from scitex_writer._utils._workspace_files import WorkspaceFiles

PATH = "01_manuscript/contents/introduction.tex"
JA = f"languages/ja/{PATH}"
ENGLISH = "Mice sleep.\n\nThey dream.\n"
JAPANESE = "マウスは眠る。\n\n夢を見る。\n"


@pytest.fixture
def files(tmp_path):
    root = tmp_path.resolve()
    for name, text in {
        "config.yaml": "languages: {original: en, others: [ja], master: ai}\n",
        PATH: ENGLISH,
        JA: JAPANESE,
    }.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return WorkspaceFiles(root)


def _write(files, path, text):
    (files.workspace / path).parent.mkdir(parents=True, exist_ok=True)
    (files.workspace / path).write_text(text, encoding="utf-8")


def _mark(files):
    (one,) = waiting(files)
    mark_in_step(files, one.language, one.path, one.version, one.original_version)


@pytest.fixture
def in_step(files):
    _mark(files)
    return files


def test_texts_nobody_compared_are_said_to_be_unknown(files):
    # Arrange
    expected = [("ja", PATH, "unknown")]
    # Act
    found = [(w.language, w.path, w.side) for w in waiting(files)]
    # Assert
    assert found == expected


def test_nothing_waits_after_an_agent_brought_them_in_step(files):
    # Arrange
    _mark(files)
    # Act
    found = waiting(files)
    # Assert
    assert found == []


def test_a_changed_paragraph_waits_with_its_words_before_and_after(in_step):
    # Arrange
    _write(in_step, JA, JAPANESE.replace("夢を見る。", "よく夢を見る。"))
    # Act
    (one,) = waiting(in_step)
    # Assert
    assert (one.side, one.in_language) == (
        "language",
        [{"before": "夢を見る。", "after": "よく夢を見る。"}],
    )


def test_a_change_of_the_original_waits_for_the_language(in_step):
    # Arrange
    _write(in_step, PATH, ENGLISH + "\nThey wake.\n")
    # Act
    (one,) = waiting(in_step)
    # Assert
    assert (one.side, one.in_original) == (
        "original",
        [{"before": "", "after": "They wake."}],
    )


def test_changes_on_both_sides_have_no_silent_winner(in_step):
    # Arrange
    _write(in_step, JA, JAPANESE + "\n起きる。\n")
    _write(in_step, PATH, ENGLISH + "\nThey wake.\n")
    # Act
    (one,) = waiting(in_step)
    # Assert
    assert one.side == "both"


@pytest.mark.parametrize("path", [JA, PATH])
def test_what_was_written_meanwhile_is_not_taken_for_carried_over(files, path):
    # Arrange
    (one,) = waiting(files)
    _write(files, path, "Written meanwhile.\n")
    # Act
    with suppress(FileChanged):
        mark_in_step(files, "ja", PATH, one.version, one.original_version)
    # Assert
    assert waiting(files)[0].side == "unknown"


NEW = "01_manuscript/contents/outlook.tex"


def test_a_section_the_original_does_not_have_waits(files):
    # Arrange
    _mark(files)
    _write(files, f"languages/ja/{NEW}", "これから。\n")
    # Act
    found = [(w.path, w.side, w.in_language) for w in waiting(files)]
    # Assert
    assert found == [(NEW, "language", [{"before": "", "after": "これから。"}])]


def test_a_new_section_waits_no_more_once_the_original_has_it(files):
    # Arrange
    _mark(files)
    _write(files, f"languages/ja/{NEW}", "これから。\n")
    _write(files, NEW, "What comes next.\n")
    (one,) = waiting(files)
    # Act
    mark_in_step(files, "ja", NEW, one.version, one.original_version)
    # Assert
    assert waiting(files) == []


def test_the_author_s_own_version_waits_with_the_first_change(files):
    # Arrange
    _mark(files)
    own = f"languages/en-x-author/{PATH}"
    begin_from_original(files, "en-x-author", PATH)
    _write(files, own, ENGLISH.replace("dream", "dream a lot"))
    # Act
    found = [(w.language, w.in_language) for w in waiting(files)]
    # Assert
    assert found == [
        ("en-x-author", [{"before": "They dream.", "after": "They dream a lot."}])
    ]


def test_a_translation_with_only_comments_does_not_wait(files):
    # Arrange
    _write(files, JA, "% Mice sleep.\n")
    # Act
    found = waiting(files)
    # Assert
    assert found == []


@pytest.mark.parametrize(
    "after, changes",
    [
        ("One.\n\n\nTwo.  \n", []),
        ("Two.", [{"before": "One.", "after": ""}]),
        ("One.\n\nNew.\n\nTwo.", [{"before": "", "after": "New."}]),
    ],
    ids=["blank lines", "taken out", "put in"],
)
def test_a_change_is_a_paragraph(after, changes):
    # Arrange
    before = "One.\n\nTwo.\n"
    # Act
    found = changed_paragraphs(before, after)
    # Assert
    assert found == changes
