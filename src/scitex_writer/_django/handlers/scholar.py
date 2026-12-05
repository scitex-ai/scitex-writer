#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Scholar-bridge handlers (optional; degrade when scholar absent).

See ``scitex_writer._django.scholar_scope`` for the project-bibliography
contract. Responses carry state and handles (paper ids, citation keys) only;
server filesystem paths never reach the client.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from django.http import JsonResponse

from scitex_writer._ports import scholar as _scholar
from scitex_writer._ports import scholar_cli as _scholar_cli

from ..scholar_scope import resolve_scholar_scope

BIB_DIR = Path("00_shared") / "bib_files"
BIB_FILE = BIB_DIR / "bibliography.bib"


def handle_scholar_status(request, project):
    """Report the bridge's view of the project's scholar link (no paths)."""
    scope = resolve_scholar_scope(request, project)
    return JsonResponse(
        {
            "scholar_importable": _scholar.SCHOLAR_AVAILABLE,
            "scholar_cli_on_path": _scholar_cli.scholar_cli_on_path(),
            "library_available": scope.library_root is not None,
            "project_collection": bool(scope.project_paper_ids()),
            "hosted": scope.hosted,
        }
    )


def handle_scholar_library(request, project):
    """List all papers in the user's scholar library (paginated)."""
    root = resolve_scholar_scope(request, project).library_root
    if root is None:
        return JsonResponse({"entries": [], "count": 0, "reason": "no_library"})

    try:
        limit = max(1, min(int(request.GET.get("limit", "200")), 1000))
    except ValueError:
        limit = 200
    try:
        offset = max(0, int(request.GET.get("offset", "0")))
    except ValueError:
        offset = 0

    cards = _scholar.iter_library_cards(root)
    total = len(cards)
    window = cards[offset : offset + limit]
    return JsonResponse({"entries": window, "count": total, "offset": offset})


def handle_scholar_enrich(request, project):
    """Enrich the project's bibliography into the user's scholar library.

    Runs ``scitex-scholar bibtex enrich`` (metadata only, no browser) from the
    workspace with a RELATIVE bib path, so no server path can appear in its
    output; any absolute path that still does is scrubbed before replying.
    """
    scope = resolve_scholar_scope(request, project)
    bib = project.project_dir / BIB_FILE
    if not bib.is_file():
        return JsonResponse(
            {"ok": False, "log": "This project has no bibliography.bib yet."}
        )
    if scope.hosted and scope.user_scitex_dir is None:
        return JsonResponse(
            {"ok": False, "log": "Your Scholar library is not available right now."}
        )
    ok, log = _scholar_cli.enrich_bib(
        BIB_FILE,
        scope.project or "default",
        cwd=project.project_dir,
        scitex_dir=scope.user_scitex_dir,
        hosted=scope.hosted,
    )
    secrets = [project.project_dir, scope.user_scitex_dir, scope.library_root]
    return JsonResponse({"ok": ok, "log": scrub_paths(log, secrets)})


