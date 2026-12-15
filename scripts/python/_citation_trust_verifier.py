#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_citation_trust_verifier.py
# Purpose: The scitex-scholar verifier behind check_citation_trust.py -- the
#          default of its ``verifier=`` injection seam. Split out of
#          check_citation_trust.py; that module re-exports these names.

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _citation_sources import iter_bib_entries  # noqa: E402


class VerificationUnavailable(RuntimeError):
    """Verification could not be RUN (missing scholar, bad bib, network, crash).

    Distinct from "verification ran and found problems". This is the fail-loud
    signal: the check reports it at the resolved level and never emits a PASS.
    """


def scholar_entries(bib):
    """The bib's entries in scitex-scholar's shape (``{ID: {"ID", ...fields}}``).

    Parsed by the gate's own dependency-free reader, the same one that found
    the cited keys. Left to itself, scholar parses the bib with
    ``bibtexparser.loads`` -- the 1.x API, gone in bibtexparser 2.x -- and on a
    2.x install falls back to a regex that only knows @article /
    @inproceedings / @book, so every @misc / @software / @techreport citation
    came back "unlinked" after a ``module 'bibtexparser' has no attribute
    'loads'`` error.
    """
    text = Path(bib).read_text(encoding="utf-8", errors="replace")
    return {key: {"ID": key, **fields} for key, fields in iter_bib_entries(text)}


def shared_title_similarity():
    """scitex-clew's title scorer: the ONE citation-title normaliser.

    The writer's trust check and clew's citation check used to normalise
    titles differently (scholar's own regex vs clew's LaTeX-aware one), so a
    DOI could be verified by one and a "weak title match" in the other.
    Both now score titles with :func:`scitex_clew.title_similarity` (LaTeX
    braces, commands, accents, math mode, HTML, NFKC, diacritics, dashes,
    subtitles). clew ships in the same ``[all]`` extra as scholar; without
    it the check cannot run the shared rule, so it says so instead of
    silently scoring with another one.
    """
    try:
        from scitex_clew import title_similarity
    except Exception as exc:  # not installed or too old
        raise VerificationUnavailable(
            "scitex_clew.title_similarity is unavailable "
            f"({type(exc).__name__}: {exc}), so citation titles could NOT be "
            "compared -- install the extra: uv pip install 'scitex-writer[all]'"
        ) from exc
    return title_similarity


def default_verifier(
    project_dir, bib=None, offline=False, min_confidence=0.8, cited_keys=None
):
    """Verify cited keys via scitex-scholar; return a list of verdict dicts.

    ``cited_keys`` is the set to verify (the gate's own cited set, so scholar
    does not re-scan the project's .tex on its own); ``None`` lets scholar
    discover them.

    Each verdict is ``{"key", "status", "detail", "confidence"}``. Raises
    :class:`VerificationUnavailable` when verification cannot be run at all
    (scitex-scholar absent, bib unresolvable, resolver/network failure) -- the
    caller turns that into a loud warning/error, never a pass.

    This is the DEFAULT injection seam: callers (and tests) pass a callable with
    the same signature to exercise the check without a network.
    """
    try:
        from scitex_scholar.verify_cites import verify_cites
    except Exception as exc:  # not installed, too old, or a broken install
        raise VerificationUnavailable(
            "scitex_scholar.verify_cites is unavailable "
            f"({type(exc).__name__}: {exc}), so citations could NOT be verified "
            "-- install the extra: uv pip install 'scitex-writer[all]'"
        ) from exc
    similarity = shared_title_similarity()
    try:
        report = verify_cites(
            str(project_dir),
            bib=Path(bib) if bib else None,
            min_confidence=min_confidence,
            offline=offline,
            cited_keys=None if cited_keys is None else sorted(cited_keys),
            entries=scholar_entries(bib) if bib else None,
            write=False,
            title_similarity=similarity,
        )
    except Exception as exc:  # resolver / network / bib failure -- never swallow
        raise VerificationUnavailable(
            f"scitex-scholar verify_cites() failed: {type(exc).__name__}: {exc}"
        ) from exc
    return [
        {
            "key": status.key,
            "status": (status.status or "").strip().lower(),
            "detail": getattr(status, "provenance", "") or "",
            "confidence": getattr(status, "match_confidence", None),
            # What resolved it (citation-verification.json carries both).
            "doi": getattr(status, "doi", None) or None,
            "resolver_source": getattr(status, "resolver_source", None) or None,
        }
        for status in report.statuses
    ]


# EOF
