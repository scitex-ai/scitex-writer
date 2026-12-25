#!/usr/bin/env python3
# File: tests/scripts/shell/modules/test_cleanup.py
# Test file for: scripts/shell/modules/cleanup.sh

"""The clean-up keeps the author's files and the new label numbers. Real cleanup.sh."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[4]
_CLEANUP = _REPO_ROOT / "scripts/shell/modules/cleanup.sh"

pytestmark = pytest.mark.skipif(shutil.which("yq") is None, reason="yq not available")

OLD, NEW = "numbers of the compile before", "numbers of this compile"


@pytest.fixture
def clean(tmp_path):
    """Run the clean-up of a supplement with (text, time) of its two .aux files."""
    root = tmp_path / "paper"
    for part in ("00_shared", "02_supplementary", "config"):
        shutil.copytree(_REPO_ROOT / part, root / part, symlinks=True)
    beside_the_pdf = root / "02_supplementary" / "supplementary.aux"
    in_the_logs = root / "02_supplementary" / "logs" / "supplementary.aux"
    in_the_logs.parent.mkdir(exist_ok=True)

    def run(copy, written, author=None):
        if author is not None:
            (root / author).parent.mkdir(parents=True, exist_ok=True)
            (root / author).write_text("my work", encoding="utf-8")
        for path, state in ((beside_the_pdf, copy), (in_the_logs, written)):
            path.unlink(missing_ok=True)
            if state is not None:
                path.write_text(state[0], encoding="utf-8")
                os.utime(path, (state[1], state[1]))
        # BASH_ENV may change the folder every bash starts in
        inherited = {k: v for k, v in os.environ.items() if k != "BASH_ENV"}
        proc = subprocess.run(
            ["bash", str(_CLEANUP)],
            cwd=str(root),
            env={
                **inherited,
                "SCITEX_WRITER_DOC_TYPE": "supplementary",
                "SCITEX_WRITER_ENGINE_ROOT": str(_REPO_ROOT),
                "SCITEX_WRITER_PROJECT_ROOT": str(root),
                "SCITEX_WRITER_LOG_DIR": str(tmp_path),
            },
            capture_output=True,
            text=True,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        if author is not None:
            return (root / author).is_file()
        return in_the_logs.read_text(encoding="utf-8")

    return run


def test_the_copy_of_the_last_compile_does_not_replace_the_new_numbers(clean):
    # Arrange
    copy, written = (OLD, 1_000_000), (NEW, 2_000_000)
    # Act
    kept = clean(copy, written)
    # Assert
    assert kept == NEW


def test_numbers_written_beside_the_document_go_to_the_logs(clean):
    # Arrange
    copy = (NEW, 2_000_000)
    # Act
    kept = clean(copy, None)
    # Assert
    assert kept == NEW



@pytest.mark.parametrize(
    "name",
    [
        "response_v2.tex",
        "supplier_volume.pdf",
        "02_supplementary/contents/discussion_bak.tex",
        "02_supplementary/contents/figures/caption_and_media/02_subakut.tif",
        "02_supplementary/contents/#discussion.tex#",
        "02_supplementary/minutes_of_the_meeting.log",
    ],
)
def test_a_file_of_the_author_stays_whatever_its_name(clean, name):
    # Arrange
    numbers = (NEW, 2_000_000)
    # Act
    stayed = clean(numbers, None, author=name)
    # Assert
    assert stayed


# EOF