def handle_scholar_add_to_manuscript(request, project):
    """Ensure ``paper_id`` has an entry in bibliography.bib; return its key.

    Idempotent per paper: when any project ``*.bib`` already holds an entry
    with the paper's DOI, that entry's key is returned and nothing is written.
    """
    try:
        body = json.loads(request.body.decode() or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON"}, status=400)
    paper_id = body.get("paper_id")
    if not paper_id:
        return JsonResponse({"error": "paper_id required"}, status=400)

    root = resolve_scholar_scope(request, project).library_root
    if root is None:
        return JsonResponse({"error": "No Scholar library available"}, status=400)

    md = _scholar.metadata_for_paper_id(root, paper_id)
    if md is None:
        return JsonResponse({"error": "Unknown paper"}, status=404)

    bib_dir = project.project_dir / BIB_DIR
    doi = ((md.get("metadata", {}) or {}).get("id", {}) or {}).get("doi")
    existing_key = key_for_doi(bib_dir, doi) if doi else None
    if existing_key:
        return JsonResponse({"ok": True, "citation_key": existing_key, "added": False})

    bib_dir.mkdir(parents=True, exist_ok=True)
    bib_file = project.project_dir / BIB_FILE
    existing = bib_file.read_text(encoding="utf-8") if bib_file.exists() else ""
    all_bib = existing + "".join(
        p.read_text(encoding="utf-8")
        for p in sorted(bib_dir.glob("*.bib"))
        if p.name != BIB_FILE.name
    )
    citation_key = _unique_key(all_bib, derive_citation_key(md))
    entry = format_bib_entry(citation_key, md)

    with open(bib_file, "a", encoding="utf-8") as f:
        if existing and not existing.endswith("\n"):
            f.write("\n")
        f.write(entry + "\n")

    return JsonResponse({"ok": True, "citation_key": citation_key, "added": True})


_ENTRY_RE = re.compile(r"@\w+\s*\{\s*([^,\s]+)\s*,", re.IGNORECASE)
_DOI_RE = re.compile(r"\bdoi\s*=\s*[{\"]\s*([^}\"]+?)\s*[}\"]", re.IGNORECASE)


def key_for_doi(bib_dir: Path, doi: str) -> str | None:
    """Citation key of the first entry in ``bib_dir/*.bib`` carrying ``doi``."""
    want = _normalize_doi(doi)
    if not want or not bib_dir.is_dir():
        return None
    for bib_file in sorted(bib_dir.glob("*.bib")):
        text = bib_file.read_text(encoding="utf-8", errors="replace")
        heads = list(_ENTRY_RE.finditer(text))
        for i, head in enumerate(heads):
            end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
            m = _DOI_RE.search(text, head.end(), end)
            if m and _normalize_doi(m.group(1)) == want:
                return head.group(1)
    return None


def _normalize_doi(doi: str | None) -> str:
    doi = (doi or "").strip().lower()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if doi.startswith(prefix):
            doi = doi[len(prefix) :]
    return doi


def derive_citation_key(md: dict) -> str:
    """``<FirstAuthorLastName><Year>`` (ASCII letters only), e.g. ``Hill1910``."""
    m = md.get("metadata", {}) or {}
    basic = m.get("basic", {}) or {}
    authors = basic.get("authors") or []
    first = authors[0] if authors else "Unknown"
    if isinstance(first, dict):
        first = first.get("name") or "Unknown"
    first = str(first or "Unknown")
    # "Last, First" and "First Last" both name the family name.
    last = first.split(",")[0] if "," in first else (first.split() or ["Unknown"])[-1]
    last = re.sub(r"[^A-Za-z]", "", last) or "Unknown"
    year = re.sub(r"[^0-9]", "", str(basic.get("year") or "")) or "nd"
    return f"{last}{year}"


def _unique_key(existing_bib: str, key: str) -> str:
    taken = {m.group(1) for m in _ENTRY_RE.finditer(existing_bib)}
    if key not in taken:
        return key
    for suffix in "abcdefghijklmnopqrstuvwxyz":
        if f"{key}{suffix}" not in taken:
            return f"{key}{suffix}"
    n = 2
    while f"{key}_{n}" in taken:
        n += 1
    return f"{key}_{n}"


_BARE_SPECIAL = re.compile(r"(?<!\\)([&%#])")


def _tex_value(value: object) -> str:
    """Make a metadata string safe inside ``{...}``: escape bare & % # and
    drop unbalanced braces (they would end the field early)."""
    text = _BARE_SPECIAL.sub(r"\\\1", str(value))
    depth = 0
    out = []
    for ch in text:
        if ch == "{":
            depth += 1
        elif ch == "}":
            if depth == 0:
                continue
            depth -= 1
        out.append(ch)
    result = "".join(out)
    return result + "}" * depth


def format_bib_entry(key: str, md: dict) -> str:
    m = md.get("metadata", {}) or {}
    basic = m.get("basic", {}) or {}
    id_ = m.get("id", {}) or {}
    pub = m.get("publication", {}) or {}
    fields = []
    if basic.get("title"):
        fields.append(f"  title   = {{{_tex_value(basic['title'])}}}")
    authors = [
        (a.get("name") if isinstance(a, dict) else a)
        for a in basic.get("authors") or []
    ]
    authors = [str(a) for a in authors if a]
    if authors:
        fields.append(f"  author  = {{{_tex_value(' and '.join(authors))}}}")
    if basic.get("year") is not None:
        fields.append(f"  year    = {{{_tex_value(basic['year'])}}}")
    if pub.get("journal"):
        fields.append(f"  journal = {{{_tex_value(pub['journal'])}}}")
    if id_.get("doi"):
        fields.append(
            f"  doi     = {{{str(id_['doi']).replace('{', '').replace('}', '')}}}"
        )
    body = ",\n".join(fields)
    return f"@article{{{key},\n{body}\n}}"


_ABS_PATH_RE = re.compile(r"(?<![\w.~-])/(?:[\w.@+-]+/)+[\w.@+-]*")


def scrub_paths(text: str, known: list) -> str:
    """Remove server filesystem paths from a message shown to a user.

    Known roots (workspace, user dirs) become relative; any other absolute
    path is reduced to its final component.
    """
    for root in known:
        if root:
            text = text.replace(str(root).rstrip("/") + "/", "").replace(str(root), ".")
    return _ABS_PATH_RE.sub(lambda m: m.group(0).rstrip("/").rsplit("/", 1)[-1], text)
