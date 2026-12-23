#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test_sclaim_single_compile.py
# Test file for: scripts/python/register_sentence_claims.py,
#   scripts/python/register_figure_claims.py (--from-sources)

r"""One compile is enough for a sentence resting on a figure, and its text reads.

1. ORDER. Figure claims were registered after the PDF existed (they need its
   anchors file), i.e. after the pre-compile step that registers ``\sclaim``
   sentences. A sentence resting on a figure therefore showed SUPPORT_MISSING
   on the first compile and verified only on the second. The pre-compile
   step now registers the figure claims from the captions first.
2. TEXT. A sentence claim's stored text was its escaped LaTeX
   (``\textbackslash{}vclaim{...}``). It is now the sentence a reader sees:
   values, figure numbers and citations resolved.

No mocks: a template project, a real scitex-clew store (``clew_store``), a
real recorded run that produced the figure, the real engine script.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scitex_writer._mcp.handlers._claim import add_claim

_REPO_ROOT = Path(__file__).resolve().parents[3]
_REGISTER = _REPO_ROOT / "scripts" / "python" / "register_sentence_claims.py"
MEDIA = "01_manuscript/contents/figures/caption_and_media"
LABEL = "fig:09_accuracy"
SENTENCE = (
    "Accuracy reached \\vclaim{acc} over 42~runs "
    "(Fig.~\\ref{fig:09_accuracy}B; 5\\% drop-out, see \\cite{Doe2020})."
)

pytestmark = pytest.mark.usefixtures("clew_store")


def _env() -> dict:
    env = dict(os.environ)
    env["SCITEX_CLEW_CITATION_RESOLVER"] = "off"
    inherited = env.get("PYTHONPATH")
    src = str(_REPO_ROOT / "src")
    env["PYTHONPATH"] = src + (os.pathsep + inherited if inherited else "")
    return env


def _register(project: Path, *options: str) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        [sys.executable, str(_REGISTER), *options, str(project)],
        cwd=str(project),
        env=_env(),
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return proc


def _clew_root(project: Path) -> str:
    import scitex_clew

    from scitex_writer._mcp.handlers._claim_clew import _clew_root as root_of

    return root_of(scitex_clew, project)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A template project: a value claim, a figure a recorded run produced,
    and one ``\\sclaim`` resting on both."""
    import scitex_clew

    root = tmp_path / "paper"
    for part in ("00_shared", "01_manuscript"):
        shutil.copytree(
            _REPO_ROOT / part,
            root / part,
            symlinks=True,
            ignore=shutil.ignore_patterns("*.pdf", "logs", "archive"),
        )
    results = root / "results" / "metrics.json"
    results.parent.mkdir(parents=True)
    results.write_text(json.dumps({"acc": 0.937}), encoding="utf-8")
    result = add_claim(
        str(root),
        "acc",
        "value",
        {"value": 0.937},
        output_file="results/metrics.json",
        source_keys={"value": {"pointer": "/acc"}},
    )
    assert result["success"], result
    media = root / MEDIA
    (media / "09_accuracy.png").write_bytes(b"\x89PNG\r\n\x1a\n accuracy plot")
    (media / "09_accuracy.tex").write_text(
        "\\caption{Accuracy.}\n\\label{fig:09_accuracy}\n", encoding="utf-8"
    )
    with scitex_clew.project_root(_clew_root(root)):
        scitex_clew.start_tracking(
            "2026Y-12M-13D-10h00m00s_plot", script_path=str(root / "plot.py")
        )
        scitex_clew.record_output(media / "09_accuracy.png")
        scitex_clew.stop_tracking()
    contents = root / "01_manuscript" / "contents"
    (contents / "results.tex").write_text(
        "\\section{Results}\n\\sclaim{finding}{fig:09_accuracy}{" + SENTENCE + "}\n",
        encoding="utf-8",
    )
    return root


def _claim(project: Path, claim_id: str):
    import scitex_clew

    with scitex_clew.project_root(_clew_root(project)):
        return {c.claim_id: c for c in scitex_clew.list_claims(limit=1000)}[claim_id]


