#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test_sclaim_supports.py
# Test file for: scripts/python/register_sentence_claims.py,
#   scripts/python/check_sentence_claims.py, 00_shared/latex_styles/sclaim.tex

r"""``\sclaim``: a sentence claim verified through the evidence it rests on.

A real project, no mocks: a project copied from this repository's template,
two value claims registered in the real scitex-clew store against a real
results file (with source locators), and a sentence

    \sclaim{robust}{n_runs}{Hence an accuracy of \vclaim{acc} over
    \vclaim{n_runs} runs is robust \cite{Wilkinson2016FAIR}.}

registered by the real pre-compile step, verified by Clew, typeset by a real
``pdflatex`` (two passes). Then the results file changes under the claim it
rests on, and the sentence reports SUPPORT_FAILED naming that upstream.

Store-backed (``clew_store``); the TeX tests skip without pdflatex.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scitex_writer._mcp.handlers._claim import add_claim, get_claim

_REPO_ROOT = Path(__file__).resolve().parents[3]
_ENGINE = _REPO_ROOT / "scripts" / "python"
_FLATTEN = _ENGINE / "compile_tex_structure.py"
_RENDER = _ENGINE / "render_claims.py"
_REGISTER = _ENGINE / "register_sentence_claims.py"
_LINT = _ENGINE / "check_sentence_claims.py"

pytestmark = pytest.mark.usefixtures("clew_store")

_NEEDS_TEX = pytest.mark.skipif(
    shutil.which("pdflatex") is None or shutil.which("pdftotext") is None,
    reason="pdflatex/pdftotext not available",
)

SENTENCE = (
    "Hence an accuracy of \\vclaim{acc} over \\vclaim{n_runs} runs is robust "
    "\\cite{Wilkinson2016FAIR}."
)
RESULTS = (
    "%% -*- coding: utf-8 -*-\n"
    "\\section{Results}\n"
    "Accuracy reached \\vclaim{acc}.\n"
    "\\sclaim{robust}{n_runs}{" + SENTENCE + "}\n"
)
EMPTY = (
    "%% -*- coding: utf-8 -*-\n"
    "\\section{Discussion}\n"
    "\\sclaim{bare}{}{A sentence resting on nothing.}\n"
)


def _env(project: Path) -> dict:
    env = dict(os.environ)
    env["SCITEX_CLEW_CITATION_RESOLVER"] = "off"
    # Prepend, never replace: a runner may provide the dependencies (scitex-clew
    # among them) through PYTHONPATH, and replacing it hid them from the engine
    # scripts this test runs (the 2.52.0 release leaf: "No module named
    # 'scitex_clew'").
    inherited = env.get("PYTHONPATH")
    src = str(_REPO_ROOT / "src")
    env["PYTHONPATH"] = src + (os.pathsep + inherited if inherited else "")
    return env


def _run(script: Path, project: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(script), str(project)],
        cwd=str(project),
        env=_env(project),
        capture_output=True,
        text=True,
        timeout=600,
    )


def _write_results(project: Path, acc: float) -> None:
    path = project / "results" / "metrics.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"acc": acc, "n_runs": 42}), encoding="utf-8")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A template project with two value claims and one \\sclaim resting on them."""
    root = tmp_path / "paper"
    for part in ("00_shared", "01_manuscript"):
        shutil.copytree(
            _REPO_ROOT / part,
            root / part,
            symlinks=True,
            ignore=shutil.ignore_patterns("*.pdf", "logs", "archive"),
        )
    figures = root / "01_manuscript/contents/figures/compiled/FINAL.tex"
    figures.write_text("%% no figures\n", encoding="utf-8")
    _write_results(root, 0.937)
    for claim_id, pointer, value in (("acc", "/acc", 0.937), ("n_runs", "/n_runs", 42)):
        result = add_claim(
            str(root),
            claim_id,
            "value",
            {"value": value},
            output_file="results/metrics.json",
            source_keys={"value": {"pointer": pointer}},
        )
        assert result["success"], result
    contents = root / "01_manuscript" / "contents"
    (contents / "results.tex").write_text(RESULTS, encoding="utf-8")
    return root


@pytest.fixture
def registered(project: Path) -> subprocess.CompletedProcess:
    proc = _run(_REGISTER, project)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return proc


def _clew_root(project: Path) -> str:
    import scitex_clew

    from scitex_writer._mcp.handlers._claim_clew import _clew_root as root_of

    return root_of(scitex_clew, project)


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


