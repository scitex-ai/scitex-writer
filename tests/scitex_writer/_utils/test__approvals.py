"""An approval names one version, and nothing but a person's own word makes it."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from scitex_writer._utils._approvals import (
    FOLDER,
    Approvals,
    Broken,
    Changed,
    NotApproved,
    OnlyPeople,
    Unreadable,
)
from scitex_writer._utils._workspace_files import WorkspaceFiles

METHODS = "01_manuscript/contents/methods.tex"
LITERATURE = "00_shared/bib_files/bibliography.bib"
FIGURE = "01_manuscript/contents/figures/caption_and_media/01_sleep.png"
AUTHORS = ["ada", "seat-7"]


@pytest.fixture
def paper(tmp_path):
    for name in (METHODS, LITERATURE, FIGURE):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("We measured sleep.\n", encoding="utf-8")
    yield tmp_path


@pytest.fixture
def approvals(paper):
    yield Approvals(WorkspaceFiles(paper))


@pytest.fixture
def approved(approvals):
    for who in AUTHORS:
        approvals.approve(who, approvals.version().name)
    yield approvals


@pytest.mark.parametrize(
    "authors, all_of_them",
    [(AUTHORS, True), ([*AUTHORS, "bob"], False), ([], False)],
    ids=["all", "one is missing", "no authors"],
)
def test_a_paper_is_approved_when_every_author_said_so(approved, authors, all_of_them):
    # Arrange
    asked = authors
    # Act
    said = approved.all_approved(asked)
    # Assert
    assert said is all_of_them


@pytest.mark.parametrize("path", [METHODS, FIGURE, LITERATURE])
def test_after_a_change_it_is_open_again_and_says_what_changed(approved, paper, path):
    # Arrange
    (paper / path).write_text("Another one.")
    # Act
    ada = approved.standing()["ada"]
    # Assert
    assert (ada.approved, ada.changed) == (False, (path,))


def test_a_new_file_opens_it_again(approved, paper):
    # Arrange
    (paper / "01_manuscript/contents/results.tex").write_text("New.")
    # Act
    said = approved.all_approved(AUTHORS)
    # Assert
    assert said is False


@pytest.mark.parametrize(
    "path",
    [
        "01_manuscript/manuscript.pdf",
        "01_manuscript/contents/figures/compiled/FINAL.tex",
        "01_manuscript/contents/wordcount.tex",
        "languages/ja/01_manuscript/contents/methods.tex",
    ],
)
def test_a_compilation_and_a_translation_make_no_other_version(approved, paper, path):
    # Arrange
    (paper / path).parent.mkdir(parents=True, exist_ok=True)
    (paper / path).write_text("Made anew.")
    # Act
    said = approved.all_approved(AUTHORS)
    # Assert
    assert said is True


def test_nobody_approves_a_version_that_is_no_longer_there(approvals, paper):
    # Arrange
    read = approvals.version().name
    (paper / METHODS).write_text("Changed meanwhile.")
    # Act
    # Assert
    with pytest.raises(Changed):
        approvals.approve("ada", read)


def test_an_agent_does_not_approve(approvals):
    # Arrange
    read = approvals.version().name
    # Act
    # Assert
    with pytest.raises(OnlyPeople):
        approvals.approve("ada", read, agent=True)


def test_who_takes_it_back_has_not_approved(approved):
    # Arrange
    approved.take_back("seat-7")
    # Act
    said = approved.all_approved(AUTHORS)
    # Assert
    assert said is False


def test_nothing_that_was_said_is_removed(approved):
    # Arrange
    approved.take_back("ada")
    # Act
    said = [(event.number, event.who, event.what) for event in approved.events()]
    # Assert
    assert said == [
        (1, "ada", "approved"),
        (2, "seat-7", "approved"),
        (3, "ada", "taken back"),
    ]


def test_what_was_not_approved_cannot_be_taken_back(approvals):
    # Arrange
    who = "ada"
    # Act
    # Assert
    with pytest.raises(LookupError):
        approvals.take_back(who)


def test_the_approved_text_can_be_read_later(approved, paper):
    # Arrange
    version = approved.events()[0].version
    (paper / METHODS).write_text("Another one.")
    # Act
    text = approved.text(version, METHODS)
    # Assert
    assert text == b"We measured sleep.\n"


def test_two_who_approve_at_the_same_moment_are_both_kept(approvals):
    # Arrange
    read, people = approvals.version().name, [f"seat-{n}" for n in range(12)]
    # Act
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda who: approvals.approve(who, read), people))
    # Assert
    assert approvals.all_approved(people) is True


def test_a_file_that_cannot_be_read_approves_nothing(approved, paper):
    # Arrange
    (paper / FOLDER / "events.json").write_text("broken")
    # Act
    # Assert
    with pytest.raises(Broken):
        approved.all_approved(AUTHORS)


def test_what_is_handed_to_a_journal_names_the_version_and_who_approved_it(approved):
    # Arrange
    names = {"ada": "Ada", "seat-7": "Bob"}
    # Act
    handed = approved.handover(names)
    # Assert
    assert (handed["version"], [one["name"] for one in handed["approvals"]]) == (
        approved.version().name,
        ["Ada", "Bob"],
    )


def test_nothing_is_handed_over_while_an_author_is_missing(approved):
    # Arrange
    names = {"ada": "Ada", "seat-7": "Bob", "eve": "Eve"}
    # Act
    # Assert
    with pytest.raises(NotApproved, match="Eve"):
        approved.handover(names)


def test_a_folder_with_the_name_of_a_text_is_no_text(approvals, paper):
    # Arrange: the template has one
    before = approvals.version().name
    (paper / "02_supplementary/contents/figures/.tex").mkdir(parents=True)
    # Act
    after = approvals.version().name
    # Assert
    assert after == before


def test_a_link_to_a_folder_with_the_name_of_a_text_is_still_named(approvals, paper):
    # Arrange
    (paper / "01_manuscript/contents/link.tex").symlink_to(paper)
    # Act
    # Assert
    with pytest.raises(Unreadable):
        approvals.version()
