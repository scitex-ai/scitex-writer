#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bibliography browsing handlers."""

from __future__ import annotations

import re

from django.http import JsonResponse

from scitex_writer._ports import scholar as _scholar
from scitex_writer._utils._bib_fields import authors, fields_of, plain


#: The project bibliography, relative to the workspace.
BIB_DIR = "00_shared/bib_files"


def bib_texts(files):
    """``(file name, path, text)`` of every .bib file a compile reads.

    Those of the bibliography folder, and those the author put in the
    project's main folder.
    """
    from scitex_writer._ports.project_figures import project_root_of

    seen = set()  # a link in the bibliography folder may lead to the other one
    for folder in (BIB_DIR, project_root_of(files.workspace)):
        for name, text in files.texts(folder, "*.bib", errors="replace"):
            real = (files.workspace / folder / name).resolve()
            if real in seen:
                continue
            seen.add(real)
            yield name, f"{BIB_DIR}/{name}" if folder == BIB_DIR else name, text


def handle_bib_files(request, project):
    files = []
    for name, path, content in bib_texts(project.files):
        files.append(
            {
                "name": name,
                "path": path,
                "entry_count": content.count("@"),
                "is_merged": path == f"{BIB_DIR}/bibliography.bib",
            }
        )
    return JsonResponse({"files": files, "count": len(files)})


_ENTRY_HEAD_RE = re.compile(r"@(\w+)\{([^,\s]+)", re.IGNORECASE)
#: Blocks that are no reference.
_NO_ENTRY = {"string", "comment", "preamble"}


def handle_bib_entries(request, project):
    """Bibliography entries plus the project's not-yet-cited Scholar papers.

    ``entries``: every entry of the project's .bib files (what compile
    resolves), each key once. ``scholar_entries``: papers saved to this project's Scholar
    collection that no bib entry covers yet (matched by DOI, else title);
    citing one writes its entry first (``api/scholar/add-to-manuscript``).
    """
    from ..scholar_scope import resolve_scholar_scope

    scope = resolve_scholar_scope(request, project)
    library_root = scope.library_root

    entries = []
    seen = set()
    for bib_name, _path, content in bib_texts(project.files):
        for block in _iter_bib_blocks(content):
            head = _ENTRY_HEAD_RE.search(block)
            if not head:
                continue
            entry_type, citation_key = head.groups()
            if entry_type.lower() in _NO_ENTRY:
                continue
            if citation_key in seen:  # the compile merged it from another file
                continue
            seen.add(citation_key)
            said = fields_of(block)
            venue = said.get("journal") or said.get("booktitle") or ""
            entry = {
                "citation_key": citation_key,
                "entry_type": entry_type,
                "bibfile": bib_name,
                "doi": plain(said.get("doi", "")) or None,
                "title": plain(said.get("title", "")) or None,
                "authors": authors(said.get("author", "")),
                "year": plain(said.get("year", "") or said.get("date", "")[:4]),
                "venue": plain(venue),
            }
            if library_root is not None and entry["doi"]:
                md = _scholar.metadata_for_doi(library_root, entry["doi"])
                if md is not None:
                    entry["scholar"] = _compact_scholar(md)
            entries.append(entry)

    scholar_entries = _uncited_collection_papers(scope, entries)
    return JsonResponse(
        {
            "entries": entries,
            "count": len(entries),
            "scholar_entries": scholar_entries,
        }
    )


def _uncited_collection_papers(scope, entries: list[dict]) -> list[dict]:
    if scope.library_root is None:
        return []
    have_dois = {(e.get("doi") or "").strip().lower() for e in entries} - {""}
    have_titles = {_norm_title(e.get("title")) for e in entries} - {""}
    out = []
    for paper_id in scope.project_paper_ids():
        md = _scholar.metadata_for_paper_id(scope.library_root, paper_id)
        if md is None:
            continue
        card = _scholar.library_card(md)
        doi = (card.get("doi") or "").strip().lower()
        if (doi and doi in have_dois) or _norm_title(card.get("title")) in have_titles:
            continue
        out.append(card)
    return out


def _norm_title(title) -> str:
    return re.sub(r"[^a-z0-9]", "", str(title or "").lower())


def _iter_bib_blocks(content: str):
    """Yield each `@type{...}` block so field extraction stays scoped."""
    starts = [m.start() for m in re.finditer(r"@\w+\{", content)]
    starts.append(len(content))
    for i in range(len(starts) - 1):
        yield content[starts[i] : starts[i + 1]]


def _compact_scholar(md: dict) -> dict:
    m = md.get("metadata", {}) or {}
    basic = m.get("basic", {}) or {}
    id_ = m.get("id", {}) or {}
    pub = m.get("publication", {}) or {}
    access = m.get("access", {}) or {}
    citation = m.get("citation_count", {}) or {}
    return {
        "paper_id": md.get("_paper_id"),
        "title": basic.get("title"),
        "authors": basic.get("authors"),
        "year": basic.get("year"),
        "abstract": basic.get("abstract"),
        "doi": id_.get("doi"),
        "arxiv_id": id_.get("arxiv_id"),
        "pmid": id_.get("pmid"),
        "journal": pub.get("journal"),
        "short_journal": pub.get("short_journal"),
        "impact_factor": pub.get("impact_factor"),
        "citation_count": citation.get("total"),
        "is_open_access": access.get("is_open_access"),
        "oa_url": access.get("oa_url"),
    }
