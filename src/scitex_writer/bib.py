#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Timestamp: 2026-01-27
# File: src/scitex_writer/bib.py

"""Bibliography management functions.

Usage::

    import scitex_writer as sw

    # List bib files
    result = sw.bib.list_files("./my-paper")

    # List entries
    result = sw.bib.list_entries("./my-paper")

    # Add an entry
    sw.bib.add("./my-paper", "@article{Smith2024, ...}")

    # Merge all bib files
    sw.bib.merge("./my-paper")
"""

import re as _re
from typing import Optional as _Optional

from ._mcp.utils import resolve_project_path as _resolve_project_path
from ._utils._saving import refused as _refused
from ._utils._workspace_files import WorkspaceFiles as _WorkspaceFiles

try:
    from scitex_dev.decorators import supports_return_as as _supports_return_as
except ImportError:

    def _supports_return_as(fn):
        return fn


@_supports_return_as
def list_files(project_dir: str) -> dict:
    """List all bibliography files in the project.

    Args:
        project_dir: Path to scitex-writer project.

    Returns:
        Dict with bibfiles list and count.
    """
    try:
        project_path = _resolve_project_path(project_dir)
        bib_dir = project_path / "00_shared" / "bib_files"

        if not bib_dir.exists():
            return {"success": True, "bibfiles": [], "count": 0}

        bibfiles = []
        for bib_file in sorted(bib_dir.glob("*.bib")):
            content = bib_file.read_text(encoding="utf-8")
            entry_count = content.count("@")
            bibfiles.append(
                {
                    "name": bib_file.name,
                    "path": str(bib_file),
                    "entry_count": entry_count,
                    "is_merged": bib_file.name == "bibliography.bib",
                }
            )

        return {"success": True, "bibfiles": bibfiles, "count": len(bibfiles)}
    except Exception as e:
        return {"success": False, "error": str(e)}


@_supports_return_as
def list_entries(project_dir: str, bibfile: _Optional[str] = None) -> dict:
    """List all BibTeX entries in the project or specific file.

    Args:
        project_dir: Path to scitex-writer project.
        bibfile: Specific bib file name (optional).

    Returns:
        Dict with entries list and count.
    """
    try:
        project_path = _resolve_project_path(project_dir)
        bib_dir = project_path / "00_shared" / "bib_files"

        if not bib_dir.exists():
            return {"success": True, "entries": [], "count": 0}

        entries = []
        files_to_scan = [bib_dir / bibfile] if bibfile else list(bib_dir.glob("*.bib"))

        for bib_file in files_to_scan:
            if not bib_file.exists():
                continue
            content = bib_file.read_text(encoding="utf-8")
            pattern = r"@(\w+)\{([^,\s]+)"
            for match in _re.finditer(pattern, content):
                entry_type, citation_key = match.groups()
                entries.append(
                    {
                        "citation_key": citation_key,
                        "entry_type": entry_type,
                        "bibfile": bib_file.name,
                    }
                )

        return {"success": True, "entries": entries, "count": len(entries)}
    except Exception as e:
        return {"success": False, "error": str(e)}