def test_sclaim_registers_a_sentence_claim(project, registered):
    # Arrange
    project_dir = str(project)
    # Act
    result = get_claim(project_dir, "robust")
    # Assert
    assert (result["success"], result["claim"]["type"]) == (True, "sentence")


def test_sclaim_supports_are_listed_then_automatic_without_duplicates(
    project, registered
):
    # Arrange
    project_dir = str(project)
    # Act
    supports = get_claim(project_dir, "robust")["claim"]["supports"]
    # Assert: n_runs listed; acc and the citation found in the text; n_runs once
    assert supports == ["n_runs", "acc", "cite:Wilkinson2016FAIR"]


def test_sclaim_is_located_at_its_call(project, registered):
    # Arrange
    project_dir = str(project)
    # Act
    claim = get_claim(project_dir, "robust")["claim"]
    # Assert
    assert (Path(claim["file_path"]).name, claim["line_number"]) == ("results.tex", 4)


def test_sclaim_reaches_clew_with_the_same_supports(project, registered):
    # Arrange
    import scitex_clew

    # Act
    with scitex_clew.project_root(_clew_root(project)):
        claim = {c.claim_id: c for c in scitex_clew.list_claims(limit=100)}["robust"]
    # Assert
    assert (claim.claim_type, claim.supports) == (
        "text",
        ["n_runs", "acc", "cite:Wilkinson2016FAIR"],
    )


def test_every_cited_key_becomes_a_citation_claim(project):
    # Arrange: a citation outside any \sclaim (and one commented out)
    contents = project / "01_manuscript" / "contents"
    (contents / "introduction.tex").write_text(
        "\\section{Introduction}\nSciPy~\\citep{Virtanen2020SciPy} is used.\n"
        "% \\cite{commented_out}\n",
        encoding="utf-8",
    )
    import scitex_clew

    # Act
    proc = _run(_REGISTER, project)
    with scitex_clew.project_root(_clew_root(project)):
        keys = {c.cite_key for c in scitex_clew.list_citations(limit=100)}
    # Assert: the plain citation and the \sclaim's citation; not the comment
    assert (proc.returncode, keys) == (
        0,
        {"Virtanen2020SciPy", "Wilkinson2016FAIR"},
    ), proc.stdout + proc.stderr


def _stored_entry_hash(project: Path) -> str:
    import scitex_clew

    with scitex_clew.project_root(_clew_root(project)):
        cited = {c.cite_key: c for c in scitex_clew.list_citations(limit=100)}
    return cited["Wilkinson2016FAIR"].check["bib_entry_sha256"]


def test_a_reference_corrected_after_its_check_is_checked_again(project, registered):
    # Arrange: the author corrects the entry between two compiles
    before = _stored_entry_hash(project)
    bib = project / "00_shared" / "bib_files" / "bibliography.bib"
    text = bib.read_text(encoding="utf-8")
    head = text.index("{Wilkinson2016FAIR,") + len("{Wilkinson2016FAIR,")
    bib.write_text(text[:head] + "\n  abstract = {Added}," + text[head:], "utf-8")
    # Act
    proc = _run(_REGISTER, project)
    # Assert: the stored check is of the corrected entry
    assert (proc.returncode, _stored_entry_hash(project) != before) == (
        0,
        True,
    ), proc.stdout + proc.stderr


def test_an_unchanged_reference_is_not_looked_up_again(project, registered):
    # Arrange: everything is registered
    # Act
    proc = _run(_REGISTER, project)
    # Assert
    assert "Citation claims:" not in proc.stdout, proc.stdout


def test_sclaim_verifies_through_its_supports(project, registered):
    # Arrange
    import scitex_clew

    # Act
    with scitex_clew.project_root(_clew_root(project)):
        result = scitex_clew.verify_all_claims()
    outcome = {c.claim_id: c.outcome for c in result.claims}
    # Assert
    assert (outcome["robust"], result.exit_code) == ("OK", 0), result.to_dict()


def test_a_removed_sclaim_is_withdrawn(project, registered):
    # Arrange
    contents = project / "01_manuscript" / "contents"
    (contents / "results.tex").write_text(
        "\\section{Results}\nNo sentence claim now.\n", encoding="utf-8"
    )
    # Act
    proc = _run(_REGISTER, project)
    # Assert
    assert get_claim(str(project), "robust")["success"] is False, proc.stdout


