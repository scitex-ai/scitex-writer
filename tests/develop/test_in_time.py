#!/usr/bin/env python3
# File: tests/develop/test_in_time.py

"""A slow package server ends a job of GitHub early, and with a message."""

import subprocess
import time
from pathlib import Path

import pytest

_IN_TIME = Path(__file__).resolve().parents[2] / ".github" / "ci" / "in_time.sh"


@pytest.fixture
def run(tmp_path):
    """Run a bash line under the limit; each start adds a line to ``starts``."""

    def _run(line, seconds=1, times=3):
        return subprocess.run(
            [_IN_TIME, str(seconds), str(times), "bash", "-c", f"echo >>starts; {line}"],
            cwd=tmp_path, capture_output=True, text=True, timeout=60,
        )  # fmt: skip

    return _run


def _starts(tmp_path):
    return len((tmp_path / "starts").read_text().splitlines())


def test_a_command_that_works_runs_once(run, tmp_path):
    # Arrange
    line = "true"
    # Act
    done = run(line)
    # Assert
    assert (done.returncode, _starts(tmp_path)) == (0, 1)


def test_the_second_run_may_succeed(run, tmp_path):
    # Arrange
    line = "[ $(wc -l <starts) = 2 ] || sleep 30"
    # Act
    done = run(line)
    # Assert
    assert (done.returncode, _starts(tmp_path)) == (0, 2)


def test_a_command_that_hangs_ends_in_time(run):
    # Arrange
    start = time.monotonic()
    # Act
    run("sleep 30", times=2)
    # Assert
    assert time.monotonic() - start < 15


def test_the_message_says_that_it_took_too_long(run):
    # Arrange
    line = "sleep 30"
    # Act
    done = run(line, times=2)
    # Assert
    assert "::error::bash was not ready after 1 s, the last of 2 runs" in done.stdout


def test_the_message_names_the_exit_code(run):
    # Arrange
    line = "exit 100"
    # Act
    done = run(line)
    # Assert
    assert (done.returncode, "::error::bash ended with code 100" in done.stdout) == (1, True)


# EOF
