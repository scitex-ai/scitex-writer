#!/usr/bin/env python3
# File: tests/scripts/python/test__bib_in_place.py

"""The merge replaces the author's .bib in one step and keeps its line ends."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

_MERGE = Path(__file__).resolve().parents[3] / "scripts/python/merge_bibliographies.py"
_OWN = "% my notes\n@article{a1,\n  title = {One},\n  author = {Ito, A},\n  year = {2020}\n}\n"
_NEW = "@article{b2,\n  title = {Two},\n  author = {Mori, B},\n  year = {2021}\n}\n"


def _folder(tmp_path: Path, own: str) -> Path:
    folder = tmp_path / "00_shared/bib_files"
    folder.mkdir(parents=True)
    (folder / "bibliography.bib").write_bytes(own.encode())
    (folder / "found.bib").write_text(_NEW, encoding="utf-8")
    return folder


def _merge(folder: Path, limit: str = "") -> subprocess.CompletedProcess:
    command = [sys.executable, str(_MERGE), str(folder), "--include-output"]
    if limit:
        # Files may not grow beyond this size: a write that stops half-way.
        command = ["bash", "-c", f'{limit}; exec "$@"', "merge", *command]
    return subprocess.run(command, capture_output=True, text=True)


@pytest.mark.parametrize("end", ["\n", "\r\n"], ids=["LF", "CRLF"])
def test_every_line_ends_as_before(tmp_path, end):
    # Arrange
    folder = _folder(tmp_path, _OWN.replace("\n", end))
    # Act
    _merge(folder)
    # Assert
    held = (folder / "bibliography.bib").read_bytes()
    assert b"{b2," in held and held.count(b"\n") == held.count(end.encode())


def test_a_write_that_fails_leaves_the_file_whole(tmp_path):
    # Arrange: 2 KB may be written, the file is larger
    own = _OWN + "% " + "x" * 4000 + "\n"
    folder = _folder(tmp_path, own)
    # Act
    done = _merge(folder, "trap '' XFSZ; ulimit -f 2")
    # Assert
    held = (folder / "bibliography.bib").read_text(encoding="utf-8")
    assert (done.returncode != 0, held) == (True, own)


def test_nothing_is_left_beside_the_file(tmp_path):
    # Arrange
    folder = _folder(tmp_path, _OWN)
    # Act
    _merge(folder)
    # Assert
    assert not [name for name in os.listdir(folder) if name.endswith(".tmp")]


def test_the_rights_of_the_file_stay(tmp_path):
    # Arrange
    folder = _folder(tmp_path, _OWN)
    (folder / "bibliography.bib").chmod(0o640)
    # Act
    _merge(folder)
    # Assert
    assert (folder / "bibliography.bib").stat().st_mode & 0o777 == 0o640


# EOF