# ---------------------------------------------------------------------------
# API and CLI: supports passed to Clew unchanged
# ---------------------------------------------------------------------------


def test_api_supports_keep_their_cite_and_file_prefixes(project):
    # Arrange
    config = project / "config" / "train.yaml"
    config.parent.mkdir()
    config.write_text("lr: 0.01\n", encoding="utf-8")
    supports = ["n_runs", "cite:Wilkinson2016FAIR", "file:config/train.yaml"]
    # Act
    result = add_claim(
        str(project),
        "trained",
        "sentence",
        {"text": "We trained with a learning rate of 0.01."},
        supports=supports,
    )
    # Assert
    assert (result["success"], result.get("supports")) == (True, supports), result


def test_api_refuses_a_sentence_as_a_support(project, registered):
    # Arrange
    supports = ["robust"]
    # Act
    result = add_claim(
        str(project), "again", "sentence", {"text": "So it is."}, supports=supports
    )
    # Assert
    assert result["success"] is False, result


def test_cli_claims_add_passes_supports_through(project):
    # Arrange
    from click.testing import CliRunner

    from scitex_writer._cli import main_group

    args = ["claims", "add", "cli_sentence", "sentence", '{"text": "Thus."}']
    args += ["-p", str(project), "--supports", "acc,cite:Wilkinson2016FAIR"]
    # Act
    outcome = CliRunner().invoke(main_group, args + ["--supports", "n_runs"])
    # Assert
    assert get_claim(str(project), "cli_sentence")["claim"]["supports"] == [
        "acc",
        "cite:Wilkinson2016FAIR",
        "n_runs",
    ], outcome.output


# ---------------------------------------------------------------------------
# An upstream value changes: SUPPORT_FAILED, naming the upstream
# ---------------------------------------------------------------------------


@pytest.fixture
def drifted(project: Path, registered) -> subprocess.CompletedProcess:
    _write_results(project, 0.5)
    return _run(_REGISTER, project)


def test_a_changed_upstream_value_reports_support_failed(drifted):
    # Arrange
    proc = drifted
    # Act
    out = proc.stdout
    # Assert
    assert (
        "\\sclaim{robust} does not verify:" in out
        and "SUPPORT_FAILED: robust -> acc (HASH_MISMATCH)" in out
    ), out


def test_a_changed_upstream_value_writes_the_reason_for_the_tooltip(project, drifted):
    # Arrange
    tex = project / "00_shared" / "sclaims_rendered.tex"
    # Act
    text = tex.read_text(encoding="utf-8")
    # Assert
    assert (
        "SUPPORT\\_FAILED: robust -> acc (HASH\\_MISMATCH)"
        in text.split("\\@namedef{clew@why@robust}{")[1]
    )


def test_a_changed_upstream_value_fails_the_sentence_in_clew(project, drifted):
    # Arrange
    import scitex_clew

    # Act
    with scitex_clew.project_root(_clew_root(project)):
        result = scitex_clew.verify_all_claims()
    outcome = {c.claim_id: c.outcome for c in result.claims}
    # Assert
    assert outcome["robust"] == "SUPPORT_FAILED"


# ---------------------------------------------------------------------------
# The lint
# ---------------------------------------------------------------------------


def test_an_sclaim_resting_on_nothing_is_flagged(project):
    # Arrange
    contents = project / "01_manuscript" / "contents"
    (contents / "discussion.tex").write_text(EMPTY, encoding="utf-8")
    # Act
    proc = _run(_LINT, project)
    # Assert
    assert (proc.returncode, "\\sclaim{bare} rests on nothing" in proc.stdout) == (
        1,
        True,
    ), proc.stdout


def test_an_sclaim_with_supports_passes_the_lint(project):
    # Arrange
    lint = _LINT
    # Act
    proc = _run(lint, project)
    # Assert
    assert proc.returncode == 0, proc.stdout


def test_an_sclaim_resting_on_nothing_is_not_registered(project):
    # Arrange
    contents = project / "01_manuscript" / "contents"
    (contents / "discussion.tex").write_text(EMPTY, encoding="utf-8")
    # Act
    _run(_REGISTER, project)
    # Assert
    assert get_claim(str(project), "bare")["success"] is False


# ---------------------------------------------------------------------------
# Real TeX
# ---------------------------------------------------------------------------


