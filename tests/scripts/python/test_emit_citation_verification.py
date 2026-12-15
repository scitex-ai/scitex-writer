#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: scripts/python/emit_citation_verification.py
#
# THE GAP THIS CLOSES. A Live Paper reader colours every citation by a verdict
# in the bundle's citation-verification.json. Writer never wrote one, so every
# citation showed "not yet confirmed". The compile now writes
# <pdf>-citation-verification.json from scitex-scholar's verdicts, and, when
# no check can run, a file that says "unchecked" instead of nothing.
#
# NO mocks / NO monkeypatch: real tmp_path projects with real .tex/.bib files;
# verdicts arrive through the citation-trust check's verifier seam (real
# callables), and the CLI run uses scholar's deterministic --offline mode.

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

from _citation_trust_verifier import VerificationUnavailable  # noqa: E402
from emit_citation_verification import (  # noqa: E402
    SCHEMA,
    build_report,
    output_path_for,
    to_contract,
)

_SCRIPT = ROOT_DIR / "scripts" / "python" / "emit_citation_verification.py"

_TEX = r"""
\documentclass{article}
\begin{document}
Known \cite{Real2020} and made up \cite{Bogus2099}.
\bibliography{bibliography}
\end{document}
"""

_BIB = """
@article{Real2020,
  title = {Attention is all you need},
  author = {Vaswani, Ashish},
  year = {2017},
  doi = {10.48550/arXiv.1706.03762}
}
@article{Bogus2099,
  title = {Quantum telepathic gradient descent in fungal networks},
  author = {Nobody, A.},
  year = {2099}
}
"""

_VERDICTS = [
    {
        "key": "Real2020",
        "status": "verified",
        "doi": "10.48550/arXiv.1706.03762",
        "resolver_source": "crossref",
        "detail": "doi resolved; title 0.98",
    },
    {"key": "Bogus2099", "status": "hallucinated", "detail": "no source has it"},
]


def _verifier(verdicts=None, raises=None):
    """A real callable through the verifier seam (not a mock)."""

    def verify(
        project_dir, bib=None, offline=False, min_confidence=0.8, cited_keys=None
    ):
        if raises is not None:
            raise raises
        return [dict(v) for v in (verdicts or []) if v["key"] in (cited_keys or [])]

    return verify


@pytest.fixture
def project(tmp_path):
    (tmp_path / "manuscript.tex").write_text(_TEX, encoding="utf-8")
    (tmp_path / "bibliography.bib").write_text(_BIB, encoding="utf-8")
    (tmp_path / "manuscript.pdf").write_bytes(b"%PDF-1.4\n% compiled\n")
    return tmp_path


def _build(project, **kwargs):
    kwargs.setdefault("use_cache", False)
    return build_report(
        project,
        project / "manuscript.pdf",
        tex=[str(project / "manuscript.tex")],
        **kwargs,
    )


# ---------------------------------------------------------------- checked


def test_checked_report_has_a_verdict_per_cited_key(project):
    # Arrange
    verifier = _verifier(_VERDICTS)
    # Act
    report = _build(project, verifier=verifier)
    # Assert
    assert {k: v["status"] for k, v in report["citations"].items()} == {
        "Real2020": "verified",
        "Bogus2099": "stub",
    }


def test_checked_report_says_it_was_checked(project):
    # Arrange
    verifier = _verifier(_VERDICTS)
    # Act
    report = _build(project, verifier=verifier)
    # Assert
    assert report["checker"]["state"] == "checked"


def test_report_is_bound_to_the_pdf(project):
    # Arrange
    import hashlib

    digest = hashlib.sha256((project / "manuscript.pdf").read_bytes()).hexdigest()
    # Act
    report = _build(project, verifier=_verifier(_VERDICTS))
    # Assert
    assert (report["schema"], report["pdf_sha256"]) == (SCHEMA, digest)


def test_resolved_doi_carries_its_link(project):
    # Arrange
    verifier = _verifier(_VERDICTS)
    # Act
    entry = _build(project, verifier=verifier)["citations"]["Real2020"]
    # Assert
    assert (entry["match"], entry["link"]) == (
        "doi",
        "https://doi.org/10.48550/arXiv.1706.03762",
    )


# ---------------------------------------------------------------- unchecked


def test_unavailable_checker_writes_unchecked(project):
    # Arrange
    verifier = _verifier(
        raises=VerificationUnavailable("scitex-scholar is not installed")
    )
    # Act
    report = _build(project, verifier=verifier)
    # Assert
    assert (report["checker"]["state"], report["checker"]["reason"]) == (
        "unchecked",
        "scitex-scholar is not installed",
    )


def test_unchecked_report_marks_every_key_unknown(project):
    # Arrange
    verifier = _verifier(raises=VerificationUnavailable("offline"))
    # Act
    report = _build(project, verifier=verifier)
    # Assert
    assert {(v["status"], v["match"]) for v in report["citations"].values()} == {
        ("unknown", "unchecked")
    }


def test_missing_bibliography_writes_unchecked(project):
    # Arrange
    (project / "bibliography.bib").unlink()
    # Act
    report = _build(project, verifier=_verifier(_VERDICTS))
    # Assert
    assert report["checker"]["reason"] == "no bibliography was found for the manuscript"


