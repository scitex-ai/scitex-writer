#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: ./scripts/python/_bib_dedup.py
"""Matching and merging BibTeX entries (used by merge_bibliographies.py).

An entry may be the same as another by cite key (compared as BibTeX does,
ignoring case), DOI, or normalized title and year; _bib_same_paper.py then says
whether it is. Duplicates are merged with real-beats-stub precedence; see
merge_bibliographies.py for the rationale. One key for two papers raises
:class:`KeyConflict`.
"""

import re
import sys
from pathlib import Path
from typing import Iterable, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
# The SSoT for "what is a scholar stub" (check_citations.py gates on it).
from _bib_same_paper import (  # noqa: E402
    described,
    doi_id,
    is_preprint,
    one_work,
    same_paper,
)
from check_citations import STUB_JOURNAL_MARKERS, STUB_NOTE_MARKERS  # noqa: E402


class KeyConflict(ValueError):
    """A cite key stands for two different papers; the text names both."""


def normalize_title(title: str) -> str:
    """Normalize title for comparison (lowercase, no punctuation)."""
    if not title:
        return ""
    # Remove LaTeX commands
    title = re.sub(r"\\[a-zA-Z]+\{([^}]*)\}", r"\1", title)
    # Remove special characters and extra whitespace
    title = re.sub(r"[^\w\s]", "", title.lower())
    title = re.sub(r"\s+", " ", title).strip()
    return title


def get_doi(entry: dict) -> str:
    """Extract DOI from entry."""
    doi = entry.get("doi", "").strip()
    if doi:
        # Normalize DOI (remove URL prefix if present)
        doi = re.sub(r"https?://doi.org/", "", doi, flags=re.IGNORECASE)
        doi = re.sub(r"https?://dx.doi.org/", "", doi, flags=re.IGNORECASE)
    return doi


def is_stub(entry: dict) -> bool:
    """True when the entry carries one of scholar's auto-generated stub stamps."""
    note = str(entry.get("note", "")).lower()
    journal = str(entry.get("journal", "")).lower()
    return any(marker in note for marker in STUB_NOTE_MARKERS) or any(
        marker in journal for marker in STUB_JOURNAL_MARKERS
    )


def strip_stub_stamps(entry: dict) -> dict:
    """Drop the fields whose VALUE is a stub stamp (they are placeholders).

    Used when gap-filling a real entry from a stub: the stub may contribute a
    field the real entry lacks, but never its own "this is unresolved" stamps --
    copying those onto a resolved reference would make check_citations.py report
    the real entry as a stub.
    """
    cleaned = {}
    for key, value in entry.items():
        lowered = str(value).lower()
        if key == "note" and any(m in lowered for m in STUB_NOTE_MARKERS):
            continue
        if key == "journal" and any(m in lowered for m in STUB_JOURNAL_MARKERS):
            continue
        cleaned[key] = value
    return cleaned


# Fields that identify an entry rather than describe the work: a duplicate
# never overwrites them (the key changes only by the cited-spelling rule).
IDENTITY_FIELDS = ("ID",)


def merge_entries(existing: dict, duplicate: dict, gap_fill_only: bool = False) -> dict:
    """Merge metadata from duplicate entries, preferring more complete info.

    ``gap_fill_only`` restricts ``duplicate`` to fields ``existing`` does not
    have. It is what makes a real entry immune to a stub's placeholder values:
    without it the "longer value wins" rule below lets a stub's long
    "Pending ..." journal overwrite a real journal name.
    """
    merged = existing.copy()

    # Prefer entries with more fields
    for key, value in duplicate.items():
        if key in IDENTITY_FIELDS and merged.get(key):
            # The cite key names the entry; it is not metadata. Letting the
            # longer key win renamed a stored entry behind the cite-key index,
            # so a merge of a merge differed (the output never settled).
            continue
        if key not in merged or not merged[key]:
            merged[key] = value
        elif gap_fill_only:
            continue
        elif value and len(str(value)) > len(str(merged[key])):
            # Prefer longer/more detailed field
            merged[key] = value

    return merged


def merge_duplicate_pair(existing: dict, duplicate: dict) -> dict:
    """Merge two entries that share an identity, applying real-beats-stub.

    Exactly one stub -> the REAL entry is the base and the stub only gap-fills
    (never overwrites, never donates its stamps). Otherwise (real+real or
    stub+stub) the normal completeness merge applies, so a stub+stub merge stays
    stamped and the citation gate still sees it.
    """
    existing_is_stub = is_stub(existing)
    duplicate_is_stub = is_stub(duplicate)

    if existing_is_stub and not duplicate_is_stub:
        return merge_entries(duplicate, strip_stub_stamps(existing), gap_fill_only=True)
    if duplicate_is_stub and not existing_is_stub:
        return merge_entries(existing, strip_stub_stamps(duplicate), gap_fill_only=True)
    return merge_entries(existing, duplicate)


def _to_print(versions: List[tuple]) -> int:
    """Which version of one work is printed: the first that is no preprint."""
    for number, (entry, _) in enumerate(versions):
        if not is_preprint(entry):
            return number
    return 0