def _compile(project: Path) -> tuple[Path, str]:
    """Render claims, flatten, two pdflatex passes; (pdf, log text)."""
    subprocess.run(
        [sys.executable, str(_RENDER), str(project)],
        cwd=str(project),
        env=_env(project),
        capture_output=True,
        text=True,
        check=True,
    )
    subprocess.run(
        [
            sys.executable,
            str(_FLATTEN),
            "01_manuscript/base.tex",
            "01_manuscript/manuscript.tex",
            "--quiet",
        ],
        cwd=str(project),
        capture_output=True,
        text=True,
        check=True,
    )
    env = {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(project)}
    for _ in range(2):
        subprocess.run(
            [
                "pdflatex",
                "-interaction=nonstopmode",
                "-output-directory=01_manuscript",
                "01_manuscript/manuscript.tex",
            ],
            cwd=str(project),
            capture_output=True,
            text=True,
            env=env,
        )
    log = project / "01_manuscript" / "manuscript.log"
    text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    return project / "01_manuscript" / "manuscript.pdf", text


def _pdf_text(pdf: Path) -> str:
    """The PDF's words in reading order, without the wavy-underline glyphs.

    The provenance marks draw their wave with a font glyph that text
    extraction reads as ``:`` and places between the lines, so words are
    sorted by line and position and the wave characters dropped.
    """
    pymupdf = pytest.importorskip("pymupdf")
    words = []
    with pymupdf.open(str(pdf)) as doc:
        for page in doc:
            found = [w for w in page.get_text("words") if w[4].strip(":")]
            found.sort(key=lambda w: w[3])
            line, bottom = 0, None
            placed = []
            for w in found:
                # A new line starts a clear step lower than the word before.
                line += bottom is not None and w[3] - bottom > 4
                bottom = w[3]
                placed.append((line, w[0], w[4].strip(":")))
            words += [word for _, _, word in sorted(placed)]
    return " ".join(words)


def _with_marks(project: Path) -> None:
    """Clew's provenance marks on: clew_rendered.tex + the markers toggle."""
    import scitex_clew

    with scitex_clew.project_root(_clew_root(project)):
        scitex_clew.export_manuscript_tex(
            project / "00_shared" / "clew_rendered.tex", verify=True
        )
    (project / "00_shared" / "clew_presentation_toggles.tex").write_text(
        "\\clewpresmarkerstrue\n", encoding="utf-8"
    )


def _tex_errors(log_text: str) -> list[str]:
    return [line for line in log_text.splitlines() if line.startswith("! ")]


@pytest.fixture(params=["plain", "marks"])
def compiled(request, project: Path, registered) -> tuple[Path, str]:
    if request.param == "marks":
        _with_marks(project)
    return _compile(project)


@_NEEDS_TEX
def test_a_project_with_an_sclaim_compiles(compiled):
    # Arrange
    pdf, log_text = compiled
    # Act
    errors = _tex_errors(log_text)
    # Assert
    assert (pdf.is_file(), errors) == (True, [])


@_NEEDS_TEX
def test_the_sclaim_sentence_prints_unchanged_with_its_values(compiled):
    # Arrange
    pdf, _ = compiled
    # Act
    text = _pdf_text(pdf)
    # Assert
    assert "Hence an accuracy of 0.937 over 42 runs is robust" in text


@_NEEDS_TEX
def test_the_sclaim_position_is_recorded_like_a_vclaim(compiled, project):
    # Arrange
    aux = project / "01_manuscript" / "manuscript.aux"
    # Act
    marks = _marks(aux.read_text(encoding="utf-8", errors="replace"), "robust")
    # Assert: a start and an end mark for the sentence itself
    assert marks >= {"s", "e"}


def _marks(aux_text: str, claim_id: str) -> set:
    import re

    found = re.findall(r"\\v@claimpos\{" + claim_id + r"\}\{\d+(s|e)\}", aux_text)
    return set(found)


@_NEEDS_TEX
def test_a_failing_support_shows_in_the_sentence_tooltip(project, drifted):
    # Arrange
    pymupdf = pytest.importorskip("pymupdf")
    _with_marks(project)
    pdf, log_text = _compile(project)
    # Act
    with pymupdf.open(str(pdf)) as doc:
        tips = [w.field_label or "" for page in doc for w in (page.widgets() or [])]
    # Assert
    assert any("SUPPORT_FAILED: robust -> acc" in tip for tip in tips), (
        tips,
        _tex_errors(log_text),
    )


# EOF
