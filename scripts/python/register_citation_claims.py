#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/register_citation_claims.py
r"""Register a Clew citation claim for every entry the document cites.

WHY. A citation is its own kind of claim: its source is the cited work. With
one claim per cited entry, Clew can say for each reference whether it names a
real work (the DOI resolves and the record's title, first author and year
match the entry), and every reader of the paper (the "Provenance marks" box,
the Live Paper's Citations tab) counts citations on their own, never among the
data claims.

WHAT. The ``\cite``-family keys of the document's sources (its own directory
and ``00_shared``), in reading order with the file and line of each first
citation, and the bibliography files the document reads (its
``\bibliography`` targets, then ``00_shared/bib_files/*.bib`` for keys not yet
merged), are handed to ``scitex_clew.register_citations``. Clew checks each
entry in the installed offline corpora (crossref-local / openalex-local): a
compile asks no web service unless ``SCITEX_CLEW_CITATION_RESOLVER`` says so
(``auto`` adds Crossref, PubMed and DataCite). It records the entry's file and
hash and the resolution record. A key the document no longer cites is
withdrawn.

Runs before ``clew export-tex`` (render_clew.sh), so the box's citation line
counts this compile's citations. Skipped, with a notice, when scitex-clew is
not installed or the host has no claim store for the project. Never fatal.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _citation_sources import (  # noqa: E402
    _CITE_RE,
    _resolve_tex_paths,
    _strip_tex_comments,
    resolve_bib_paths,
)
from _claims_store import claims_store_unavailable  # noqa: E402

#: Where a project keeps the bibliographies the merge combines.
BIB_SOURCES_DIR = Path("00_shared") / "bib_files"

#: Clew's own switch, and what a compile sets it to when nobody did.
RESOLVER_ENV = "SCITEX_CLEW_CITATION_RESOLVER"
COMPILE_RESOLVER = "offline"


def document_sources(project_dir: Path, document: Path | None) -> list[Path]:
    """The document's own ``.tex`` sources: its directory and ``00_shared``."""
    paths = [Path(p) for p in _resolve_tex_paths(project_dir, None)]
    if document is None:
        return paths
    roots = [document.resolve().parent, (project_dir / "00_shared").resolve()]
    keep = []
    for path in paths:
        resolved = path.resolve()
        if any(resolved.is_relative_to(root) for root in roots):
            keep.append(path)
    return keep


def cited_keys(tex_paths: list[Path]) -> list[dict]:
    r"""``[{"key", "file", "line_number"}]``: each cited key once, first citation."""
    seen: dict[str, dict] = {}
    for path in tex_paths:
        try:
            text = _strip_tex_comments(
                path.read_text(encoding="utf-8", errors="replace")
            )
        except OSError:
            continue
        for match in _CITE_RE.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            for raw in match.group(1).split(","):
                key = raw.strip()
                if key and "#" not in key and key not in seen:
                    seen[key] = {"key": key, "file": str(path), "line_number": line}
    return list(seen.values())


def bibliographies(project_dir: Path, tex_paths: list[Path]) -> list[Path]:
    """The document's bibliography, then the project's unmerged bib sources."""
    bibs = list(resolve_bib_paths(project_dir, [str(p) for p in tex_paths], None))
    sources = project_dir / BIB_SOURCES_DIR
    if sources.is_dir():
        for path in sorted(sources.glob("*.bib")):
            if path.resolve() not in {b.resolve() for b in bibs}:
                bibs.append(path)
    return bibs


def register(project_dir: Path, document: Path | None) -> list:
    """Register the document's citation claims; return Clew's check records."""
    import scitex_clew as clew

    tex_paths = document_sources(project_dir, document)
    keys = cited_keys(tex_paths)
    bibs = bibliographies(project_dir, tex_paths)
    return clew.register_citations(
        keys,
        [str(b) for b in bibs],
        manuscript_file=str(document) if document else None,
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("project_dir", type=Path, nargs="?", default=Path.cwd())
    parser.add_argument(
        "--document",
        type=Path,
        default=None,
        help="the compiled document (default: $SCITEX_WRITER_COMPILED_TEX)",
    )
    args = parser.parse_args(argv)
    project_dir = args.project_dir.resolve()
    document = args.document or (
        Path(os.environ["SCITEX_WRITER_COMPILED_TEX"])
        if os.environ.get("SCITEX_WRITER_COMPILED_TEX")
        else None
    )
    if document is not None and not document.is_absolute():
        document = project_dir / document
    if claims_store_unavailable():
        print("INFO:     Citation claims: skipped (no claim store for this project).")
        return 0
    try:
        import scitex_clew

        if not hasattr(scitex_clew, "register_citations"):
            print(
                "INFO:     Citation claims: skipped (this scitex-clew has no "
                "register_citations; upgrade scitex-clew)."
            )
            return 0
    except ImportError:
        print("INFO:     Citation claims: skipped (scitex-clew is not installed).")
        return 0
    os.environ.setdefault(RESOLVER_ENV, COMPILE_RESOLVER)
    try:
        checks = register(project_dir, document)
    except Exception as exc:  # noqa: BLE001 - reported; citation claims are optional
        print(
            f"WARN:     Citation claims not registered: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 0
    counts: dict[str, int] = {}
    for check in checks:
        counts[check.group] = counts.get(check.group, 0) + 1
    summary = ", ".join(f"{n} {g}" for g, n in sorted(counts.items())) or "none cited"
    print(f"INFO:     Citation claims: {len(checks)} registered ({summary}).")
    for check in checks:
        if check.group != "verified":
            print(f"INFO:       {check.cite_key}: {check.group} — {check.reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# EOF
