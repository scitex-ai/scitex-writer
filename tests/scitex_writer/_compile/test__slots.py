#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compile slots: the host's side and the worker's, against each other.

A real worker process with a small engine in place of the LaTeX one, see
``_slot_support``. No mocks.
"""

import os
import subprocess
import threading
import time

import pytest

from scitex_writer._compile import _slot_files as files
from scitex_writer._compile import _slot_words as words
from scitex_writer._compile import _slot_worker as worker
from scitex_writer._compile import _slots as slots
from scitex_writer._compile._confine import InputPathRefused
from scitex_writer._compile._turned_off import COMPILE_SLOTS_ENV

from ._slot_support import new_slot, until, workers

ENGINE = """#!/bin/bash
echo "document $1 options ${*:2}"
bash "$PROJECT_ROOT/steps.sh"
"""


@pytest.fixture
def engine(tmp_path):
    folder = tmp_path / "engine"
    folder.mkdir()
    (folder / "compile.sh").write_text(ENGINE)
    return folder


@pytest.fixture
def slot(tmp_path):
    return new_slot(tmp_path / "slot")


@pytest.fixture
def project(tmp_path):
    folder = tmp_path / "project"
    (folder / "01_manuscript").mkdir(parents=True)
    (folder / "01_manuscript" / "main.tex").write_text("one\n")
    (folder / "steps.sh").write_text(
        "cp 01_manuscript/main.tex 01_manuscript/out.pdf\n"
    )
    return folder


@pytest.fixture
def life(slot, engine, tmp_path):
    with workers(slot, engine, tmp_path / "work") as state:
        yield state


@pytest.fixture
def running(slot, life):
    return slot


def _run(project, *places, steps=None, timeout=120, **extra):
    if steps is not None:
        (project / "steps.sh").write_text(steps)
    return slots.run_in_slot(
        project,
        "manuscript",
        extra.pop("flags", ["--draft"]),
        extra.pop("settings", {}),
        timeout,
        slots=list(places),
        **{"queue_seconds": 120, **extra},
    )


def _refusal(start, *args, **kwargs):
    """The reason *start* was refused with, or ``None``."""
    try:
        start(*args, **kwargs)
    except files.SlotUnavailable as refused:
        return refused.reason
    return None


# --- one paper ----------------------------------------------------------------


def test_the_result_is_in_the_project(project, running):
    # Arrange
    made = project / "01_manuscript" / "out.pdf"
    # Act
    _run(project, running)
    # Assert
    assert made.read_text() == "one\n"


def test_the_answer_is_the_engines(project, running):
    # Arrange
    steps = "echo problem >&2; exit 3\n"
    # Act
    done = _run(project, running, steps=steps)
    # Assert
    assert (done.returncode, done.stdout, done.stderr) == (
        3,
        "document manuscript options --draft\n",
        "problem\n",
    )


def test_the_output_names_files_by_their_place_in_the_project(project, running):
    # Arrange
    steps = 'echo "$PROJECT_ROOT/01_manuscript/main.tex:3: problem"\n'
    # Act
    done = _run(project, running, steps=steps)
    # Assert
    assert done.stdout.splitlines()[-1] == "01_manuscript/main.tex:3: problem"


def test_japanese_text_comes_through(project, running):
    # Arrange
    (project / "01_manuscript" / "図表.tex").write_text("日本語の本文\n")
    steps = (
        "cp 01_manuscript/図表.tex 01_manuscript/結果.txt; cat 01_manuscript/結果.txt\n"
    )
    # Act
    done = _run(project, running, steps=steps)
    # Assert
    made = (project / "01_manuscript" / "結果.txt").read_text()
    assert (made, "日本語の本文" in done.stdout) == ("日本語の本文\n", True)


def test_one_compile_after_another(project, running):
    # Arrange
    _run(project, running)
    (project / "01_manuscript" / "main.tex").write_text("two\n")
    # Act
    _run(project, running)
    # Assert
    assert (project / "01_manuscript" / "out.pdf").read_text() == "two\n"


def test_the_slot_keeps_no_copy_of_the_project(project, running):
    # Arrange
    inbox = running / "in"
    # Act
    _run(project, running)
    # Assert
    assert [p.name for p in inbox.rglob("*")] == [
        slots.PRIVATE,
        slots.QUEUE,
        ".lock",
    ]


def test_a_copy_being_made_is_closed_to_the_engine(slot):
    # Arrange
    name = "a" * 32
    # Act
    staging = slots._staging(slot, name)
    # Assert
    assert staging.parent.stat().st_mode & 0o777 == 0o700


def test_a_job_left_by_a_killed_process_is_removed(slot):
    # Arrange
    left = slot / "in" / f"job-{'b' * 32}"
    (left / "project").mkdir(parents=True)
    # Act
    slots._staging(slot, "a" * 32)
    # Assert
    assert not left.exists()


# --- too long, gone, not there ------------------------------------------------


def test_a_compile_that_takes_too_long_is_ended(project, running):
    # Arrange
    steps = "sleep 60\n"
    # Act
    # Assert
    with pytest.raises(subprocess.TimeoutExpired):
        _run(project, running, steps=steps, timeout=1)


def test_the_longest_compile_is_limited_whatever_the_caller_asks(project, running):
    # Arrange
    steps = "cp ../../../slot/in/job-*/job.json seen.json\n"
    # Act
    _run(project, running, steps=steps, timeout=3000)
    # Assert
    assert '"timeout": 600.0' in (project / "seen.json").read_text()


def _end_the_worker_once_it_compiles(life, begun):
    """End the worker when its compile has made *begun*; ``ended`` is when."""
    seen = {}

    def end():
        until(begun.exists, "the compile has begun")
        life["process"].kill()
        seen["ended"] = time.monotonic()

    threading.Thread(target=end, daemon=True).start()
    return seen


def test_a_worker_that_ends_during_the_compile_is_said_at_once(
    project, slot, life, tmp_path
):
    # Arrange
    begun = tmp_path / "begun"
    seen = _end_the_worker_once_it_compiles(life, begun)
    steps = f"touch '{begun}'; sleep 60\n"
    # Act
    reason = _refusal(_run, project, slot, steps=steps, timeout=60, queue_seconds=60)
    # Assert: long before its silence alone would tell (LOST_SECONDS, 45)
    assert (reason, time.monotonic() - seen["ended"] < 40) == (
        words.PLACE_LOST,
        True,
    )


def test_the_slot_works_again_after_its_worker_ended(project, slot, life, tmp_path):
    # Arrange
    begun = tmp_path / "begun"
    _end_the_worker_once_it_compiles(life, begun)
    steps = f"touch '{begun}'; sleep 60\n"
    _refusal(_run, project, slot, steps=steps, timeout=60, queue_seconds=60)
    # Act
    done = _run(project, slot, steps="echo again\n")
    # Assert
    assert done.stdout.endswith("again\n")


def test_a_slot_whose_worker_is_just_starting_is_not_down(project, slot):
    # Arrange: a new life has emptied `out` and written nothing yet.
    # Act
    reason = _refusal(_run, project, slot, queue_seconds=0.5)
    # Assert
    assert reason == words.SERVER_BUSY


def test_a_slot_silent_for_a_moment_is_not_down(project, slot):
    # Arrange
    last = time.time() - slots.DOWN_SECONDS / 2
    sign = {"name": "a" * 32, "at": last, "format": worker.FORMAT}
    worker.write_json(slot / "out" / worker.ALIVE, sign)
    # Act
    reason = _refusal(_run, project, slot, queue_seconds=0.5)
    # Assert
    assert reason == words.SERVER_BUSY


def test_without_a_worker_the_places_are_down_not_busy(project, slot):
    # Arrange
    long_ago = time.time() - slots.DOWN_SECONDS - 1
    os.utime(slot / "out", (long_ago, long_ago))
    # Act
    reason = _refusal(_run, project, slot, queue_seconds=0.5)
    # Assert
    assert reason == words.PLACE_DOWN


def test_a_worker_of_another_version_gets_no_job(project, slot):
    # Arrange
    sign = {"name": "a" * 32, "at": time.time() + 60, "format": worker.FORMAT + 1}
    worker.write_json(slot / "out" / worker.READY, sign)
    # Act
    reason = _refusal(_run, project, slot, queue_seconds=0.5)
    # Assert
    assert reason == words.PLACE_DOWN


def test_a_folder_that_is_not_there_is_down(project, tmp_path):
    # Arrange
    missing = tmp_path / "nowhere"
    # Act
    reason = _refusal(_run, project, missing, queue_seconds=0.5)
    # Assert
    assert reason == words.PLACE_DOWN


# --- several people -----------------------------------------------------------


@pytest.fixture
def others(tmp_path):
    """Two more projects, each waiting for a compile of its own."""
    made = []
    for name in ("second", "third"):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "steps.sh").write_text(f"echo {name} > {name}.txt\n")
        made.append(folder)
    return made


def _started_holding(project, place):
    """A compile of *project* that runs until ``go`` is there."""
    steps = f'while [ ! -e "{project}.go" ]; do sleep 0.05; done\n'
    thread = threading.Thread(
        target=_run, args=(project, place), kwargs={"steps": steps}
    )
    go = project.with_name(f"{project.name}.go")
    thread.start()
    try:
        until(lambda: list((place / "in").glob("job-*")), "the compile has its slot")
    except AssertionError:
        go.touch()
        thread.join()
        raise
    return thread, go


def test_a_full_server_says_busy(project, running, others):
    # Arrange
    thread, go = _started_holding(project, running)
    # Act
    reason = _refusal(_run, others[0], running, queue_seconds=0.5)
    go.touch()
    thread.join()
    # Assert
    assert reason == words.SERVER_BUSY


@pytest.fixture
def named(running):
    """The running slot, named in the setting as a server does."""
    before = os.environ.get(COMPILE_SLOTS_ENV)
    os.environ[COMPILE_SLOTS_ENV] = str(running)
    yield running
    os.environ.pop(COMPILE_SLOTS_ENV)
    if before is not None:
        os.environ[COMPILE_SLOTS_ENV] = before


def test_a_waiting_compile_knows_its_place(project, named, others):
    running = named
    # Arrange
    thread, go = _started_holding(project, running)
    waiters = [
        threading.Thread(target=_run, args=(other, running)) for other in others
    ]
    # Act: each asks when the one before it stands in the line
    try:
        for other, waiter in zip(others, waiters):
            waiter.start()
            until(lambda: slots.queue_place(other), f"{other.name} is in the line")
        places = [slots.queue_place(folder) for folder in (project, *others)]
    finally:
        # Also when this fails: none may outlive the worker.
        go.touch()
        for each in (thread, *waiters):
            if each.is_alive():
                each.join()
    # Assert
    assert places == [
        None,
        {"place": 1, "waiting": 2, "behind_own": False, "coming_back": False},
        {"place": 2, "waiting": 2, "behind_own": False, "coming_back": False},
    ]


def test_everyone_who_waited_gets_a_result(project, running, others):
    # Arrange
    threads = [
        threading.Thread(target=_run, args=(folder, running))
        for folder in (project, *others)
    ]
    # Act
    for each in threads:
        each.start()
    for each in threads:
        each.join()
    # Assert
    assert [
        (project / "01_manuscript" / "out.pdf").exists(),
        (others[0] / "second.txt").exists(),
        (others[1] / "third.txt").exists(),
    ] == [True, True, True]


def test_two_slots_work_at_the_same_time(project, engine, others, tmp_path):
    # Arrange
    one, two = new_slot(tmp_path / "one"), new_slot(tmp_path / "two")
    # Each compile ends only when it has seen the other one run.
    for mine, other in ((project, others[0]), (others[0], project)):
        (mine / "steps.sh").write_text(
            f'touch "{mine}.here"; for i in $(seq 1200); do '
            f'[ -e "{other}.here" ] && echo met > met.txt && exit; sleep 0.05; done\n'
        )
    # Act
    with workers(one, engine, tmp_path / "w1"), workers(two, engine, tmp_path / "w2"):
        threads = [
            threading.Thread(target=_run, args=(folder, one, two))
            for folder in (project, others[0])
        ]
        for each in threads:
            each.start()
        for each in threads:
            each.join()
    # Assert
    assert [(p / "met.txt").exists() for p in (project, others[0])] == [True, True]


# --- what goes in -------------------------------------------------------------


def test_the_engine_gets_nothing_of_the_hosts_settings(project, running):
    # Arrange
    steps = 'env | sort > "$PROJECT_ROOT/seen.txt"\n'
    settings = {"SCITEX_STORE_DSN": "HOST-DSN-7f3a", "SCITEX_WRITER_ENGINE": "latexmk"}
    # Act
    _run(project, running, steps=steps, settings=settings)
    # Assert
    seen = (project / "seen.txt").read_text()
    assert ("HOST-DSN-7f3a" in seen, "SCITEX_WRITER_ENGINE=latexmk" in seen) == (
        False,
        True,
    )


def test_a_link_out_of_the_project_refuses_the_compile(project, running, tmp_path):
    # Arrange
    secret = tmp_path / "secret.txt"
    secret.write_text("PRIVATE")
    (project / "01_manuscript" / "figure.png").symlink_to(secret)
    # Act
    # Assert
    with pytest.raises(InputPathRefused, match="figure.png"):
        _run(project, running)


def test_a_file_exchanged_for_a_link_while_copying_is_refused(project, tmp_path):
    # Arrange: what an open file is, not what its name was a moment before.
    secret = tmp_path / "secret.txt"
    secret.write_text("PRIVATE")
    exchanged = project / "01_manuscript" / "figure.png"
    exchanged.symlink_to(secret)
    # Act
    # Assert
    with pytest.raises(InputPathRefused):
        files._opened(exchanged, project)


def test_a_link_inside_the_project_is_the_file(project, running):
    # Arrange
    (project / "data.txt").write_text("numbers\n")
    (project / "01_manuscript" / "main.tex").unlink()
    (project / "01_manuscript" / "main.tex").symlink_to(project / "data.txt")
    # Act
    _run(project, running)
    # Assert
    assert (project / "01_manuscript" / "out.pdf").read_text() == "numbers\n"


def test_what_the_engine_writes_is_read_through_a_link_to_it(project, running):
    # Arrange: as contents/bibliography.bib, which leads to the merged file.
    (project / "merged.bib").write_text("old\n")
    (project / "01_manuscript" / "bibliography.bib").symlink_to("../merged.bib")
    steps = "echo new > merged.bib; cp 01_manuscript/bibliography.bib used.bib\n"
    # Act
    _run(project, running, steps=steps)
    # Assert
    assert (project / "used.bib").read_text() == "new\n"


def test_a_link_inside_the_workspace_is_still_one_afterwards(project, running):
    # Arrange
    link = project / "01_manuscript" / "bibliography.bib"
    (project / "merged.bib").write_text("old\n")
    link.symlink_to("../merged.bib")
    # Act
    _run(project, running, steps="echo new > merged.bib\n")
    # Assert
    assert (link.is_symlink(), link.read_text()) == (True, "new\n")


def test_a_link_into_the_project_around_the_workspace_is_the_file(tmp_path, running):
    # Arrange
    workspace = tmp_path / "study" / ".scitex" / "writer"
    workspace.mkdir(parents=True)
    (tmp_path / "study" / "plot.png").write_text("plot\n")
    (workspace / "fig.png").symlink_to(tmp_path / "study" / "plot.png")
    # Act
    _run(workspace, running, steps="cp fig.png used.png\n")
    # Assert
    assert (workspace / "used.png").read_text() == "plot\n"


@pytest.mark.parametrize("folder", [".git", ".preview", "archive"])
def test_history_does_not_reach_the_slot(project, running, folder):
    # Arrange
    (project / folder).mkdir()
    (project / folder / "config").write_text("[core]\n")
    steps = f'[ -e "$PROJECT_ROOT/{folder}" ] && echo there || echo absent\n'
    # Act
    done = _run(project, running, steps=steps)
    # Assert
    assert "absent" in done.stdout


@pytest.mark.parametrize(
    "limits",
    [(1, 10**6, 100), (100, 1, 100), (100, 10**6, 0)],
    ids=["files", "bytes", "folders"],
)
def test_a_project_over_a_limit_is_refused(project, tmp_path, limits):
    # Arrange
    target = tmp_path / "copy"
    # Act
    reason = _refusal(files.copy_in, project, target, limits=limits)
    # Assert
    assert reason == words.TOO_LARGE


def test_folders_too_deep_are_refused(project, tmp_path):
    # Arrange
    (project / "/".join(["d"] * (worker.MAX_DEPTH + 1))).mkdir(parents=True)
    # Act
    reason = _refusal(files.copy_in, project, tmp_path / "copy")
    # Assert
    assert reason == words.TOO_LARGE


def test_links_count_as_files(project, tmp_path):
    # Arrange
    for number in range(5):
        (project / f"link{number}").symlink_to("01_manuscript")
    # Act
    reason = _refusal(files.copy_in, project, tmp_path / "c", limits=(4, 10**6, 9))
    # Assert
    assert reason == words.TOO_LARGE


@pytest.fixture
def workspace_in_a_study(tmp_path):
    """A workspace whose links lead to folders of the study around it."""
    study = tmp_path / "study"
    workspace = study / ".scitex" / "writer"
    workspace.mkdir(parents=True)
    return study, workspace


def test_folder_links_that_lead_to_each_other_make_no_folders(
    workspace_in_a_study, tmp_path
):
    # Arrange: followed, twenty steps with two links each were a million folders.
    study, workspace = workspace_in_a_study
    for step in range(20):
        (study / f"s{step}").mkdir()
        for name in ("a", "b"):
            (study / f"s{step}" / name).symlink_to(study / f"s{step + 1}")
    (workspace / "start").symlink_to(study / "s0")
    # Act
    files.copy_in(workspace, tmp_path / "copy")
    # Assert
    assert list((tmp_path / "copy").rglob("*")) == []


def test_a_folder_link_that_is_not_followed_is_named_in_the_log(
    workspace_in_a_study, running
):
    # Arrange: as a paper of ours has it, for its records.
    study, workspace = workspace_in_a_study
    (study / "clew").mkdir()
    (workspace / "clew").symlink_to(study / "clew")
    # Act
    done = _run(workspace, running, steps="echo made > out.txt\n")
    # Assert
    assert ("not followed here: clew." in done.stderr, done.returncode) == (True, 0)


def test_a_folder_link_inside_the_workspace_stays_a_link(project, running):
    # Arrange: as contents/latex_styles.
    (project / "styles").mkdir()
    (project / "styles" / "a.tex").write_text("style\n")
    (project / "01_manuscript" / "styles").symlink_to("../styles")
    # Act
    _run(project, running, steps="cp 01_manuscript/styles/a.tex seen.tex\n")
    # Assert
    assert (project / "seen.tex").read_text() == "style\n"


def test_very_deep_folders_of_the_engine_do_not_stop_the_slot(project, running):
    # Arrange
    steps = (
        'python3 -c "import os\n'
        "for _ in range(60): os.mkdir('d'); os.chdir('d')\n"
        'open(\'deep.txt\', \'w\').close()"\necho x > flat.txt\n'
    )
    # Act
    done = _run(project, running, steps=steps)
    # Assert
    assert ("deep are not given back" in done.stderr, (project / "flat.txt").exists()) == (
        True,
        True,
    )


def test_the_copy_keeps_the_age_of_the_files(project, tmp_path):
    # Arrange
    source = project / "01_manuscript" / "main.tex"
    # Act
    files.copy_in(project, tmp_path / "copy")
    # Assert
    copy = tmp_path / "copy" / "01_manuscript" / "main.tex"
    assert copy.stat().st_mtime_ns == source.stat().st_mtime_ns


# --- what comes back ----------------------------------------------------------


def test_a_source_the_user_saved_meanwhile_is_kept(project, running, tmp_path):
    # Arrange
    source = project / "01_manuscript" / "main.tex"
    begun, typed = tmp_path / "begun", tmp_path / "typed"
    steps = (
        f"touch '{begun}'; until [ -e '{typed}' ]; do sleep 0.1; done;"
        " echo engine > 01_manuscript/main.tex\n"
    )

    def save():
        until(begun.exists, "the compile has begun")
        source.write_text("typed meanwhile\n")
        typed.touch()

    threading.Thread(target=save, daemon=True).start()
    # Act
    _run(project, running, steps=steps)
    # Assert
    assert source.read_text() == "typed meanwhile\n"


def test_a_linked_figure_the_engine_optimised_is_no_news(tmp_path, running):
    # Arrange: the figure is a link to a file elsewhere in the project.
    workspace = tmp_path / "study" / ".scitex" / "writer"
    workspace.mkdir(parents=True)
    (tmp_path / "study" / "plot.png").write_text("plot\n")
    (workspace / "fig.png").symlink_to(tmp_path / "study" / "plot.png")
    # Act
    done = _run(workspace, running, steps="echo smaller > fig.png\n")
    # Assert
    assert (done.stderr, (workspace / "fig.png").read_text()) == ("", "plot\n")


def test_a_file_the_engine_changed_is_replaced(project, running):
    # Arrange
    steps = "echo engine > 01_manuscript/main.tex\n"
    # Act
    _run(project, running, steps=steps)
    # Assert
    assert (project / "01_manuscript" / "main.tex").read_text() == "engine\n"


def test_a_link_the_engine_leaves_is_not_followed(project, running, tmp_path):
    # Arrange
    secret = tmp_path / "secret.txt"
    secret.write_text("PRIVATE")
    steps = f"ln -s {secret} 01_manuscript/out.pdf\n"
    # Act
    _run(project, running, steps=steps)
    # Assert
    assert not (project / "01_manuscript" / "out.pdf").exists()


@pytest.mark.parametrize(
    "path",
    ["../x", "/etc/x", "a/../../x", ".git/config", "a/.GIT/hooks/x", "", "a//b", None],
)
def test_a_name_that_leads_elsewhere_is_not_written(path):
    # Arrange
    answered = path
    # Act
    parts = files.plain_name(answered)
    # Assert
    assert parts is None


def test_a_returned_file_is_not_written_through_a_linked_folder(project, tmp_path):
    # Arrange
    outside = tmp_path / "outside"
    outside.mkdir()
    (project / "linked").symlink_to(outside)
    given = tmp_path / "given"
    given.write_text("x")
    # Act
    files.write_back(project, ("linked", "new.txt"), given, {})
    # Assert
    assert list(outside.iterdir()) == []


def test_nothing_is_written_when_a_folder_above_became_a_link(project, tmp_path):
    # Arrange: the project's own folder is now reached through a link.
    outside = tmp_path / "outside"
    (outside / "project").mkdir(parents=True)
    given = tmp_path / "given"
    given.write_text("x")
    (tmp_path / "way").symlink_to(outside)
    # Act
    files.write_back(tmp_path / "way" / "project", ("new.txt",), given, {})
    # Assert
    assert list((outside / "project").iterdir()) == []


# EOF