@_supports_return_as
def get(project_dir: str, citation_key: str) -> dict:
    """Get a specific BibTeX entry by citation key.

    Args:
        project_dir: Path to scitex-writer project.
        citation_key: The citation key to find.

    Returns:
        Dict with entry content and bibfile path.
    """
    try:
        project_path = _resolve_project_path(project_dir)
        bib_dir = project_path / "00_shared" / "bib_files"

        if not bib_dir.exists():
            return {"success": False, "error": "No bib_files directory found"}

        for bib_file in bib_dir.glob("*.bib"):
            content = bib_file.read_text(encoding="utf-8")
            pattern = rf"(@\w+\{{{_re.escape(citation_key)}\s*,.*?(?=\n@|\Z))"
            match = _re.search(pattern, content, _re.DOTALL)
            if match:
                return {
                    "success": True,
                    "citation_key": citation_key,
                    "bibfile": str(bib_file),
                    "entry": match.group(1).strip(),
                }

        return {"success": False, "error": f"Citation key not found: {citation_key}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


@_supports_return_as
def add(
    project_dir: str,
    bibtex_entry: str,
    bibfile: str = "custom.bib",
    deduplicate: bool = True,
) -> dict:
    """Add a BibTeX entry to a bibliography file.

    Several programs may add at the same moment: looking for the key and
    adding the entry are one step, and no other entry is lost.

    Args:
        project_dir: Path to scitex-writer project.
        bibtex_entry: The BibTeX entry to add.
        bibfile: Target bib file name (default: custom.bib).
        deduplicate: Check for existing entry with same key.

    Returns:
        Dict with bibfile path and citation_key.
    """
    try:
        project_path = _resolve_project_path(project_dir)
        bib_path = project_path / "00_shared" / "bib_files" / bibfile

        key_match = _KEY.search(bibtex_entry)
        if not key_match:
            return {"success": False, "error": "Could not parse citation key"}
        citation_key = key_match.group(1)
        entry = bibtex_entry.strip().encode("utf-8") + b"\n"

        def with_entry(old: _Optional[bytes]) -> bytes:
            if deduplicate:
                existing = get(project_dir, citation_key)
                if existing.get("success"):
                    raise _Duplicate(existing["bibfile"])
            if old is None:
                return entry
            return old + (b"" if old.endswith(b"\n") else b"\n") + b"\n" + entry

        _WorkspaceFiles(project_path).change(bib_path, with_entry)
        return {
            "success": True,
            "bibfile": str(bib_path),
            "citation_key": citation_key,
            "message": f"Entry '{citation_key}' added to {bibfile}",
        }
    except _Duplicate as duplicate:
        return {
            "success": False,
            "error": f"Duplicate citation key: {citation_key}",
            "existing_file": str(duplicate),
        }
    except Exception as e:
        return _refused(e)


@_supports_return_as
def remove(project_dir: str, citation_key: str) -> dict:
    """Remove a BibTeX entry by citation key.

    Args:
        project_dir: Path to scitex-writer project.
        citation_key: The citation key to remove.

    Returns:
        Dict with removed_from path.
    """
    try:
        project_path = _resolve_project_path(project_dir)
        bib_dir = project_path / "00_shared" / "bib_files"

        if not bib_dir.exists():
            return {"success": False, "error": "No bib_files directory found"}

        def without_entry(old: _Optional[bytes]) -> bytes:
            content = _text(old)
            start, end = _span(content, citation_key)
            before, after = content[:start].rstrip(" \t"), content[end:]
            if before.endswith("\n") or not before:
                after = _re.sub(r"\A[ \t]*\n", "", after)  # the line it stood on
            if before.endswith("\n\n") or not before:
                after = after.removeprefix("\n")
            return (before + after).encode("utf-8")

        files = _WorkspaceFiles(project_path)
        for bib_file in sorted(bib_dir.glob("*.bib")):
            try:
                # First without writing: only the file with the entry has to be free.
                without_entry(files.read_bytes(bib_file))
                files.change(bib_file, without_entry)
            except (_NotThere, FileNotFoundError):
                continue
            return {
                "success": True,
                "citation_key": citation_key,
                "removed_from": str(bib_file),
            }

        return {"success": False, "error": f"Citation key not found: {citation_key}"}
    except Exception as e:
        return _refused(e)


@_supports_return_as
def merge(
    project_dir: str,
    output_file: str = "bibliography.bib",
    deduplicate: bool = True,
) -> dict:
    """Merge all .bib files into one, with optional deduplication.

    The output file is the author's: what it holds stays as it is, comments
    too, and new entries are added at its end. An entry that says something
    else in another file is not taken over; ``differs`` names its key.

    Args:
        project_dir: Path to scitex-writer project.
        output_file: Output filename (default: bibliography.bib).
        deduplicate: Skip duplicate citation keys.

    Returns:
        Dict with entry_count, duplicates_skipped, duplicates (the first ten),
        kept_from_output (entries that were only in the output file) and differs
        (``{"key", "file"}`` of entries that are not the same in the output file).
    """
    try:
        project_path = _resolve_project_path(project_dir)
        bib_dir = project_path / "00_shared" / "bib_files"

        if not bib_dir.exists():
            return {"success": False, "error": "No bib_files directory found"}

        output_path = bib_dir / output_file
        merged_entries = []
        duplicates = []
        kept = []
        differs = []

        def merged(old: _Optional[bytes]) -> bytes:
            seen_keys = set()
            there: dict = {}
            for citation_key, entry in _entries(old):
                there.setdefault(citation_key, []).append(_core(entry, citation_key))
            new = []
            for bib_file in sorted(bib_dir.glob("*.bib")):
                if bib_file.name == output_file:
                    continue
                for citation_key, entry in _entries(bib_file.read_bytes()):
                    if deduplicate and citation_key in seen_keys:
                        duplicates.append({"key": citation_key, "file": bib_file.name})
                        continue
                    seen_keys.add(citation_key)
                    merged_entries.append(entry)
                    core = _core(entry, citation_key)
                    if core in there.get(citation_key, ()):
                        continue
                    if citation_key in there and deduplicate:
                        differs.append({"key": citation_key, "file": bib_file.name})
                        continue
                    new.append(entry)
            for citation_key in there:
                if citation_key not in seen_keys:
                    kept.append(citation_key)
                    merged_entries.append(citation_key)
            if old is not None and not new:
                return old
            text = _text(old).rstrip()
            return ("\n\n".join([text, *new] if text else new) + "\n").encode("utf-8")

        _WorkspaceFiles(project_path).change(output_path, merged)
        message = {}
        if differs:
            named = ", ".join(f"{d['key']} ({d['file']})" for d in differs)
            message["message"] = (
                f"Not the same in {output_file}, which was kept: {named}. "
                f"Correct the wrong one by hand."
            )
        return {
            "success": True,
            "output_file": str(output_path),
            "entry_count": len(merged_entries),
            "duplicates_skipped": len(duplicates),
            "duplicates": duplicates[:10],
            "kept_from_output": len(kept),
            "differs": differs,
            **message,
        }
    except Exception as e:
        return _refused(e)


class _Duplicate(Exception):
    """The key has an entry already, in the file this names."""


class _NotThere(Exception):
    """This file has no such entry."""


#: One entry: from its "@type{" to the next one that starts a line.
_ENTRY = _re.compile(r"@\w+\{.*?(?=\n\s*@\w+\{|\Z)", _re.DOTALL)
_KEY = _re.compile(r"@\w+\{([^,\s]+)")


def _text(data: _Optional[bytes]) -> str:
    return (data or b"").decode("utf-8").replace("\r\n", "\n")


def _span(content: str, citation_key: str) -> tuple:
    """Where the entry stands, from its "@" to the brace that closes it."""
    key = _re.escape(citation_key)
    match = _re.search(rf"@\w+\s*\{{\s*{key}\s*,", content)
    if not match:
        raise _NotThere
    depth = 0
    for at in range(content.index("{", match.start()), len(content)):
        depth += {"{": 1, "}": -1}.get(content[at], 0)
        if depth == 0:
            return match.start(), at + 1
    raise ValueError(
        f"The entry {citation_key} has no closing brace. Nothing was removed; "
        f"correct the braces first."
    )


def _core(entry: str, citation_key: str) -> str:
    """The entry without what follows it and without its spacing, to compare."""
    try:
        start, end = _span(entry, citation_key)
    except (_NotThere, ValueError):
        start, end = 0, len(entry)
    return " ".join(entry[start:end].split())


def _entries(data: _Optional[bytes]):
    """``(citation key, entry)`` of each entry of a .bib file."""
    for match in _ENTRY.finditer(_text(data)):
        entry = match.group(0).strip()
        key_match = _KEY.search(entry)
        if key_match:
            yield key_match.group(1), entry


__all__ = ["list_files", "list_entries", "get", "add", "remove", "merge"]

# EOF