def test_figure_claim_exists_after_one_pre_compile_step(project):
    # Arrange
    # Act
    _register(project)
    # Assert
    assert _claim(project, LABEL).claim_type == "figure"


def test_sentence_on_a_figure_verifies_on_the_first_compile(project):
    # Arrange
    import scitex_clew

    # Act
    _register(project)
    with scitex_clew.project_root(_clew_root(project)):
        result = scitex_clew.verify_claim("finding")
    # Assert: no SUPPORT_MISSING for the figure on the first pass
    outcomes = {f["entry"]: f["outcome"] for f in result.get("supports") or []}
    assert outcomes[LABEL] == "OK", result


def test_first_compile_writes_no_failure_reason_for_the_sentence(project):
    # Arrange
    # Act
    proc = _register(project)
    # Assert
    assert "SUPPORT_MISSING" not in proc.stdout, proc.stdout


def test_sentence_claim_value_is_reader_text(project):
    # Arrange
    # Act
    _register(project)
    # Assert: value resolved, unknown figure number neutral, no LaTeX left
    assert _claim(project, "finding").claim_value == (
        "Accuracy reached 0.937 over 42 runs (Fig. [ref]B; 5% drop-out, see [Doe2020])."
    )


def test_sentence_claim_value_uses_the_last_compile_labels(project):
    # Arrange: the .aux a previous compile left
    logs = project / "01_manuscript" / "logs"
    logs.mkdir(exist_ok=True)
    (logs / "manuscript.aux").write_text(
        "\\newlabel{fig:09_accuracy}{{3}{5}{Accuracy.}{figure.3}{}}\n"
        "\\bibcite{Doe2020}{12}\n",
        encoding="utf-8",
    )
    # Act
    _register(project)
    # Assert
    assert "(Fig. 3B; 5% drop-out, see [12])" in _claim(project, "finding").claim_value


def _write_aux(project: Path, number: int) -> None:
    logs = project / "01_manuscript" / "logs"
    logs.mkdir(exist_ok=True)
    (logs / "manuscript.aux").write_text(
        f"\\newlabel{{fig:09_accuracy}}{{{{{number}}}{{5}}{{Accuracy.}}{{figure.3}}{{}}}}\n",
        encoding="utf-8",
    )


def test_first_compile_stores_its_own_figure_number(project):
    # Arrange: no .aux yet when the sentences are registered
    _register(project)
    _write_aux(project, 3)
    # Act: the step after the PDF is built
    _register(project, "--refresh-labels")
    # Assert
    assert "(Fig. 3B;" in _claim(project, "finding").claim_value


def test_renumbered_figure_replaces_the_stored_number(project):
    # Arrange: the sentence was stored with the number of the compile before
    _write_aux(project, 2)
    _register(project)
    _write_aux(project, 3)
    # Act: the step after the PDF is built
    _register(project, "--refresh-labels")
    # Assert
    assert "(Fig. 3B;" in _claim(project, "finding").claim_value


def test_refresh_leaves_an_up_to_date_sentence_alone(project):
    # Arrange
    _write_aux(project, 3)
    _register(project)
    # Act
    proc = _register(project, "--refresh-labels")
    # Assert
    assert "refreshed" not in proc.stdout, proc.stdout


def test_refresh_registers_no_new_sentence(project):
    # Arrange
    _write_aux(project, 3)
    # Act
    proc = _register(project, "--refresh-labels")
    # Assert
    assert "finding" not in proc.stdout, proc.stdout


def test_sentence_claim_value_has_no_backslash(project):
    # Arrange
    # Act
    _register(project)
    # Assert
    assert "\\" not in _claim(project, "finding").claim_value


def test_sentence_claim_declares_its_value_plain(project):
    # Arrange
    # Act
    _register(project)
    # Assert: scitex-clew escapes it when it writes TeX
    assert _claim(project, "finding").metadata["claim_value_format"] == "plain"


# EOF
