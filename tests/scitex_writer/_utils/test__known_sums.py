"""A sum is remembered, and never for a file that has changed."""

import hashlib
import os
import time

import pytest

from scitex_writer._utils._known_sums import KnownSums


def _sum(text):
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.fixture
def figure(tmp_path):
    file = tmp_path / "figure.png"
    file.write_text("one")
    yield file


@pytest.fixture
def ask():
    sums = KnownSums(settled_s=0)

    def asked(file):
        """The sum, and how much of the file was read for it."""
        with file.open("rb") as stream:
            return sums.of(stream), stream.tell()

    yield asked


def test_what_nobody_touched_is_not_read_again(ask, figure):
    # Arrange
    ask(figure)
    # Act
    said = ask(figure)
    # Assert
    assert said == (_sum("one"), 0)


def test_another_text_of_the_same_length_and_time_is_seen(ask, figure):
    # Arrange
    ask(figure)
    before = figure.stat()
    time.sleep(0.05)  # the clock of the disk goes in steps of some milliseconds
    figure.write_text("two")
    os.utime(figure, ns=(before.st_atime_ns, before.st_mtime_ns))
    # Act
    said, _read = ask(figure)
    # Assert
    assert said == _sum("two")


def test_another_file_put_in_its_place_is_seen(ask, figure):
    # Arrange
    ask(figure)
    other = figure.with_name("other.png")
    other.write_text("two")
    other.replace(figure)
    # Act
    said, _read = ask(figure)
    # Assert
    assert said == _sum("two")


def test_a_file_written_just_now_is_read_again(figure):
    # Arrange
    sums = KnownSums(settled_s=3600)
    with figure.open("rb") as stream:
        sums.of(stream)
    # Act
    with figure.open("rb") as stream:
        sums.of(stream)
        read = stream.tell()
    # Assert
    assert read == 3


def test_no_more_are_kept_than_allowed(tmp_path):
    # Arrange
    sums = KnownSums(settled_s=0, at_most=1)
    for name in ("a", "b"):
        (tmp_path / name).write_text(name)
        with (tmp_path / name).open("rb") as stream:
            sums.of(stream)
    # Act
    with (tmp_path / "a").open("rb") as stream:
        sums.of(stream)
        read = stream.tell()
    # Assert
    assert read == 1
