#!/usr/bin/env python3
# File: tests/integration/test_engine_tectonic_finds_files.py

"""Tectonic finds what the text names from the project folder.

It ignores its search path with ``--untrusted``: the reference list was empty,
and a figure or a style of one's own was "not found". With one rerun only, every
citation was a [?]. The real engine script
runs the real Tectonic (it downloads its packages the first time).
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
_ENGINE = _REPO / "scripts/shell/modules/engines/compile_tectonic.sh"

pytestmark = [
    pytest.mark.skipif(shutil.which("tectonic") is None, reason="needs tectonic"),
    pytest.mark.skipif(shutil.which("yq") is None, reason="the engine needs yq"),
]

_TEX = r"""\documentclass{article}
\usepackage{graphicx}
\usepackage{./00_shared/own}
\begin{document}
\typeout{OWN STYLE: \ownword}
\cite{Lee2021} \input{01_manuscript/contents/part}
\includegraphics{./01_manuscript/contents/square.png}
\bibliographystyle{plain}
\bibliography{01_manuscript/contents/bibliography}
\end{document}
"""
_ENDLESS = r"\documentclass{article}\begin{document}\def\x{\x}\x\end{document}"
# Each pass writes another number for the label to the .aux.
_NEVER_SETTLES = r"""\documentclass{article}
\makeatletter
\providecommand\passes{0}
\begin{document}
\count255=\passes\relax \advance\count255 by 1\relax
\immediate\write\@auxout{\gdef\string\passes{\the\count255}}
\edef\@currentlabel{\the\count255}\label{a} See \ref{a}.
\end{document}
"""
# A white pixel.
_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de"
    "0000000c49444154789c63f8ffff3f0005fe02fe0def46b80000000049454e44ae426082"
)


def _start(root, document="manuscript", **settings):
    """The engine script on ``<document>.tex``, in a process group of its own."""
    script = (
        f"export SCITEX_WRITER_DOC_TYPE=manuscript; source '{_ENGINE}';"
        f"LOG_DIR=./01_manuscript/logs; compile_with_tectonic ./01_manuscript/{document}.tex"
    )
    env = {
        **os.environ,
        "SCITEX_WRITER_PROJECT_ROOT": str(root),
        "SCITEX_WRITER_ENGINE_ROOT": str(_REPO),
        **settings,
    }
    return subprocess.Popen(
        ["bash", "-c", script], cwd=root, env=env, start_new_session=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
    )  # fmt: skip


def _folders(root):
    return [p.name for p in (root / "01_manuscript" / "logs").iterdir() if p.is_dir()]


@pytest.fixture
def sources(tmp_path):
    """A project whose folder name has a space and Japanese letters."""
    root = tmp_path / "私の paper"
    contents = root / "01_manuscript" / "contents"
    contents.mkdir(parents=True)
    (root / "01_manuscript" / "logs").mkdir()
    (root / "00_shared").mkdir()
    shutil.copytree(_REPO / "config", root / "config", symlinks=True)
    (root / "00_shared" / "own.sty").write_text("\\newcommand{\\ownword}{FOUND}\n")
    (root / "manuscript.tex").write_text("The author's own file of that name.\n")
    (root / "01_manuscript" / "manuscript.tex").write_text(_TEX)
    (contents / "part.tex").write_text("\\typeout{PART: FOUND}\n")
    (contents / "square.png").write_bytes(_PNG)
    (contents / "bibliography.bib").write_text(
        "@article{Lee2021, title={Sleep}, author={Lee, Ann}, journal={J}, year=2021}\n"
    )
    return root


@pytest.fixture
def project(sources):
    """The same project, compiled."""
    _start(sources).communicate(timeout=600)
    return sources


def test_tectonic_finds_what_the_text_names(project):
    # Arrange
    logs = project / "01_manuscript" / "logs"
    wanted = {
        "references": ("manuscript.bbl", r"\bibitem{Lee2021}"),
        "own style": ("manuscript.log", "OWN STYLE: FOUND"),
        "input file": ("manuscript.log", "PART: FOUND"),
        "figure": ("manuscript.log", "square.png"),
        "the pdf itself": ("manuscript.pdf", "%PDF"),
    }
    # Act
    written = {p.name: p.read_text(errors="replace") for p in logs.glob("manuscript.*")}
    lost = [n for n, (file, text) in wanted.items() if text not in written.get(file, "")]
    # Assert
    assert lost == []


def test_the_citation_has_its_number(project):
    # Arrange
    log = project / "01_manuscript" / "logs" / "manuscript.log"
    # Act
    written = log.read_text(encoding="utf-8", errors="replace")
    # Assert
    assert ("PART: FOUND" in written, "undefined" in written) == (True, False)


def test_no_folder_of_links_is_left(project):
    # Arrange
    root = project
    # Act
    left = _folders(root)
    # Assert
    assert left == []


def test_a_compile_clears_what_a_killed_one_left(sources):
    # Arrange
    left = sources / "01_manuscript" / "logs" / "tectonic_4711_815"
    left.mkdir(parents=True)
    (left / "00_shared").symlink_to(sources / "00_shared")
    old = time.time() - 2 * 86400
    os.utime(left, (old, old))
    # Act
    _start(sources).communicate(timeout=600)
    # Assert
    assert not left.exists()


def test_no_folder_is_left_after_the_time_limit(sources):
    # Arrange
    (sources / "01_manuscript" / "manuscript.tex").write_text(_ENDLESS)
    # Act
    said, _ = _start(sources, SCITEX_WRITER_COMPILE_TIMEOUT="3").communicate(timeout=60)
    # Assert
    assert ("timed out after 3s" in said, _folders(sources)) == (True, [])


def test_no_folder_is_left_after_a_stop(sources):
    # Arrange
    (sources / "01_manuscript" / "manuscript.tex").write_text(_ENDLESS)
    engine = _start(sources)
    end = time.monotonic() + 60
    while not _folders(sources) and time.monotonic() < end:
        time.sleep(0.05)
    before = _folders(sources)
    # Act
    os.killpg(engine.pid, signal.SIGTERM)
    engine.communicate(timeout=30)
    time.sleep(1)
    # Assert
    assert (len(before), _folders(sources)) == (1, [])


def test_two_compiles_at_one_time_do_not_meet(sources):
    # Arrange
    names = ("manuscript", "other")
    (sources / "01_manuscript" / "other.tex").write_text(_TEX)
    logs = sources / "01_manuscript" / "logs"
    # Act
    engines = [_start(sources, name) for name in names]
    for engine in engines:
        engine.communicate(timeout=600)
    # Assert
    assert [r"\bibitem{Lee2021}" in (logs / f"{n}.bbl").read_text() for n in names] == [
        True,
        True,
    ]


def test_the_limit_of_passes_is_said(sources):
    # Arrange
    (sources / "01_manuscript" / "manuscript.tex").write_text(_NEVER_SETTLES)
    # Act
    said, _ = _start(sources).communicate(timeout=600)
    # Assert
    assert "Tectonic stopped at its limit of 6 reruns and numbers still changed" in said


def test_the_authors_file_of_that_name_is_untouched(project):
    # Arrange
    own = project / "manuscript.tex"
    # Act
    text = own.read_text()
    # Assert
    assert text == "The author's own file of that name.\n"


# EOF
