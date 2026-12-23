#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/integration/test_engine_3pass_settles.py

"""The 3-pass engine goes on until the page numbers no longer change.

The real engine script runs real pdflatex. The document counts its own passes in
the ``.aux`` file, up to a limit: with the limit 2 it is settled after three
passes, with 4 it needs more, and with 99 it never settles.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
_ENGINE = _REPO / "scripts/shell/modules/engines/compile_3pass.sh"

pytestmark = [
    pytest.mark.skipif(shutil.which("pdflatex") is None, reason="needs pdflatex"),
    pytest.mark.skipif(shutil.which("yq") is None, reason="the engine needs yq"),
]

_DOCUMENT = r"""\documentclass{article}
\makeatletter
\providecommand\passes{0}
\begin{document}
\count255=\passes\relax
\ifnum\count255<LIMIT\relax \advance\count255 by 1\relax \fi
\immediate\write\@auxout{\gdef\string\passes{\the\count255}}
Text.
\end{document}
"""


@pytest.fixture
def compiled(tmp_path):
    """Compile the document with the given limit under ``set -e``."""

    def run(limit):
        for name in ("00_shared", "01_manuscript", "config"):
            shutil.copytree(_REPO / name, tmp_path / name, symlinks=True)
        logs = tmp_path / "logs"
        logs.mkdir()
        (tmp_path / "t.tex").write_text(_DOCUMENT.replace("LIMIT", str(limit)))
        script = (
            f"set -e; export SCITEX_WRITER_DOC_TYPE=manuscript; source '{_ENGINE}';"
            f"LOG_DIR='{logs}'; if compile_with_3pass t.tex; then echo ENGINE-OK; fi"
        )
        env = dict(os.environ)
        env["SCITEX_WRITER_PROJECT_ROOT"] = str(tmp_path)
        env["SCITEX_WRITER_ENGINE_ROOT"] = str(_REPO)
        done = subprocess.run(
            ["bash", "-c", script],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=300,
        )
        output = done.stdout + done.stderr
        assert "ENGINE-OK" in output, output[-3000:]
        return output, (logs / "t.aux").read_text()

    return run


def _passes_run(output):
    return len(re.findall(r"(?:Pass \d/3|Extra pass \d):", output))


def test_a_settled_document_takes_three_passes(compiled):
    # Arrange
    limit = 2
    # Act
    output, _ = compiled(limit)
    # Assert
    assert _passes_run(output) == 3, output


def test_a_document_that_still_changes_gets_more_passes(compiled):
    # Arrange
    limit = 4
    # Act
    output, aux = compiled(limit)
    # Assert
    assert (_passes_run(output), r"\passes{4}" in aux) == (5, True), output


def test_a_document_that_never_settles_stops_and_says_so(compiled):
    # Arrange
    limit = 99
    # Act
    output, _ = compiled(limit)
    # Assert
    assert (_passes_run(output), "still changed after 6 passes" in output) == (
        6,
        True,
    ), output


# EOF
