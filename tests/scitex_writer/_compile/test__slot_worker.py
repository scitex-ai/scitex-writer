#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""What a worker accepts, and how long it lives. The rest: test__slots.py."""

import pytest

from scitex_writer._compile import _slot_worker as worker

OPTIONS = {
    "color_mode": "light",
    "latex_program": "pdflatex",
    "document": "01_manuscript",
    "in_project": True,
    "keep_aux": False,
}


def _content(**changed):
    return {"kind": "content", "timeout": 5, "options": {**OPTIONS, **changed}}


@pytest.mark.parametrize(
    "job",
    [
        {"doc_type": "manuscript; id", "timeout": 5},
        {"doc_type": "manuscript", "flags": ["--draft;id"], "timeout": 5},
        {"doc_type": "manuscript", "settings": {"PATH": "/x"}, "timeout": 5},
        {"doc_type": "manuscript", "timeout": 1e9},
        {"doc_type": "manuscript"},
        {"kind": "shell", "doc_type": "manuscript", "timeout": 5},
        _content(color_mode="light; id"),
        _content(latex_program="bash"),
        _content(document="../../etc"),
        _content(more="x"),
        {"kind": "content", "timeout": 5},
    ],
    ids=[
        "document",
        "option",
        "setting",
        "too long",
        "no limit",
        "kind",
        "colour",
        "program",
        "folder",
        "unknown option",
        "no options",
    ],
)
def test_the_worker_checks_the_job(job):
    # Arrange
    wrong = job
    # Act
    # Assert
    with pytest.raises(ValueError):
        worker.checked_job(wrong)


def test_a_job_cannot_name_another_store_or_folder(tmp_path):
    # Arrange
    settings = {"SCITEX_WRITER_CLAIMS_STORE": "host"}
    # Act
    # Assert
    with pytest.raises(ValueError):
        worker.checked_job(
            {"doc_type": "manuscript", "timeout": 5, "settings": settings}
        )


def test_the_engine_is_told_that_no_store_is_there(tmp_path):
    # Arrange
    job = worker.checked_job({"doc_type": "manuscript", "timeout": 5})
    # Act
    env = worker.engine_environment(tmp_path, tmp_path / "project", job)
    # Assert
    assert env["SCITEX_WRITER_CLAIMS_STORE"] == "unavailable"


def test_the_engine_of_this_installation_is_found():
    # Arrange
    # Act
    engine = worker.installed_engine()
    # Assert
    assert (engine / "compile.sh").is_file()


def test_a_few_short_lives_end_at_once(tmp_path):
    # Arrange
    # Act
    rests = [worker.rest_of_this_life(tmp_path, 3.0) for _ in range(4)]
    # Assert
    assert rests == [0.0] * 4


def test_then_one_life_is_made_long_enough_for_docker(tmp_path):
    # Arrange
    for _ in range(worker.SHORT_LIVES):
        worker.rest_of_this_life(tmp_path, 3.0)
    # Act
    rests = [worker.rest_of_this_life(tmp_path, 3.0) for _ in range(2)]
    # Assert
    assert rests == [worker.MIN_LIFE_SECONDS - 3.0, 0.0]


def test_a_long_life_starts_the_count_anew(tmp_path):
    # Arrange
    for _ in range(worker.SHORT_LIVES):
        worker.rest_of_this_life(tmp_path, 3.0)
    # Act
    rests = [worker.rest_of_this_life(tmp_path, lived) for lived in (60.0, 3.0)]
    # Assert
    assert rests == [0.0, 0.0]


# EOF
