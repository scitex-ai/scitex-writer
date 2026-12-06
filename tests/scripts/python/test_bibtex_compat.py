#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: scripts/python/_bibtex_compat.py and its use by the
# Bibliography Merge stage (merge_bibliographies.py / merge_bibliographies.sh).
#
# Dog-food 2026-12-06: with bibtexparser 2.x installed the merge script's 1.x
# imports failed, it printed "bibtexparser not installed", exited 1, the shell
# stage still showed a check mark, and the manuscript compiled against an empty
# bib. These run against whichever bibtexparser is installed (1.x or 2.x).

import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("bibtexparser")

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

from _bibtex_compat import format_entries, parse_entries  # noqa: E402

_PY = ROOT_DIR / "scripts" / "python"
_SH = ROOT_DIR / "scripts" / "shell" / "modules" / "merge_bibliographies.sh"

_BIB = """
@article{Wilkinson2016FAIR,
  title = {The {FAIR} Guiding Principles},
  journal = {Scientific Data},
  year = {2016},
  doi = {10.1038/sdata.2016.18}
}
@misc{Tool2024,
  title = {A research software package},
  year = {2024}
}
"""


class TestParseEntries:
    def test_every_entry_type_is_read(self):
        # Arrange
        # Act
        keys = sorted(e["ID"] for e in parse_entries(_BIB))
        # Assert
        assert keys == ["Tool2024", "Wilkinson2016FAIR"]

    def test_entries_use_the_1x_dict_shape(self):
        # Arrange
        # Act
        entry = {e["ID"]: e for e in parse_entries(_BIB)}["Wilkinson2016FAIR"]
        # Assert
        assert (entry["ENTRYTYPE"], entry["doi"]) == (
            "article",
            "10.1038/sdata.2016.18",
        )

    def test_format_then_parse_round_trips(self):
        # Arrange
        entries = parse_entries(_BIB)
        # Act
        again = parse_entries(format_entries(entries))
        # Assert
        assert sorted(e["ID"] for e in again) == ["Tool2024", "Wilkinson2016FAIR"]


def _bib_dir(tmp_path):
    bib_dir = tmp_path / "00_shared" / "bib_files"
    bib_dir.mkdir(parents=True)
    (bib_dir / "bibliography.bib").write_text(_BIB, encoding="utf-8")
    return bib_dir


def _merge(bib_dir):
    return subprocess.run(
        [
            sys.executable,
            str(_PY / "merge_bibliographies.py"),
            str(bib_dir),
            "-o",
            "bibliography.bib",
            "--include-output",
            "-q",
            "--force",
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )


class TestMergeScript:
    def test_merge_succeeds_with_the_installed_bibtexparser(self, tmp_path):
        # Arrange
        bib_dir = _bib_dir(tmp_path)
        # Act
        proc = _merge(bib_dir)
        # Assert
        assert proc.returncode == 0, proc.stdout + proc.stderr

    def test_merged_bib_keeps_every_entry(self, tmp_path):
        # Arrange
        bib_dir = _bib_dir(tmp_path)
        _merge(bib_dir)
        # Act
        keys = sorted(
            e["ID"] for e in parse_entries((bib_dir / "bibliography.bib").read_text())
        )
        # Assert
        assert keys == ["Tool2024", "Wilkinson2016FAIR"]

    def test_unreadable_input_fails_and_leaves_the_bib_unchanged(self, tmp_path):
        # Arrange
        bib_dir = _bib_dir(tmp_path)
        (bib_dir / "broken.bib").write_bytes(b"@misc{X,\n title={\xff\xfe}\n}\n")
        # Act
        proc = _merge(bib_dir)
        # Assert
        assert (proc.returncode, (bib_dir / "bibliography.bib").read_text()) == (
            1,
            _BIB,
        )


class TestMergeStage:
    def test_failed_merge_fails_the_shell_stage(self, tmp_path):
        # Arrange
        bib_dir = _bib_dir(tmp_path)
        (bib_dir / "broken.bib").write_bytes(b"@misc{X,\n title={\xff\xfe}\n}\n")
        env = {
            **os.environ,
            "SCITEX_WRITER_ENGINE_ROOT": str(ROOT_DIR),
            "SCITEX_WRITER_PYTHON": sys.executable,
        }
        # Act
        proc = subprocess.run(
            ["bash", str(_SH)],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        # Assert
        assert proc.returncode == 1


# EOF
