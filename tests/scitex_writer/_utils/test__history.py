"""The steps of a section, and how far each account has read them."""

import pytest

from scitex_writer._utils import _history
from scitex_writer._utils._history import History
from scitex_writer._utils._workspace_files import WorkspaceFiles

SECTION = "01_manuscript/contents/methods.tex"
START = b"We measured sleep."


class Clock:
    now = 1_000_000.0

    def __call__(self):
        return self.now

    def go(self, seconds):
        self.now += seconds


@pytest.fixture
def paper(tmp_path):
    paper = tmp_path.resolve() / "paper"
    (paper / "00_shared").mkdir(parents=True)
    (paper / SECTION).parent.mkdir(parents=True)
    (paper / SECTION).write_bytes(START)
    yield paper


@pytest.fixture
def clock():
    yield Clock()


@pytest.fixture
def history(paper, clock):
    yield History(WorkspaceFiles(paper), SECTION, clock)


def write(history, clock, *texts, account="ada", agent=False, apart=3600):
    before = START
    if history.steps():
        before = history.text(history.steps()[-1].version)
    for text in texts:
        clock.go(apart)
        history.record(before, text, [(account, agent)])
        before = text


def texts(history):
    return [history.text(step.version) for step in history.steps()]


def test_a_new_section_has_no_steps(history):
    # Arrange
    new = history
    # Act
    steps = new.steps()
    # Assert
    assert steps == []


def test_the_text_before_the_first_change_is_a_step_too(history, clock):
    # Arrange
    write(history, clock, b"One.")
    # Act
    kept = texts(history)
    # Assert
    assert kept == [START, b"One."]


def test_a_step_says_which_account_wrote_and_whether_by_an_agent(history, clock):
    # Arrange
    write(history, clock, b"One.", account="17", agent=True)
    # Act
    step = history.steps()[-1]
    # Assert
    assert (step.by, step.at) == ((("17", True),), clock.now)


def test_what_one_account_writes_in_one_go_is_one_step(history, clock):
    # Arrange
    write(history, clock, b"O", b"On", b"One.", apart=60)
    # Act
    kept = texts(history)
    # Assert
    assert kept == [START, b"One."]


@pytest.mark.parametrize(
    "second", [{"account": "bob"}, {"agent": True}, {"apart": _history.ONE_STEP_S + 1}]
)
def test_another_hand_or_a_pause_makes_a_new_step(history, clock, second):
    # Arrange
    write(history, clock, b"One.")
    write(history, clock, b"Two.", **{"apart": 60, **second})
    # Act
    kept = texts(history)
    # Assert
    assert kept == [START, b"One.", b"Two."]


def test_two_who_write_together_are_in_one_step(history, clock):
    # Arrange
    ada, bob = ("ada", False), ("bob", False)
    history.record(START, b"One.", [ada])
    history.record(b"One.", b"One. Two.", [ada, bob])
    # Act
    history.record(b"One. Two.", b"One. Two. Three.", [bob])
    # Assert
    assert [step.by for step in history.steps()] == [(), (ada, bob)]


def test_changes_of_nobody_known_are_steps_of_their_own(history, clock):
    # Arrange
    history.record(START, b"One.")
    # Act
    history.record(b"One.", b"Two.")
    # Assert
    assert texts(history) == [START, b"One.", b"Two."]


def test_a_save_without_a_change_is_no_step(history, clock):
    # Arrange
    write(history, clock, b"One.", b"One.")
    # Act
    kept = texts(history)
    # Assert
    assert kept == [START, b"One."]


def test_two_accounts_have_two_marks(history, clock):
    # Arrange
    write(history, clock, b"One.", b"Two.")
    first, second, third = (step.version for step in history.steps())
    # Act
    history.mark_read("ada", second)
    history.mark_read("bob", third)
    # Assert
    assert (history.read_until("ada"), history.read_until("bob")) == (second, third)


def test_who_has_not_read_has_no_mark(history, clock):
    # Arrange
    write(history, clock, b"One.")
    # Act
    mark = history.read_until("ada")
    # Assert
    assert mark is None


def test_a_mark_is_only_on_a_step_there_is(history, clock):
    # Arrange
    write(history, clock, b"One.")
    # Act
    # Assert
    with pytest.raises(LookupError):
        history.mark_read("ada", "sha256:" + "0" * 64)


def test_what_somebody_has_read_is_not_folded_into_the_next_step(history, clock):
    # Arrange
    write(history, clock, b"One.")
    history.mark_read("bob", history.steps()[-1].version)
    # Act
    write(history, clock, b"One. More.", apart=60)
    # Assert
    assert texts(history) == [START, b"One.", b"One. More."]


def test_the_oldest_steps_go_but_none_that_somebody_has_read(history, clock):
    # Arrange
    write(history, clock, b"0")
    history.mark_read("ada", history.steps()[1].version)
    # Act
    write(history, clock, *(b"%d" % n for n in range(1, _history.STEPS + 5)))
    # Assert
    kept = texts(history)
    assert (len(kept), kept[0], kept[-1]) == (
        _history.STEPS,
        b"0",
        b"%d" % (_history.STEPS + 4),
    )


def test_the_texts_of_steps_that_went_are_gone_too(paper, history, clock):
    # Arrange
    write(history, clock, *(b"%d" % n for n in range(_history.STEPS + 5)))
    # Act
    kept = [p for p in (paper / _history.FOLDER).rglob("*.z")]
    # Assert
    assert len(kept) == len(history.steps())


def test_git_does_not_see_the_steps(paper, history, clock):
    # Arrange
    write(history, clock, b"One.")
    # Act
    said = (paper / _history.FOLDER / ".gitignore").read_text()
    # Assert
    assert said == "*\n"


def test_a_step_is_read_by_its_version_only(history, clock):
    # Arrange
    write(history, clock, b"One.")
    # Act
    # Assert
    with pytest.raises(LookupError):
        history.text("sha256:../../../00_shared/title")


def test_who_goes_back_to_an_earlier_text_does_not_lose_the_one_left(history, clock):
    # Arrange
    write(history, clock, b"A long evening of work.", START, apart=60)
    # Act
    texts = [history.text(step.version) for step in history.steps()]
    # Assert
    assert texts == [START, b"A long evening of work.", START]
