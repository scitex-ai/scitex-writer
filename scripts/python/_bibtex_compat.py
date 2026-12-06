#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_bibtex_compat.py
# Purpose: Read and write BibTeX with EITHER bibtexparser 1.x or 2.x.
#
#          bibtexparser 2.0 is an incompatible rewrite: `loads`, `load`,
#          `dump`, `bibdatabase` and `bwriter` are gone (replaced by
#          `parse_string` / `Library`). The compile scripts imported the 1.x
#          modules at top level and reported ANY ImportError as "bibtexparser
#          not installed" -- so on a host with 2.x the Bibliography Merge step
#          printed a false diagnosis, exited 1, and the manuscript compiled
#          against an empty bib (dog-food, 2026-12-06).
#
#          Entries are exchanged as 1.x-style dicts -- {"ENTRYTYPE", "ID",
#          <lowercase field>: <str>} -- which is what every caller already
#          used. Writing is done here, in one format, on both versions.

import bibtexparser

#: The installed major version (1 or 2).
MAJOR = int(str(getattr(bibtexparser, "__version__", "1")).split(".")[0] or 1)


class BibParseError(ValueError):
    """The text holds BibTeX blocks the parser could not read."""


def parse_entries(text):
    """Parse BibTeX ``text`` into a list of 1.x-style entry dicts.

    Raises :class:`BibParseError` when bibtexparser 2.x reports failed blocks
    (1.x has no such report; it raises on malformed input itself).
    """
    if MAJOR < 2:
        from bibtexparser.bparser import BibTexParser

        parser = BibTexParser(common_strings=True, ignore_nonstandard_types=False)
        return bibtexparser.loads(text, parser=parser).entries
    library = bibtexparser.parse_string(text)
    entries = [_entry_dict(entry) for entry in library.entries]
    failed = []
    for block in getattr(library, "failed_blocks", []) or []:
        # A repeated cite key is a "failed" block in 2.x, but 1.x returned both
        # entries -- and de-duplicating them is the merge's whole job.
        if type(block).__name__ == "DuplicateBlockKeyBlock" and getattr(
            block, "ignore_error_block", None
        ):
            entries.append(_entry_dict(block.ignore_error_block, unwrap=True))
        else:
            failed.append(block)
    if failed:
        first = getattr(failed[0], "raw", "") or ""
        raise BibParseError(
            f"{len(failed)} unparseable BibTeX block(s); first: {first[:120]!r}"
        )
    return entries


def _unwrap(value):
    """Drop one enclosing ``{...}`` / ``"..."`` (2.x leaves it on error blocks)."""
    if len(value) >= 2 and (value[0], value[-1]) in (("{", "}"), ('"', '"')):
        return value[1:-1]
    return value


def _entry_dict(entry, unwrap=False):
    """A 2.x ``Entry`` as a 1.x-style dict."""
    fields = {
        field.key.lower(): (_unwrap(str(field.value)) if unwrap else str(field.value))
        for field in entry.fields
    }
    return {"ENTRYTYPE": entry.entry_type.lower(), "ID": entry.key, **fields}


def format_entries(entries, indent="  "):
    """Render 1.x-style entry dicts as BibTeX, sorted by key, fields sorted.

    One renderer for both bibtexparser versions, so the merged bib a project
    gets does not depend on which version a host happens to have installed.
    """
    blocks = []
    for entry in sorted(entries, key=lambda e: e.get("ID", "")):
        fields = sorted(k for k in entry if k not in ("ENTRYTYPE", "ID"))
        body = ",\n".join(f"{indent}{k} = {{{entry[k]}}}" for k in fields)
        head = f"@{entry.get('ENTRYTYPE', 'misc')}{{{entry['ID']}"
        blocks.append(f"{head},\n{body}\n}}\n" if body else f"{head},\n}}\n")
    return "\n".join(blocks)


__all__ = ["MAJOR", "BibParseError", "format_entries", "parse_entries"]

# EOF
