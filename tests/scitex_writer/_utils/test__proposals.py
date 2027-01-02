"""Writer keeps one reviewed manuscript revision per accepted proposal."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest
from PIL import Image
from scitex_sdk.file_versions import file_version
from scitex_sdk.host import AccessError

from scitex_writer import figures, tables
from scitex_writer._ports.project_figures import add_project_figure
from scitex_writer._utils._approvals import OnlyPeople, Unreadable
from scitex_writer._utils._proposals import MissingSource, ProposalBook, StaleBase
from scitex_writer._utils._workspace_files import WorkspaceFiles

RESULTS = "01_manuscript/contents/results.tex"
METHODS = "01_manuscript/contents/methods.tex"
BEFORE = "The mice rested."
AFTER = "The mice rested during the day."


@pytest.fixture
def book(tmp_path):
    files = WorkspaceFiles(tmp_path)
    files.write_text(RESULTS, BEFORE + "\n")
    files.write_text(METHODS, "We measured sleep.\n")
    yield ProposalBook(files)


def _refusal(book, proposal):
    """The kind of error that stops bob from accepting; None when he can."""
    try:
        book.decide(proposal["id"], "accept", "bob")
    except (StaleBase, MissingSource) as error:
        return type(error)
    return None


def test_concurrent_accepts_produce_one_revision(book):
    # Arrange
    proposal = book.propose(book.status()["base"], RESULTS, BEFORE, AFTER, "ada")
    both = Barrier(2)

    def accept(person):
        both.wait(timeout=5)
        return book.decide(proposal["id"], "accept", person)

    # Act
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(accept, ["bob", "rita"])
    revision = first["revision"]
    # Assert
    assert (
        second["revision"],
        len(book.status()["revisions"]),
        book.read_revision(revision, RESULTS),
        book.read_revision(revision, METHODS),
    ) == (revision, 1, AFTER + "\n", "We measured sleep.\n")


def test_a_changed_section_elsewhere_makes_the_whole_base_stale(book):
    # Arrange
    proposal = book.propose(book.status()["base"], RESULTS, BEFORE, AFTER, "ada")
    book.files.write_text(METHODS, "We changed the method.\n")
    # Act
    refusal = _refusal(book, proposal)
    # Assert
    assert (refusal, book.status()["revisions"]) == (StaleBase, [])


def test_an_unsourced_number_stays_in_the_proposal(book):
    # Arrange
    draft = "The mice rested for 12 seconds."
    proposal = book.propose(book.status()["base"], RESULTS, BEFORE, draft, "ada")
    # Act
    refusal = _refusal(book, proposal)
    # Assert
    assert (refusal, book.status()["revisions"]) == (MissingSource, [])


def _pending(book, after=AFTER):
    return book.propose(book.status()["base"], RESULTS, BEFORE, after, "ada")["id"]


def test_a_proposal_is_taken_although_another_section_changed(book):
    # Arrange
    number = _pending(book)
    book.files.write_text(METHODS, "We changed the method.\n")
    # Act
    taken = book.decide(number, "apply", "bob")
    # Assert
    assert (taken["state"], taken["reviewer"]) == ("accept", "bob")


def test_the_second_of_two_proposals_can_be_taken_too(book):
    # Arrange
    first = _pending(book)
    base = book.status()["base"]
    second = book.propose(
        base, METHODS, "We measured sleep.", "We measured rest.", "ada"
    )
    book.decide(first, "apply", "bob")
    # Act
    taken = book.decide(second["id"], "apply", "bob")
    # Assert
    assert taken["state"] == "accept"


def test_a_taken_proposal_writes_the_draft_before_accepting(book):
    # Arrange
    number = _pending(book)
    # Act
    decision = book.decide(number, "apply", "bob")
    # Assert
    assert (decision["state"], book.files.read_bytes(RESULTS).decode()) == (
        "accept",
        AFTER + "\n",
    )


def test_only_one_of_two_people_takes_a_proposal(book):
    # Arrange
    number = _pending(book)
    book.decide(number, "apply", "bob")
    # Act
    with pytest.raises(StaleBase) as refusal:
        book.decide(number, "apply", "rita")
    # Assert
    refusal.match("already has a decision")


def test_a_paragraph_that_changed_meanwhile_is_not_taken(book):
    # Arrange
    number = _pending(book)
    book.files.write_text(RESULTS, "The mice slept.\n")
    # Act
    with pytest.raises(StaleBase) as refusal:
        book.decide(number, "apply", "bob")
    # Assert
    refusal.match("paragraph changed")


def test_a_reviewer_with_an_older_section_cannot_apply_the_change(book):
    # Arrange
    number = _pending(book)
    opened = file_version(book.files.read_bytes(RESULTS))
    book.files.write_text(RESULTS, BEFORE + "\nA later note.\n")
    # Act
    with pytest.raises(StaleBase) as refusal:
        book.decide(number, "apply", "bob", expected=opened)
    # Assert
    refusal.match("section changed")


def test_an_unsourced_number_is_not_taken(book):
    # Arrange
    number = _pending(book, "The mice rested for 12 seconds.")
    # Act
    with pytest.raises(MissingSource) as refusal:
        book.decide(number, "apply", "bob")
    # Assert
    refusal.match("clewval")


def test_a_program_takes_no_proposal(book):
    # Arrange
    number = _pending(book)
    # Act
    with pytest.raises(OnlyPeople) as refusal:
        book.decide(number, "apply", "an agent", agent=True)
    # Assert
    refusal.match("an agent")


def test_retry_returns_the_same_decision_without_applying_it_twice(book):
    # Arrange
    number = _pending(book)
    first = book.decide(number, "apply", "bob")
    # Act
    retried = book.decide(number, "apply", "bob")
    # Assert
    assert (retried, book.files.read_bytes(RESULTS).decode()) == (first, AFTER + "\n")


@pytest.mark.parametrize("decision", ["take", "reopen"])
def test_an_old_page_has_to_reload_to_decide(book, decision):
    # Arrange
    number = _pending(book)
    # Act
    with pytest.raises(StaleBase) as refusal:
        book.decide(number, decision, "bob")
    # Assert
    refusal.match("Reload the editor")


def _interrupted_write(book, number, draft):
    """Paper and ledger as they can be after the process stops before finalizing."""
    book.files.write_text(RESULTS, draft)

    def leave_intent(state):
        state["draft_writes"] = {
            number: {
                "before": file_version((BEFORE + "\n").encode()),
                "after": file_version((AFTER + "\n").encode()),
                "reviewer": "bob",
            }
        }
        return {}

    book._update(leave_intent)


def test_opening_a_paper_recovers_an_applied_decision(book):
    # Arrange
    number = _pending(book)
    _interrupted_write(book, number, AFTER + "\n")
    # Act
    proposal = ProposalBook(book.files).status()["proposals"][0]
    # Assert
    assert (proposal["state"], proposal["reviewer"]) == ("accept", "bob")


def test_opening_a_paper_does_not_accept_an_unsaved_change(book):
    # Arrange
    number = _pending(book)
    _interrupted_write(book, number, BEFORE + "\n")
    # Act
    proposal = ProposalBook(book.files).status()["proposals"][0]
    # Assert
    assert proposal["state"] == "pending"


def test_a_later_save_finalizes_the_interrupted_decision_first(book):
    # Arrange
    number = _pending(book)
    _interrupted_write(book, number, AFTER + "\n")
    later = AFTER + "\nBob added a note.\n"
    # Act
    book.files.write_text(RESULTS, later)
    proposal = ProposalBook(book.files).status()["proposals"][0]
    # Assert
    assert (proposal["state"], book.files.read_bytes(RESULTS).decode()) == (
        "accept",
        later,
    )


def test_a_rejected_proposal_does_not_make_a_revision(book):
    # Arrange
    proposal = book.propose(book.status()["base"], RESULTS, BEFORE, AFTER, "ada")
    # Act
    decision = book.decide(proposal["id"], "reject", "bob")
    # Assert
    assert (decision["state"], book.status()["revisions"]) == ("reject", [])


def test_next_revision_preserves_an_accepted_change_outside_the_new_section(book):
    # Arrange
    first = book.propose(book.status()["base"], RESULTS, BEFORE, AFTER, "ada")
    book.decide(first["id"], "accept", "bob")
    book.files.write_text(METHODS, "We observed sleep.\n")
    second = book.propose(
        book.status()["base"], METHODS, "We observed sleep.", "We observed rest.", "bob"
    )
    # Act
    revision = book.decide(second["id"], "accept", "ada")["revision"]
    # Assert
    assert (
        book.read_revision(revision, RESULTS),
        book.read_revision(revision, METHODS),
    ) == (
        AFTER + "\n",
        "We observed rest.\n",
    )


def test_an_unchanged_number_cannot_be_used_to_make_a_different_claim(book):
    # Arrange
    original = "We observed 12 sleeping mice."
    book.files.write_text(RESULTS, original)
    changed = "We observed 12 awake mice."
    proposal = book.propose(book.status()["base"], RESULTS, original, changed, "ada")
    # Act
    refusal = _refusal(book, proposal)
    # Assert
    assert (refusal, book.status()["revisions"]) == (MissingSource, [])


def test_a_changed_phrase_cannot_reuse_an_unsourced_number_on_its_line(book):
    # Arrange
    book.files.write_text(RESULTS, "We observed 12 sleeping mice.\n")
    proposal = book.propose(book.status()["base"], RESULTS, "sleeping", "awake", "ada")
    # Act
    refusal = _refusal(book, proposal)
    # Assert
    assert (refusal, book.status()["revisions"]) == (MissingSource, [])


def test_saving_another_section_waits_for_revision_publication(book):
    # Arrange
    checked = Event()
    saving = Event()
    saved = Event()
    before_publication = []

    class PausedAcceptance(ProposalBook):
        def _accept(self, state, proposal, verify):
            revision = super()._accept(state, proposal, verify)
            checked.set()
            if not saving.wait(5):
                raise TimeoutError("The other author did not start saving")
            before_publication.append(saved.wait(1))
            return revision

    author = PausedAcceptance(book.files)
    proposal = author.propose(author.status()["base"], RESULTS, BEFORE, AFTER, "ada")
    new_methods = "We measured resting time.\n"

    def save_another_section():
        if not checked.wait(5):
            raise TimeoutError("The proposal did not reach publication")
        saving.set()
        book.files.save(METHODS, new_methods.encode())
        saved.set()

    # Act
    with ThreadPoolExecutor(max_workers=2) as pool:
        write = pool.submit(save_another_section)
        revision = author.decide(proposal["id"], "accept", "bob")["revision"]
        write.result(timeout=5)
    # Assert
    assert (
        before_publication,
        book.read_revision(revision, METHODS),
        book.files.read_text(METHODS),
    ) == ([False], "We measured sleep.\n", new_methods)


def test_linking_a_project_figure_waits_for_revision_publication(tmp_path):
    # Arrange
    source = tmp_path / "sleep.png"
    Image.new("RGB", (8, 8), color="navy").save(source)
    paper = tmp_path / ".scitex" / "writer"
    (paper / "00_shared").mkdir(parents=True)
    files = WorkspaceFiles(paper)
    files.write_text(RESULTS, BEFORE + "\n")
    checked, linking, linked = Event(), Event(), Event()
    before_publication = []

    class PausedAcceptance(ProposalBook):
        def _accept(self, state, proposal, verify):
            revision = super()._accept(state, proposal, verify)
            checked.set()
            if not linking.wait(5):
                raise TimeoutError("The other author did not start linking the figure")
            before_publication.append(linked.wait(1))
            return revision

    author = PausedAcceptance(files)
    proposal = author.propose(author.status()["base"], RESULTS, BEFORE, AFTER, "ada")

    def link_figure():
        if not checked.wait(5):
            raise TimeoutError("The proposal did not reach publication")
        linking.set()
        figure = add_project_figure(paper, source.name)
        linked.set()
        return figure

    # Act
    with ThreadPoolExecutor(max_workers=2) as pool:
        write = pool.submit(link_figure)
        revision = author.decide(proposal["id"], "accept", "bob")["revision"]
        figure = write.result(timeout=5)
    # Assert
    assert (
        before_publication,
        author.read_revision(revision, RESULTS),
        (paper / figure["image_path"]).resolve(),
        (paper / figure["caption_path"]).is_file(),
    ) == ([False], AFTER + "\n", source, True)


@pytest.mark.parametrize(
    ("media_kind", "action", "extension"),
    [
        ("tables", tables.remove, ".csv"),
        ("tables", tables.archive, ".csv"),
        ("figures", figures.remove, ".png"),
        ("figures", figures.archive, ".png"),
    ],
)
def test_removing_or_archiving_media_waits_for_revision_publication(
    book, media_kind, action, extension
):
    # Arrange
    paper = book.files.workspace
    (paper / "00_shared").mkdir()
    media = paper / "01_manuscript" / "contents" / media_kind / "caption_and_media"
    media.mkdir(parents=True)
    caption = media / "example.tex"
    caption.write_text(r"\caption{Example}")
    data = caption.with_suffix(extension)
    data.write_bytes(b"example data")
    checked, started, finished = Event(), Event(), Event()
    before_publication = []

    class PausedAcceptance(ProposalBook):
        def _accept(self, state, proposal, verify):
            revision = super()._accept(state, proposal, verify)
            checked.set()
            if not started.wait(5):
                raise TimeoutError("Media operation did not start")
            before_publication.append(finished.wait(1))
            return revision

    author = PausedAcceptance(book.files)
    proposal = author.propose(author.status()["base"], RESULTS, BEFORE, AFTER, "ada")

    def remove_media():
        if not checked.wait(5):
            raise TimeoutError("The proposal did not reach publication")
        started.set()
        result = action(str(paper), "example")
        finished.set()
        return result

    # Act
    with ThreadPoolExecutor(max_workers=2) as pool:
        write = pool.submit(remove_media)
        revision = author.decide(proposal["id"], "accept", "bob")["revision"]
        success = write.result(timeout=5)["success"]
    # Assert
    assert (
        before_publication,
        author.read_revision(revision, RESULTS),
        success,
        caption.exists(),
        data.exists(),
    ) == ([False], AFTER + "\n", True, False, False)


def test_a_linked_project_figure_is_part_of_the_proposal_base(tmp_path):
    # Arrange
    source = tmp_path / "sleep.png"
    Image.new("RGB", (8, 8), color="navy").save(source)
    paper = tmp_path / ".scitex" / "writer"
    (paper / "00_shared").mkdir(parents=True)
    files = WorkspaceFiles(paper)
    files.write_text(RESULTS, BEFORE + "\n")
    add_project_figure(paper, source.name)
    author = ProposalBook(files)
    edited = author.status()["base"]
    proposal = author.propose(edited, RESULTS, BEFORE, AFTER, "ada")
    # Act
    Image.new("RGB", (8, 8), color="green").save(source)
    # Assert
    with pytest.raises(StaleBase):
        author.decide(proposal["id"], "accept", "bob")


def test_a_linked_project_figure_is_kept_in_an_accepted_revision(tmp_path):
    # Arrange
    source = tmp_path / "sleep.png"
    Image.new("RGB", (8, 8), color="navy").save(source)
    paper = tmp_path / ".scitex" / "writer"
    (paper / "00_shared").mkdir(parents=True)
    files = WorkspaceFiles(paper)
    files.write_text(RESULTS, BEFORE + "\n")
    figure = add_project_figure(paper, source.name)
    author = ProposalBook(files)
    proposal = author.propose(author.status()["base"], RESULTS, BEFORE, AFTER, "ada")
    # Act
    revision = author.decide(proposal["id"], "accept", "bob")["revision"]
    # Assert
    digest = author._state()["revisions"][revision]["files"][figure["image_path"]]
    assert files.read_bytes(author._blob(digest)) == source.read_bytes()


def test_a_proposal_can_be_submitted_after_archiving_a_linked_figure(tmp_path):
    # Arrange
    source = tmp_path / "sleep.png"
    Image.new("RGB", (8, 8), color="navy").save(source)
    paper = tmp_path / ".scitex" / "writer"
    (paper / "00_shared").mkdir(parents=True)
    files = WorkspaceFiles(paper)
    files.write_text(RESULTS, BEFORE + "\n")
    figure = figures.add_from_project(str(paper), source.name)
    archived = figures.archive(str(paper), figure["name"])
    author = ProposalBook(files)

    # Act
    proposal = author.propose(author.status()["base"], RESULTS, BEFORE, AFTER, "ada")

    # Assert
    assert (archived["success"], proposal["state"]) == (True, "pending")


@pytest.mark.parametrize("folder", ["caption_and_media", "legacy"])
def test_a_figure_link_outside_the_project_is_an_unreadable_source(tmp_path, folder):
    # Arrange
    outside = tmp_path / "outside.png"
    Image.new("RGB", (8, 8), color="navy").save(outside)
    paper = tmp_path / "project" / ".scitex" / "writer"
    media = paper / "01_manuscript/contents/figures" / folder
    media.mkdir(parents=True)
    (media / "outside.png").symlink_to(outside)
    author = ProposalBook(WorkspaceFiles(paper))
    # Act
    said = ""
    try:
        author.status()
    except Unreadable as error:
        said = str(error)
    # Assert
    assert f"{folder}/outside.png" in said


@pytest.fixture
def closed_paper(tmp_path):
    """A paper whose sections can be written, and nothing beside them."""
    paper = tmp_path / "paper"
    (paper / "00_shared").mkdir(parents=True)
    (paper / RESULTS).parent.mkdir(parents=True)
    paper.chmod(0o555)
    yield paper
    paper.chmod(0o755)


def test_a_paper_that_cannot_keep_proposals_is_still_saved(closed_paper):
    # Arrange
    files = WorkspaceFiles(closed_paper)
    # Act
    files.write_text(RESULTS, AFTER)
    # Assert
    assert (closed_paper / RESULTS).read_text() == AFTER


def test_a_link_in_the_place_of_the_proposals_stops_a_save(tmp_path):
    # Arrange
    paper = tmp_path / "paper"
    (paper / "00_shared").mkdir(parents=True)
    (tmp_path / "elsewhere").mkdir()
    (paper / "runtime").symlink_to(tmp_path / "elsewhere")
    files = WorkspaceFiles(paper)
    # Act
    try:
        files.write_text(RESULTS, AFTER)
    except AccessError:
        pass
    # Assert
    assert not (paper / RESULTS).exists()
