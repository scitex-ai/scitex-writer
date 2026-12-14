#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/emit_citation_verification.py
r"""Write ``<pdf>-citation-verification.json``: a verdict for every citation.

WHY. A PDF reader that marks citations (scitex-live-paper) colours each
``\cite`` link and bibliography entry by whether the reference is a real,
matching source. Without this file every citation shows "not yet confirmed".

HOW. The keys cited by the compiled document are verified with scitex-scholar
(``verify_cites``, the same verifier and verdict cache as the citation-trust
check), at build time. Each scholar verdict maps onto the reader's contract
(scitex-live-paper ``citation-verification.schema.json``, schema
``scitex-live-paper/citation-verification/v1``):

    scholar verdict   status       match
    verified          verified     doi (a DOI resolved) / identifier
    unverified        unverified   unresolved (its identifier did not resolve)
                                   / metadata (title matched, no identifier)
    hallucinated      stub         not_found
    stub              stub         placeholder
    unlinked          unknown      not_in_bib
    lookup_failed     unknown      unchecked

Offline (``--offline`` / ``SCITEX_WRITER_CITATION_TRUST_OFFLINE``) scholar
asks no source, so a fresh "not found" / "did not resolve" is reported as not
checked rather than as a verdict; cached verdicts of an earlier online run
still count.

When no check can run (scitex-scholar not installed, no bibliography, the
check turned off, a resolver failure) the file is still written, saying so:
``checker.state`` is ``"unchecked"`` with the reason, and every citation is
``"unknown"`` / ``"unchecked"``. A verdict is never invented.

OUTPUT::

    {"schema": "scitex-live-paper/citation-verification/v1",
     "pdf_sha256": "<hex of the PDF bytes>", "checked_at": "<ISO-8601>",
     "checker": {"name": "scitex-scholar", "version": "...", "state": "checked",
                 "offline": false},
     "citations": {"<key>": {"status": "verified", "match": "doi",
                             "doi": "...", "link": "https://doi.org/...", ...}}}
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _citation_sources import (  # noqa: E402
    _load_text,
    _resolve_tex_paths,
    extract_cited_keys,
    iter_bib_entries,
    resolve_bib_paths,
)
from _citation_trust_cache import (  # noqa: E402
    cache_lookup,
    cache_path,
    cache_store,
    entry_fingerprint,
    load_cache,
    save_cache,
)
from _citation_trust_verifier import (  # noqa: E402
    VerificationUnavailable,
    default_verifier,
)
from _severity import env_truthy, resolve_level  # noqa: E402
from emit_claim_anchors import sha256_file  # noqa: E402

SCHEMA = "scitex-live-paper/citation-verification/v1"
CHECKER = "scitex-scholar"
OFFLINE_ENV = "SCITEX_WRITER_CITATION_TRUST_OFFLINE"

#: Scholar verdicts that are a property of the bib entry (cacheable).
CACHEABLE = {"verified", "unverified", "stub", "hallucinated"}

_IDENTIFIER_FIELDS = ("doi", "eprint", "arxiv", "arxivid", "pmid", "url")


def output_path_for(pdf: Path) -> Path:
    """``manuscript.pdf`` -> ``manuscript.pdf-citation-verification.json``."""
    return pdf.with_name(f"{pdf.name}-citation-verification.json")


def _scholar_version() -> str | None:
    try:
        from importlib.metadata import PackageNotFoundError, version
    except ImportError:  # pragma: no cover - stdlib on 3.8+
        return None
    try:
        return version(CHECKER)
    except PackageNotFoundError:
        return None


def _doi_link(doi: str | None) -> dict:
    return {"doi": doi, "link": f"https://doi.org/{doi}"} if doi else {}


#: Offline, scholar queries no source: only these verdicts are real then.
_OFFLINE_VERDICTS = {"verified", "stub", "unlinked"}


def to_contract(verdict: dict, fields: dict | None, offline: bool = False) -> dict:
    """One scholar verdict as a citation-verification entry (see module doc).

    A fresh ``offline`` verdict that needed a source (not found, did not
    resolve) is reported as not checked: no source was asked.
    """
    status = verdict.get("status")
    manual = ((fields or {}).get("manually_verified") or "").strip()
    has_identifier = any((fields or {}).get(name) for name in _IDENTIFIER_FIELDS)
    if manual and not has_identifier:
        # An author vouches by hand for a reference no lookup can find (no
        # DOI or other identifier): a declared EXCEPTION with its reason, the
        # same as a hand-declared analysis step in scitex-clew -- never
        # "verified" (only a lookup verifies). An entry with an identifier is
        # always looked up; the note is ignored there.
        return {
            "status": "exception",
            "match": "manual",
            "reason": f"Declared exception, verified by hand: {manual}",
            "provenance": f"bib entry manually_verified; checker said {status!r}",
        }
    if offline and not verdict.get("cached") and status not in _OFFLINE_VERDICTS:
        return _unchecked("verification ran offline, so no source was queried")
    doi = verdict.get("doi") or (fields or {}).get("doi") or None
    detail = verdict.get("detail") or ""
    extra = {
        k: v
        for k, v in (
            ("resolver_source", verdict.get("resolver_source")),
            ("provenance", detail),
        )
        if v
    }
    if status == "verified":
        if verdict.get("doi"):
            return {
                "status": "verified",
                "match": "doi",
                **_doi_link(verdict["doi"]),
                "reason": "The DOI resolves to a record whose title matches the entry.",
                **extra,
            }
        return {
            "status": "verified",
            "match": "identifier",
            "reason": "The entry's identifier resolves to a record whose title matches.",
            **extra,
        }
    if status == "unverified":
        has_id = any((fields or {}).get(name) for name in _IDENTIFIER_FIELDS)
        if has_id:
            return {
                "status": "unverified",
                "match": "unresolved",
                **_doi_link(doi),
                "reason": "The identifier did not resolve to a record whose title matches the entry.",
                **extra,
            }
        return {
            "status": "unverified",
            "match": "metadata",
            "reason": "The title matches a record, but no identifier confirms it.",
            **extra,
        }
    if status == "hallucinated":
        return {
            "status": "stub",
            "match": "not_found",
            "reason": "No matching record was found in any source.",
            **extra,
        }
    if status == "stub":
        return {
            "status": "stub",
            "match": "placeholder",
            "reason": "The entry is an auto-generated placeholder without real metadata.",
            **extra,
        }
    if status == "unlinked":
        return {
            "status": "unknown",
            "match": "not_in_bib",
            "reason": "Cited, but the compiled bibliography has no entry for it.",
            **extra,
        }
    if status == "lookup_failed":
        return {
            "status": "unknown",
            "match": "unchecked",
            "reason": "Not checked: the metadata service could not be reached.",
            **extra,
        }
    return {
        "status": "unknown",
        "match": "unchecked",
        "reason": f"Not checked: unrecognised verdict {status!r} from {CHECKER}.",
        **extra,
    }


def _unchecked(reason: str) -> dict:
    return {
        "status": "unknown",
        "match": "unchecked",
        "reason": f"Not checked: {reason}.",
    }


def _report(pdf: Path, citations: dict, checker: dict) -> dict:
    return {
        "schema": SCHEMA,
        "pdf": pdf.name,
        "pdf_sha256": sha256_file(pdf),
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "checker": checker,
        "citations": dict(sorted(citations.items())),
    }


def build_report(
    project_dir,
    pdf,
    *,
    tex=None,
    bib=None,
    offline=False,
    use_cache=True,
    min_confidence=0.8,
    verifier=default_verifier,
) -> dict:
    """The citation-verification payload for ``pdf`` (see module docstring).

    ``verifier`` is the citation-trust check's injection seam (default: the
    scitex-scholar verifier).
    """
    project_dir, pdf = Path(project_dir).resolve(), Path(pdf)
    offline = bool(offline) or env_truthy(OFFLINE_ENV)
    checker = {"name": CHECKER, "state": "unchecked", "offline": offline}
    version = _scholar_version()
    if version:
        checker["version"] = version

    tex_paths = _resolve_tex_paths(project_dir, tex)
    cited = sorted(extract_cited_keys(_load_text(tex_paths)))

    def unchecked(reason):
        return _report(
            pdf, {k: _unchecked(reason) for k in cited}, {**checker, "reason": reason}
        )

    level = resolve_level(
        "citation_trust",
        None,
        project_dir,
        default="warn",
        env_var="SCITEX_WRITER_CITATION_TRUST",
    )
    if level == "off":
        return unchecked("citation checking is turned off (citation_trust.level: off)")
    if not cited:
        return _report(
            pdf, {}, {**checker, "state": "checked", "reason": "no citations"}
        )
    bib_paths = resolve_bib_paths(project_dir, tex_paths, bib)
    if not bib_paths:
        return unchecked("no bibliography was found for the manuscript")

    entries: dict = {}
    for bib_path in bib_paths:
        text = bib_path.read_text(encoding="utf-8", errors="replace")
        for key, fields in iter_bib_entries(text):
            entries.setdefault(key, fields)
    fingerprints = {k: entry_fingerprint(entries[k]) for k in cited if k in entries}

    cached = load_cache(cache_path(project_dir)) if use_cache else {}
    verdicts = {}
    for key in cited:
        hit = (
            cache_lookup(cached, key, fingerprints.get(key), CACHEABLE)
            if use_cache
            else None
        )
        if hit is not None:
            verdicts[key] = hit
    misses = [k for k in cited if k not in verdicts]
    failure = None
    if misses:
        try:
            fresh = verifier(
                project_dir,
                bib=bib_paths[0],
                offline=offline,
                min_confidence=min_confidence,
                cited_keys=misses,
            )
        except VerificationUnavailable as exc:
            fresh, failure = [], str(exc)
        fresh = [v for v in fresh if v.get("key") in misses]
        verdicts.update({v["key"]: v for v in fresh})
        if use_cache and not offline and fresh:
            save_cache(
                cache_path(project_dir),
                cache_store(cached, fresh, fingerprints, CACHEABLE),
            )

    if not verdicts:
        return unchecked(failure or f"{CHECKER} returned no verdicts")
    citations = {
        key: (
            to_contract(verdicts[key], entries.get(key), offline)
            if key in verdicts
            else _unchecked(failure or f"{CHECKER} returned no verdict for this key")
        )
        for key in cited
    }
    if all(entry["status"] == "unknown" for entry in citations.values()):
        reasons = sorted({entry["reason"] for entry in citations.values()})
        checker["reason"] = "; ".join(
            r.removeprefix("Not checked: ").rstrip(".") for r in reasons
        )
        return _report(pdf, citations, checker)
    checker["state"] = "checked"
    if failure:
        checker["reason"] = f"{len(misses)} citation(s) not checked: {failure}"
    return _report(pdf, citations, checker)


def emit(project_dir, pdf: Path, out: Path | None = None, **kwargs) -> dict:
    """Write the sidecar for ``pdf``; return its payload."""
    payload = build_report(project_dir, pdf, **kwargs)
    out = out or output_path_for(Path(pdf))
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp.replace(out)
    return payload


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pdf", required=True, type=Path, help="the compiled PDF")
    parser.add_argument("--project-dir", type=Path, default=Path.cwd())
    parser.add_argument(
        "--tex",
        action="append",
        default=None,
        help="the compiled .tex whose \\cite keys are checked (repeatable)",
    )
    parser.add_argument(
        "--bib", default=None, help="bibliography (default: from the tex)"
    )
    parser.add_argument(
        "--offline", action="store_true", help="never touch the network"
    )
    parser.add_argument("--no-cache", action="store_true", help="re-verify every key")
    parser.add_argument(
        "--out", type=Path, help="default: <pdf>-citation-verification.json"
    )
    args = parser.parse_args(argv)
    if not args.pdf.is_file():
        print(f"ERRO:     citation verification: no PDF at {args.pdf}", file=sys.stderr)
        return 1
    out = args.out or output_path_for(args.pdf)
    payload = emit(
        args.project_dir,
        args.pdf,
        out,
        tex=args.tex,
        bib=args.bib,
        offline=args.offline,
        use_cache=not args.no_cache,
    )
    counts: dict = {}
    for entry in payload["citations"].values():
        counts[entry["status"]] = counts.get(entry["status"], 0) + 1
    summary = ", ".join(f"{n} {s}" for s, n in sorted(counts.items())) or "no citations"
    state = payload["checker"]["state"]
    reason = payload["checker"].get("reason")
    print(
        f"INFO:     Citation verification ({state}{': ' + reason if reason else ''}): "
        f"{summary} -> {out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

# EOF