def test_turned_off_check_writes_unchecked(project):
    # Arrange
    env = dict(os.environ, SCITEX_WRITER_CITATION_TRUST="off")
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]);"
        "from emit_citation_verification import build_report;"
        "import json; print(json.dumps(build_report(sys.argv[2], sys.argv[2] + '/manuscript.pdf',"
        " tex=[sys.argv[2] + '/manuscript.tex'], use_cache=False)['checker']))"
    )
    # Act
    out = subprocess.run(
        [
            sys.executable,
            "-c",
            code,
            str(ROOT_DIR / "scripts" / "python"),
            str(project),
        ],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    # Assert
    assert json.loads(out.stdout)["state"] == "unchecked"


def test_partial_failure_keeps_the_verdicts_it_has(project):
    # Arrange
    verifier = _verifier([_VERDICTS[0]])
    # Act
    report = _build(project, verifier=verifier)
    # Assert
    assert (
        report["citations"]["Real2020"]["status"],
        report["citations"]["Bogus2099"]["status"],
    ) == (
        "verified",
        "unknown",
    )


def test_offline_not_found_is_not_a_verdict(project):
    # Arrange
    verifier = _verifier(_VERDICTS[1:])
    # Act
    report = _build(project, verifier=verifier, offline=True)
    # Assert
    assert report["citations"]["Bogus2099"]["match"] == "unchecked"


def test_offline_run_without_real_verdicts_says_unchecked(project):
    # Arrange
    verifier = _verifier(
        [dict(_VERDICTS[1]), {"key": "Real2020", "status": "unverified"}]
    )
    # Act
    report = _build(project, verifier=verifier, offline=True)
    # Assert
    assert (report["checker"]["state"], report["checker"]["reason"]) == (
        "unchecked",
        "verification ran offline, so no source was queried",
    )


def test_offline_placeholder_is_still_a_verdict():
    # Arrange
    verdict = {"status": "stub"}
    # Act
    entry = to_contract(verdict, {}, offline=True)
    # Assert
    assert (entry["status"], entry["match"]) == ("stub", "placeholder")


def test_hand_verified_reference_is_a_declared_exception():
    """A reference no metadata source lists (proceedings without a DOI) that
    the author vouches for in ``manually_verified`` is a declared exception
    with its reason -- never "verified": only a lookup verifies."""
    # Arrange
    verdict = {"status": "hallucinated"}
    fields = {"title": "Appropriate statistics", "manually_verified": "proceedings, checked against the PDF"}
    # Act
    entry = to_contract(verdict, fields)
    # Assert
    assert (entry["status"], entry["match"], entry["reason"]) == (
        "exception",
        "manual",
        "Declared exception, verified by hand: proceedings, checked against the PDF",
    )


def test_hand_verified_reference_is_an_exception_offline_too():
    # Arrange
    verdict = {"status": "hallucinated"}
    # Act
    entry = to_contract(verdict, {"manually_verified": "checked"}, offline=True)
    # Assert
    assert (entry["status"], entry["match"]) == ("exception", "manual")


def test_entry_with_a_doi_is_looked_up_not_excepted():
    """The note never overrides a lookup: an entry with an identifier keeps
    the checker's verdict."""
    # Arrange
    verdict = {"status": "unverified"}
    fields = {"doi": "10.1000/x", "manually_verified": "trust me"}
    # Act
    entry = to_contract(verdict, fields)
    # Assert
    assert (entry["status"], entry["match"]) == ("unverified", "unresolved")


def test_empty_manually_verified_field_changes_nothing():
    # Arrange
    verdict = {"status": "hallucinated"}
    # Act
    entry = to_contract(verdict, {"manually_verified": "  "})
    # Assert
    assert (entry["status"], entry["match"]) == ("stub", "not_found")


# ---------------------------------------------------------------- mapping


@pytest.mark.parametrize(
    ("verdict", "fields", "expected"),
    [
        ({"status": "verified", "doi": "10.1/x"}, {}, ("verified", "doi")),
        ({"status": "verified"}, {"eprint": "1706.03762"}, ("verified", "identifier")),
        ({"status": "unverified"}, {"doi": "10.1/x"}, ("unverified", "unresolved")),
        ({"status": "unverified"}, {"title": "T"}, ("unverified", "metadata")),
        ({"status": "hallucinated"}, {}, ("stub", "not_found")),
        ({"status": "stub"}, {}, ("stub", "placeholder")),
        ({"status": "unlinked"}, None, ("unknown", "not_in_bib")),
        ({"status": "lookup_failed"}, {}, ("unknown", "unchecked")),
        ({"status": "something-new"}, {}, ("unknown", "unchecked")),
    ],
)
def test_scholar_verdict_maps_onto_the_contract(verdict, fields, expected):
    # Arrange
    # Act
    entry = to_contract(verdict, fields)
    # Assert
    assert (entry["status"], entry["match"]) == expected


# ---------------------------------------------------------------- contract


def test_report_satisfies_the_live_paper_contract(project):
    # Arrange
    citations = pytest.importorskip("scitex_live_paper.evidence.citations")
    report = _build(project, verifier=_verifier(_VERDICTS))
    # Act
    entries = citations.citation_entries(report["citations"])
    # Assert
    assert set(entries) == {"Real2020", "Bogus2099"}


def test_cli_writes_the_sidecar_beside_the_pdf(project):
    # Arrange
    pdf = project / "manuscript.pdf"
    env = dict(os.environ, SCITEX_WRITER_CITATION_TRUST_OFFLINE="1")
    # Act
    subprocess.run(
        [
            sys.executable,
            str(_SCRIPT),
            "--pdf",
            str(pdf),
            "--project-dir",
            str(project),
            "--tex",
            str(project / "manuscript.tex"),
            "--no-cache",
        ],
        capture_output=True,
        text=True,
        env=env,
        check=True,
        timeout=300,
    )
    # Assert
    report = json.loads(output_path_for(pdf).read_text(encoding="utf-8"))
    assert set(report["citations"]) == {"Real2020", "Bogus2099"}
