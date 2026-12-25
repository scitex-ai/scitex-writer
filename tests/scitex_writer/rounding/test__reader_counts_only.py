#!/usr/bin/env python3
# File: tests/scitex_writer/rounding/test__reader_counts_only.py

"""The counts of a paper tell nothing of what is in it.

The marker word stands in folder names, file names, texts and broken files.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scitex_writer import rounding

_REPO = Path(__file__).resolve().parents[3]
_WORD = "Zyxomma"


@pytest.fixture
def project(tmp_path):
    folder = tmp_path / _WORD
    for part in ("00_shared", "01_manuscript"):
        shutil.copytree(_REPO / part, folder / part, symlinks=True)
    (folder / "00_shared/latex_styles/packages.tex").write_text(
        f"% {_WORD}\n{rounding.OLD_LINE}\n"
    )
    contents = folder / "01_manuscript/contents"
    (tmp_path / "other.tex").write_text(f"{_WORD} \\num{{12345}}")
    (contents / f"{_WORD}_link.tex").symlink_to(tmp_path / "other.tex")
    (contents / f"{_WORD}_bytes.tex").write_bytes(
        b"\\num{54321} " + _WORD.encode() + b"\xff\xfe"
    )
    (contents / f"{_WORD}_large.tex").write_text(f"% {_WORD}" * 500_000)
    (contents / f"{_WORD}_open.tex").write_text(
        f"\\begin{{tabular}}{{S {_WORD} \\num{{{_WORD} 7"
    )
    inputs = "".join(
        f"\\input{{./01_manuscript/contents/{_WORD}_{name}}}\n"
        for name in ("link", "bytes", "large", "open", "absent")
    )
    (contents / "results.tex").write_text(
        f"{_WORD} \\num{{12345}} \\num{{5}} \\num{{1,234}} \\num{{7 {_WORD}}}\n{inputs}"
    )
    return folder


def _run(project, *options):
    command = [sys.executable, "-m", "scitex_writer", "check-printed-numbers"]
    return subprocess.run(
        [*command, "-p", str(project), "--counts", *options],
        capture_output=True, text=True, cwd=_REPO,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(
            [str(_REPO / "src"), os.environ.get("PYTHONPATH", "")])},
    )  # fmt: skip


def test_each_kind_is_counted_once(project):
    # Arrange
    expected = {
        "values_changed": 3, "commas_misread": 1, "zeros_added": 1,
        "numbers_not_read": 1, "files_outside": 1, "files_too_large": 1,
        "files_not_utf8": 1, "files_missing": 1, "documents_read": 1, "failed": 0,
    }  # fmt: skip
    # Act
    counts = rounding.count_numbers(project)
    # Assert
    assert {name: counts[name] for name in expected} == expected


def test_the_result_holds_only_integers_under_fixed_names(project, tmp_path):
    # Arrange
    empty = rounding.count_numbers(tmp_path)
    # Act
    counts = rounding.count_numbers(project)
    # Assert
    assert (list(counts), {type(n) for n in counts.values()}) == (list(empty), {int})


@pytest.mark.parametrize("options", [[], ["--json"], ["--strict", "--json"]])
def test_the_word_is_nowhere_in_the_output(project, options):
    # Arrange: the full list does hold the word
    full = str(rounding.printed_numbers(project))
    # Act
    done = _run(project, *options)
    # Assert
    said = done.stdout + done.stderr
    assert [_WORD in full, "values_changed" in said, _WORD in said] == [
        True, True, False,
    ]  # fmt: skip


def test_a_check_that_breaks_says_no_word_either(project):
    # Arrange
    impossible = [f"{_WORD}"]
    # Act
    counts = rounding.count_numbers(project, impossible)
    # Assert
    assert (counts.pop("failed"), set(counts.values())) == (1, {0})


def test_a_folder_that_is_not_there(project):
    # Arrange
    gone = project / f"{_WORD}_gone"
    # Act
    done = _run(gone, "--json")
    # Assert
    assert _WORD not in done.stdout + done.stderr


# EOF
