#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# Timestamp: "2025-11-09 21:30:00 (ywatanabe)"
# File: ./scripts/python/merge_bibliographies.py
"""
Merge multiple BibTeX files with smart deduplication.

Deduplication strategy:
1. By cite key (a repeated key is what makes bibtex fail -- see below)
2. By DOI (if available)
3. By normalized title + year
4. Merges metadata from duplicates

Entries that say they are different papers (another DOI, other authors) are
never merged. When one cite key stands for two papers the merge stops, names
both and writes nothing: BibTeX would print one of them for both. A preprint and
its journal version under one key are one work: the merge warns, changes neither,
and has the journal version printed (_bib_printed.py).

STUB-VS-REAL PRECEDENCE
-----------------------
scitex-scholar auto-generates STUB entries for citations whose metadata it has
not resolved yet, and writes them to a sidecar (`_stubs_pending_scholar.bib`)
while the real entry may already exist in `bibliography.bib`. The same cite key
then lives in two files, bibtex reports `Repeated entry ... I'm skipping
whatever remains of this entry`, DROPS the reference, and exits non-zero.

So: **a real entry always beats a stub.** When a duplicate pair is one real +
one stub, the REAL entry is the base and the stub may only fill fields the real
entry does not have -- it can never overwrite a real field (the old
"longer value wins" rule would have let the stub's 39-character
`journal = {Pending scitex-scholar metadata lookup}` overwrite a real
`journal = {Nature}`), and its stub STAMPS are never copied onto the real entry
(that would make `check_citations.py` mis-flag a resolved reference as a stub).
Two stubs merge normally and stay stamped, so the citation gate still catches
them. What a stub *is* is defined by scholar's stamps -- imported from
`check_citations.py` so there is ONE definition, not two.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from _bibtex_compat import format_entries, parse_entries
except ImportError as exc:
    # Name the import that failed: "not installed" was printed for ANY
    # ImportError, including bibtexparser 2.x being installed (its 1.x modules
    # are gone), which sent people looking for a missing package.
    print(f"ERROR: cannot import bibtexparser: {exc}")
    print(f"  interpreter: {sys.executable}")
    print("  fix: pip install 'bibtexparser>=1.4' into that interpreter")
    sys.exit(1)


from _bib_dedup import (  # noqa: E402,F401 - re-exported (public API of this script)
    KeyConflict,
    deduplicate_entries,
    get_doi,
    is_stub,
    merge_duplicate_pair,
    merge_entries,
    normalize_title,
    strip_stub_stamps,
)
from _bib_in_place import edited, keep_copy, put  # noqa: E402
from _bib_printed import put_printed, untouched_keys, warning  # noqa: E402
from _project_bibs import project_bib_files  # noqa: E402

#: Counted up when the rules of the merge change: the next compile merges again.
RULES = 2


def calculate_files_hash(bib_files: List[Path]) -> str:
    """
    Calculate MD5 hash of all input .bib files.

    Args:
        bib_files: List of .bib file paths

    Returns:
        Hex digest of combined file hashes
    """
    hasher = hashlib.md5()

    # Sort files for consistent hashing
    for bib_file in sorted(bib_files, key=lambda x: x.name):
        # Include filename in hash
        hasher.update(bib_file.name.encode("utf-8"))

        # Include file content hash
        with open(bib_file, "rb") as f:
            file_hash = hashlib.md5(f.read()).hexdigest()
            hasher.update(file_hash.encode("utf-8"))

    return hasher.hexdigest()


def load_cache(cache_file: Path) -> Optional[dict]:
    """Load cache from file."""
    if not cache_file.exists():
        return None

    try:
        with open(cache_file, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return None


def save_cache(cache_file: Path, data: dict) -> None:
    """Save cache to file."""
    try:
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except IOError as e:
        print(f"WARNING: Could not save cache: {e}")


def is_cache_valid(cache_file: Path, bib_files: List[Path], output_file: Path) -> bool:
    """
    Check if cached merge is still valid.

    Args:
        cache_file: Path to cache file
        bib_files: List of input .bib files
        output_file: Path to output file

    Returns:
        True if cache is valid and merge can be skipped
    """
    # No cache file
    if not cache_file.exists():
        return False

    # No output file
    if not output_file.exists():
        return False

    # Load cache
    cache = load_cache(cache_file)
    if not cache:
        return False

    # Calculate current hash
    current_hash = calculate_files_hash(bib_files)

    # Compare with cached hash
    if cache.get("stats", {}).get("one_work"):
        return False  # its warning is given at every compile
    return cache.get("input_hash") == current_hash and cache.get("rules") == RULES


def input_sort_key(bib_file: Path, output_name: str) -> tuple:
    """Deterministic merge order: output file, then real sources, then stubs.

    Order decides which entry of a duplicate pair is seen FIRST and therefore
    becomes the base. Filesystem glob order is arbitrary, so pin it: the
    author-owned bibliography first, stub sidecars (`_stubs_pending_scholar.bib`)
    last. This is belt-and-braces -- merge_duplicate_pair enforces real-beats-stub
    regardless of order -- but it also makes the OUTPUT byte-stable across runs.
    """
    if bib_file.name == output_name:
        rank = 0
    elif "stub" in bib_file.name.lower():
        rank = 2
    else:
        rank = 1
    return (rank, bib_file.name)


def cited_keys(bib_dir: Path) -> set:
    r"""Keys the project's contents cite (``\cite`` and its variants).

    ``bib_dir`` is ``<project>/00_shared/bib_files``. Empty when the project
    layout or the scanner is not there: the merge then keeps first spellings.
    """
    try:
        from scitex_writer._mcp.handlers._sentence_claims import scan_citations

        project = Path(bib_dir).resolve().parent.parent
        return {c.key for c in scan_citations(project)}
    except Exception:  # noqa: BLE001 - a merge never fails for want of a scan
        return set()


def merge_bibtex_files(
    bib_dir: Path,
    output_file: str = "bibliography.bib",
    verbose: bool = True,
    force: bool = False,
    include_output: bool = False,
) -> bool:
    """
    Merge all .bib files in directory with smart deduplication.

    Args:
        bib_dir: Directory containing .bib files
        output_file: Output filename (saved in bib_dir)
        verbose: Print progress messages
        force: Force merge even if cache is valid
        include_output: Read the output file as an INPUT too, so the merge is
            de-duplicating and additive instead of regenerate-from-scratch.
            The compile path sets this because its output --
            `00_shared/bib_files/bibliography.bib` -- is the consumer-owned file
            the manuscript actually cites (contents/bibliography.bib symlinks to
            it) and is stamped "consumer-owned - safe to edit" in its own header.
            With it OFF, entries that live only in bibliography.bib are silently
            destroyed by a merge with any other .bib, and a duplicate cite key
            INSIDE bibliography.bib is never collapsed at all. Default stays OFF
            so a merge into some other, genuinely derived, output file keeps
            regenerate-from-scratch semantics.

    Returns:
        True if successful
    """
    bib_dir = Path(bib_dir)
    output_file_path = Path(output_file)
    if output_file_path.is_absolute() or str(output_file_path.parent) != ".":
        output_path = output_file_path
    else:
        output_path = bib_dir / output_file
    cache_file = bib_dir / ".bibliography_cache.json"

    # Find all .bib files; the output is an input only when asked (see above).
    bib_files = [
        f for f in bib_dir.glob("*.bib") if include_output or f.name != output_path.name
    ]
    bib_files.sort(key=lambda f: input_sort_key(f, output_path.name))
    # First, so the entry the author wrote is the one a duplicate adds to.
    bib_files = project_bib_files(bib_dir) + bib_files

    if not bib_files:
        if verbose:
            print(f"No .bib files found in {bib_dir}")
        return False

    # Check cache (skip if force=True)
    if not force and is_cache_valid(cache_file, bib_files, output_path):
        if verbose:
            print("✓ Bibliography cache valid (no changes detected)")
            print("  Use --force to rebuild")
        return True

    if verbose:
        print(f"Merging {len(bib_files)} bibliography files...")
        for f in sorted(bib_files):
            print(f"  - {f.name}")

    # Load and parse all files
    all_entries = []
    sources = []
    written = None  # (text, entries) of the output file, when it is an input
    failed = []
    for bib_file in bib_files:
        try:
            text = bib_file.read_text(encoding="utf-8")
            entries = parse_entries(text)
        except Exception as e:
            print(f"ERROR: Failed to parse {bib_file}: {e}")
            failed.append(bib_file)
            continue
        all_entries.extend(entries)
        sources.extend([bib_file.name] * len(entries))
        if bib_file == output_path:
            written = (text, [dict(e) for e in entries])
        if verbose:
            print(f"  Loaded: {len(entries)} entries from {bib_file.name}")

    # A bib that could not be read must not be merged around: with
    # --include-output the output is also an input, so writing now would
    # replace the author's bibliography.bib with whatever DID parse (or with
    # nothing at all), and the compile would go on with undefined citations.
    if failed:
        print(
            f"ERROR: {len(failed)} bibliography file(s) could not be parsed; "
            f"{output_path} was left unchanged."
        )
        return False

    # Deduplicate (keeping the key spellings the manuscript cites)
    try:
        unique_entries, stats = deduplicate_entries(
            all_entries, cited_keys(bib_dir), sources
        )
    except KeyConflict as conflict:
        print(f"ERROR: {conflict}")
        print(
            "  Two papers: give one of them another key, in the .bib file and in "
            "the text.\n"
            "  One paper: make the two entries agree, or delete one of them.\n"
            f"  Until then {output_path} is left unchanged."
        )
        return False

    # The author's own bibliography.bib is edited in place: comments and order
    # stay. Another output is written anew, sorted by citation key.
    # An entry of a work with two DOIs is his to change: it stays as it is.
    untouched = untouched_keys(stats["one_work"], written[1] if written else [])
    new_text = edited(*written, unique_entries, untouched) if written else None
    if new_text is None:
        if written:
            copy = keep_copy(output_path)
            print(
                f"WARNING: {output_path} had to be written anew; comments and order "
                f"are lost in it. Your file as it was: {copy}"
            )
        kept = [e for e in written[1] if e["ID"].lower() in untouched] if written else []
        merged = [e for e in unique_entries if e["ID"].lower() not in untouched]
        new_text = format_entries(merged + kept, indent="  ")
    if written is None or new_text != written[0]:
        put(output_path, new_text)

    # What BibTeX reads instead, when the author's file would print another one.
    put_printed(output_path, new_text, unique_entries, untouched)
    for work in stats["one_work"]:
        print(f"WARNING: {warning(work)}")

    # Save cache
    input_hash = calculate_files_hash(bib_files)
    cache_data = {
        "input_hash": input_hash,
        "rules": RULES,
        "input_files": [f.name for f in sorted(bib_files, key=lambda x: x.name)],
        "output_file": str(output_path),
        "stats": stats,
    }
    save_cache(cache_file, cache_data)

    if verbose:
        print(f"\n✓ Merged bibliography saved: {output_path}")
        print(f"  Input entries: {stats['total_input']}")
        print(f"  Unique entries: {stats['unique_output']}")
        print(f"  Duplicates removed: {stats['duplicates_merged']}")

    return True


def main():
    """Command-line interface."""
    parser = argparse.ArgumentParser(
        description="Merge BibTeX files with smart deduplication"
    )
    parser.add_argument(
        "bib_dir",
        nargs="?",
        default="00_shared/bib_files",
        help="Directory containing .bib files (default: 00_shared/bib_files)",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="bibliography.bib",
        help="Output filename (default: bibliography.bib)",
    )
    parser.add_argument(
        "-q", "--quiet", action="store_true", help="Quiet mode (no output)"
    )
    parser.add_argument(
        "-f", "--force", action="store_true", help="Force merge (ignore cache)"
    )
    parser.add_argument(
        "--include-output",
        action="store_true",
        help=(
            "Merge the output file as an input too (de-duplicating + additive, "
            "never destructive). Use when the output is the consumer-owned "
            "bibliography.bib the manuscript cites."
        ),
    )

    args = parser.parse_args()

    success = merge_bibtex_files(
        bib_dir=Path(args.bib_dir),
        output_file=args.output,
        verbose=not args.quiet,
        force=args.force,
        include_output=args.include_output,
    )

    exit(0 if success else 1)


if __name__ == "__main__":
    main()


# EOF