def deduplicate_entries(
    entries: List[dict],
    cited: Optional[Iterable[str]] = None,
    sources: Optional[List[str]] = None,
) -> tuple[List[dict], dict]:
    """
    Deduplicate BibTeX entries by cite key, DOI, and title.

    Cite keys are compared the way BibTeX compares them: ignoring case
    (``Smith2020`` and ``smith2020`` are one key to BibTeX, which reports the
    second as a "Repeated entry" and drops it). When two spellings of one key
    meet, the spelling the manuscript cites (``cited``) is kept.

    The same work (DOI, or title and year) under a DIFFERENT key keeps that
    key too, with the merged metadata: dropping it would leave a citation of
    it undefined and the reference missing from the PDF.

    Entries that say they are different papers (see _bib_same_paper.py) are
    never merged. Under one key they raise :class:`KeyConflict`, which names
    both and their files (``sources``, one name per entry). A preprint and its
    journal version under one key are one work with two DOIs: nothing is merged,
    the journal version is returned, and ``stats["one_work"]`` tells of it.

    Returns:
        (unique_entries, stats)
    """
    cited_keys = {str(k).strip() for k in (cited or ())}
    unique = []
    id_index = {}  # cite key, lower-cased (BibTeX identity) -> index in unique
    doi_index = {}  # DOI -> indexes in unique list
    title_index = {}  # (normalized_title, year) -> indexes in unique list
    origin = []  # index in unique -> (the entry as written, its file)
    conflicts = []
    versions = {}  # index in unique -> [(entry, its file)] with another DOI
    duplicates_found = 0
    duplicates_merged = 0
    keys_kept = 0  # same work under another cite key, kept

    for number, entry in enumerate(entries):
        source = sources[number] if sources else ""
        doi = doi_id(entry)
        title = entry.get("title", "")
        year = entry.get("year", "")
        title_norm = normalize_title(title)
        cite_key = str(entry.get("ID", "")).strip()
        key_id = cite_key.lower()

        merge_with_idx = None
        same_key = False

        # Check by cite key (entry ID) FIRST. A repeated cite key is exactly
        # what makes bibtex emit "repeated entry" / "I'm skipping whatever
        # remains of this entry" and drop a whole reference -- so it must never
        # reach the merged output, regardless of DOI/title. Common with
        # auto-generated stub entries duplicated across input .bib files.
        if cite_key and key_id in id_index:
            merge_with_idx = id_index[key_id]
            same_key = True
            stored = unique[merge_with_idx]
            if not same_paper(stored, entry, True, is_stub(stored) or is_stub(entry)):
                others = versions.get(merge_with_idx, [])
                known = [n for n, (e, _) in enumerate(others) if doi_id(e) == doi]
                alike, missing = one_work(stored, entry)
                if is_stub(stored) or is_stub(entry):
                    alike, missing = False, ""
                if alike and known:
                    other, other_file = others[known[0]]
                    merged = merge_duplicate_pair(other, entry)
                    others[known[0]] = ({**merged, "ID": other["ID"]}, other_file)
                    continue
                if alike:
                    versions.setdefault(merge_with_idx, []).append((entry, source))
                    continue
                first, first_file = origin[merge_with_idx]
                conflicts.append(
                    f'the key "{cite_key}" stands for two different papers:\n'
                    f"    {described(first, first_file)}\n"
                    f"    {described(entry, source)}"
                )
                if missing:
                    conflicts[-1] += (
                        f"\n    They may be one paper, but one of them has no {missing}: "
                        "add what is missing."
                    )
                continue
        # Check by DOI (most reliable content match), then by title + year
        else:
            alike = doi_index.get(doi, []) if doi else []
            if title_norm and year:
                alike = alike + title_index.get((title_norm, year), [])
            for idx in alike:
                stub = is_stub(unique[idx]) or is_stub(entry)
                if same_paper(unique[idx], entry, False, stub):
                    merge_with_idx = idx
                    break

        if merge_with_idx is None:
            # New unique entry, indexed by position
            new_idx = len(unique)
            unique.append(entry)
            origin.append((entry, source))
            if cite_key:
                id_index[key_id] = new_idx
            if doi:
                doi_index.setdefault(doi, []).append(new_idx)
            if title_norm and year:
                title_index.setdefault((title_norm, year), []).append(new_idx)
            continue

        duplicates_found += 1
        duplicates_merged += 1
        # Merge metadata with existing entry (real beats stub). The stored
        # entry keeps its key whichever side was the merge base, so the key
        # in id_index always names the entry it points to.
        stored_key = unique[merge_with_idx].get("ID")
        merged = merge_duplicate_pair(unique[merge_with_idx], entry)
        if stored_key:
            merged["ID"] = stored_key
        if doi and not doi_id(origin[merge_with_idx][0]):
            origin[merge_with_idx] = (entry, source)  # the file that has the DOI
        merged_key = str(merged.get("ID", "")).strip()
        unique[merge_with_idx] = merged

        if same_key:
            # One key in two spellings: keep the one the manuscript cites.
            if cite_key in cited_keys and merged_key not in cited_keys:
                merged["ID"] = cite_key
        elif cite_key and cite_key.lower() != merged_key.lower():
            # The same work under ANOTHER key: keep that key as well.
            alias = dict(merged)
            alias["ID"] = cite_key
            id_index[key_id] = len(unique)
            unique.append(alias)
            origin.append((entry, source))
            keys_kept += 1

    if conflicts:
        raise KeyConflict("\n".join(conflicts))

    one_works = []
    for idx, others in versions.items():
        found = [(unique[idx], origin[idx][1]), *others]
        printed = _to_print(found)
        unique[idx] = {**found[printed][0], "ID": unique[idx]["ID"]}
        one_works.append(
            {
                "key": unique[idx]["ID"],
                "versions": [(entry.get("doi", ""), file) for entry, file in found],
                "printed": printed,
            }
        )

    stats = {
        "total_input": len(entries),
        "unique_output": len(unique),
        "duplicates_found": duplicates_found,
        "duplicates_merged": duplicates_merged,
        "cite_keys_kept": keys_kept,
        "one_work": one_works,
    }

    return unique, stats


# EOF
