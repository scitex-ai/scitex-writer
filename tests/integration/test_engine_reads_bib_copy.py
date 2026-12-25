#!/usr/bin/env python3
# File: tests/integration/test_engine_reads_bib_copy.py

"""Each engine prints from the copy of the bibliography the merge made.

latexmk puts the working folder before BIBINPUTS, so that the author's file won
and the preprint was printed while the warning named the journal version. Real
engine scripts, real BibTeX.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
_ENGINES = _REPO / "scripts/shell/modules/engines"
_TEX = r"""\documentclass{article}
\begin{document}
\cite{K}
\bibliographystyle{plain}
\bibliography{01_manuscript/contents/bibliography}
\end{document}
"""
_ENTRY = "@article{{K, title={{{}}}, author={{Lee, Ann}}, journal={{J}}, year=2020}}\n"


def _needs(*programs):
    missing = [p for p in programs if shutil.which(p) is None]
    return pytest.mark.skipif(bool(missing), reason=f"needs {', '.join(missing)}")


@pytest.fixture
def printed(tmp_path):
    """The reference list that this engine makes."""

    def run(engine):
        shutil.copytree(_REPO / "config", tmp_path / "config", symlinks=True)
        bibs = tmp_path / "00_shared" / "bib_files"
        copy = bibs.parent / "made_by_compile" / "01_manuscript" / "contents"
        contents = tmp_path / "01_manuscript" / "contents"
        logs = tmp_path / "01_manuscript" / "logs"
        for folder in (bibs, copy, contents, logs):
            folder.mkdir(parents=True)
        (bibs / "bibliography.bib").write_text(_ENTRY.format("Preprint"))
        (copy / "bibliography.bib").write_text(_ENTRY.format("Journal version"))
        (contents / "bibliography.bib").symlink_to(
            "../../00_shared/bib_files/bibliography.bib"
        )
        (tmp_path / "01_manuscript" / "manuscript.tex").write_text(_TEX)
        script = (
            f"export SCITEX_WRITER_DOC_TYPE=manuscript; source '{_ENGINES}/compile_{engine}.sh';"
            f"LOG_DIR=./01_manuscript/logs; compile_with_{engine} ./01_manuscript/manuscript.tex"
        )
        env = dict(
            os.environ,
            SCITEX_WRITER_PROJECT_ROOT=str(tmp_path),
            SCITEX_WRITER_ENGINE_ROOT=str(_REPO),
            openin_any="p",
            openout_any="p",
        )
        done = subprocess.run(
            ["bash", "-c", script], cwd=tmp_path, env=env,
            capture_output=True, text=True, errors="replace", timeout=300,
        )  # fmt: skip
        found = logs / "manuscript.bbl"
        return found.read_text() if found.exists() else done.stdout + done.stderr

    return run


@pytest.mark.parametrize(
    "engine",
    [
        pytest.param("latexmk", marks=_needs("latexmk", "yq")),
        pytest.param("3pass", marks=_needs("pdflatex", "bibtex", "yq")),
        pytest.param("tectonic", marks=_needs("tectonic", "yq")),
    ],
)
def test_the_journal_version_is_in_the_reference_list(printed, engine):
    # Arrange
    title = "Journal version"
    # Act
    references = printed(engine)
    # Assert
    assert title in references, references[-2000:]


# EOF
