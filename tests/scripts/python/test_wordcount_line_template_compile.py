#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test_wordcount_line_template_compile.py

r"""The PDF's word-count line takes the singular for a count of exactly 1.

A compiled manuscript printed "1 figures, 0 tables, ...": the nouns were
literal text in the template's ``wordcount.tex``, so the 2.51.4 fix (which
changed only the terminal summary of ``count_words.sh``) never reached the PDF.
The line now uses ``\readwordcountnoun`` / ``\scitextabletotalnoun`` from
``formatting.tex``.

A real compile, no mocks: a fresh project is copied from this repository's own
template (``00_shared/`` + ``01_manuscript/``, the tree a new project is
cloned from), count files are written where ``count_words.sh`` writes them,
and the manuscript is flattened by the real flattener and typeset by a real
``pdflatex`` (two passes, so the table total in the ``.aux`` is read back).

``pdflatex`` runs from PATH, else inside the writer's texlive SIF
(``$STXW_TEXLIVE_APPTAINER_SIF`` or ``~/.scitex/writer/containers/texlive.sif``)
via apptainer; skipped when neither exists.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[3]
_FLATTEN = _REPO_ROOT / "scripts/python/compile_tex_structure.py"

#: "<n> figure(s), <n> table(s), <n> word(s) for abstract, and <n> word(s) for
#: main text" -- the head of the word-count line, whitespace-normalised.
_LINE = re.compile(
    r"(\d+) (figures?), (\d+) (tables?), (\d+) (words?) for abstract, "
    r"and ([\d,]+) (words?) for main text"
)


def _texlive_sif() -> Path | None:
    for candidate in (
        os.environ.get("STXW_TEXLIVE_APPTAINER_SIF"),
        str(Path.home() / ".scitex" / "writer" / "containers" / "texlive.sif"),
    ):
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return None


def _runner(work: Path, engine: str = "pdflatex"):
    """argv prefix that runs ``engine`` in ``work``, or None."""
    if shutil.which(engine):
        return []
    sif = _texlive_sif()
    if sif is not None and shutil.which("apptainer"):
        return ["apptainer", "exec", "--bind", f"{work}:{work}", "--pwd",
                str(work), str(sif)]  # fmt: skip
    return None


def _project(tmp_path: Path, counts: dict[str, int]) -> Path:
    """A fresh project from the template, with the given word-count files."""
    project = tmp_path / "paper"
    for part in ("00_shared", "01_manuscript"):
        shutil.copytree(
            _REPO_ROOT / part,
            project / part,
            symlinks=True,
            ignore=shutil.ignore_patterns("*.pdf", "logs", "archive"),
        )
    figures = project / "01_manuscript/contents/figures/compiled/FINAL.tex"
    figures.write_text("%% no figures\n", encoding="utf-8")
    for generated in ("claims_rendered.tex", "scitex_writer_version.tex"):
        path = project / "00_shared" / generated
        if not path.exists():
            path.write_text("%% generated at compile time\n", encoding="utf-8")
    wordcounts = project / "01_manuscript/contents/wordcounts"
    wordcounts.mkdir(parents=True, exist_ok=True)
    for key, value in counts.items():
        (wordcounts / f"{key}_count.txt").write_text(f"{value}\n", encoding="utf-8")
    return project


def _compiled_line(tmp_path: Path, counts: dict[str, int]) -> re.Match:
    text = _page_text(_project(tmp_path, counts), "pdflatex")
    match = _LINE.search(" ".join(text.split()))
    assert match, "word-count line not found in the PDF text"
    return match


def _page_text(project: Path, engine: str) -> str:
    """The text of the PDF that two runs of ``engine`` make of the paper."""
    if not shutil.which("pdftotext"):
        pytest.skip("pdftotext not available")
    runner = _runner(project, engine)
    if runner is None:
        pytest.skip(f"neither {engine} nor the texlive SIF is available")
    subprocess.run(
        [sys.executable, str(_FLATTEN), "01_manuscript/base.tex",
         "01_manuscript/manuscript.tex", "--quiet"],
        cwd=str(project), capture_output=True, text=True, check=True,
    )  # fmt: skip
    env = {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(project)}
    # Where a container finds more fonts (APPTAINER_BIND, APPTAINERENV_...).
    env |= {k: v for k, v in os.environ.items() if k.startswith("APPTAINER")}
    for _ in range(2):
        subprocess.run(
            [*runner, engine, "-interaction=nonstopmode",
             "-output-directory=01_manuscript", "01_manuscript/manuscript.tex"],
            cwd=str(project), capture_output=True, text=True, env=env,
        )  # fmt: skip
    log = project / "01_manuscript" / "manuscript.log"
    if "packages are missing on this server" in log.read_text(errors="replace"):
        pytest.skip(f"{engine} finds no Japanese font here")
    pdf = project / "01_manuscript" / "manuscript.pdf"
    assert pdf.is_file(), "no PDF was produced"
    return subprocess.run(
        ["pdftotext", str(pdf), "-"], capture_output=True, text=True, check=True
    ).stdout


def _noun_agrees(count: str, noun: str, singular: str) -> bool:
    return noun == (singular if int(count) == 1 else singular + "s")


def test_count_of_one_takes_the_singular(tmp_path):
    # Arrange
    counts = {"figure": 1, "abstract": 1, "imrd": 1, "introduction": 1,
              "methods": 0, "results": 0, "discussion": 0}  # fmt: skip
    # Act
    line = _compiled_line(tmp_path, counts)
    # Assert
    assert line.group(1, 2, 5, 6, 7, 8) == ("1", "figure", "1", "word", "1", "word")


def test_other_counts_take_the_plural(tmp_path):
    # Arrange
    counts = {"figure": 2, "abstract": 0, "imrd": 1234, "introduction": 1234,
              "methods": 0, "results": 0, "discussion": 0}  # fmt: skip
    # Act
    line = _compiled_line(tmp_path, counts)
    # Assert
    assert line.group(1, 2, 5, 6, 8) == ("2", "figures", "0", "words", "words")


def test_table_noun_agrees_with_the_compiled_table_total(tmp_path):
    # Arrange
    counts = {"figure": 0, "abstract": 5, "imrd": 5}
    # Act
    line = _compiled_line(tmp_path, counts)
    # Assert
    assert _noun_agrees(line.group(3), line.group(4), "table")


def _characters_counted(project: Path, abstract: str) -> Path:
    """``project`` with ``abstract``, counted by the engine's real script."""
    contents = project / "01_manuscript" / "contents"
    text = f"\\begin{{abstract}}\n{abstract}\n\\end{{abstract}}\n"
    (contents / "abstract.tex").write_text(text, encoding="utf-8")
    script = _REPO_ROOT / "scripts/python/_character_count.py"
    subprocess.run(
        [sys.executable, str(script), str(project), "manuscript",
         str(contents / "wordcounts")], check=True, capture_output=True,
    )  # fmt: skip
    return project


def test_a_japanese_paper_has_a_japanese_line(tmp_path):
    # Arrange
    project = _characters_counted(
        _project(tmp_path, {"figure": 1}), "本研究では、AI を使った。"
    )
    # Act
    text = "".join(_page_text(project, "xelatex").split())
    # Assert (the rest may stand on the next line, after its line number)
    assert re.search(r"図1点、表\d点、要旨13文字、本文0文字（はじめに0", text)


def test_an_older_line_of_the_author_says_characters(tmp_path):
    # Arrange
    project = _characters_counted(
        _project(tmp_path, {"figure": 1}), "本研究では、AI を使った。"
    )
    (project / "01_manuscript/contents/wordcount.tex").write_text(
        "\\readwordcountnoun{./01_manuscript/contents/wordcounts/abstract_count.txt}"
        "{word}{words} in the abstract"
    )
    # Act
    text = " ".join(_page_text(project, "xelatex").split())
    # Assert
    assert "13 characters in the abstract" in text


if __name__ == "__main__":
    sys.exit(pytest.main([os.path.abspath(__file__)]))
