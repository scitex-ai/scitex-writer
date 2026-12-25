#!/usr/bin/env python3
"""The compile-time bibliography merge reaches a fixed point.

The compile merges with ``--include-output``: ``bibliography.bib`` is an input
AND the output. A committed ``bibliography.bib`` must therefore be a fixed point
of the merge, or every compile rewrites it. A preprint and its published
version (two DOIs, one title and year) under two cite keys used to oscillate
with period 2: one merge added the preprint key as an alias, the next merge
renamed the stored entry to the longer published key and dropped the alias.
"""

import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

pytest.importorskip("bibtexparser")

from _bibtex_compat import parse_entries  # noqa: E402
from merge_bibliographies import (  # noqa: E402
    deduplicate_entries,
    merge_bibtex_files,
    merge_entries,
)

TITLE = "Moving beyond the mean: analyzing variance in behavioral data"

PREPRINT = (
    """@article{10_31234_osf_io_jks2u,
  author = {Doe, Jane and Roe, Richard},
  doi = {10.31234/osf.io/jks2u},
  title = {%s},
  url = {https://doi.org/10.31234/osf.io/jks2u},
  year = {2020}
}
"""
    % TITLE
)

PUBLISHED = (
    """@article{10_3758_s13428-020-01436-x,
  author = {Doe, Jane and Roe, Richard},
  doi = {10.3758/s13428-020-01436-x},
  journal = {Behavior Research Methods},
  title = {%s},
  url = {https://doi.org/10.3758/s13428-020-01436-x},
  year = {2020}
}
"""
    % TITLE
)

KEYS = {"10_31234_osf_io_jks2u", "10_3758_s13428-020-01436-x"}


def _project(tmp_path: Path, bibliography: str) -> Path:
    """A project bib dir: bibliography.bib plus a crossref sidecar."""
    bib_dir = tmp_path / "00_shared" / "bib_files"
    bib_dir.mkdir(parents=True)
    (bib_dir / "bibliography.bib").write_text(bibliography, encoding="utf-8")
    (bib_dir / "crossref_refs.bib").write_text(
        PREPRINT + "\n" + PUBLISHED, encoding="utf-8"
    )
    return bib_dir


def _merge(bib_dir: Path) -> str:
    """One compile-style merge with the hash cache removed first."""
    (bib_dir / ".bibliography_cache.json").unlink(missing_ok=True)
    assert merge_bibtex_files(bib_dir, verbose=False, include_output=True)
    return (bib_dir / "bibliography.bib").read_text(encoding="utf-8")


def _keys(text: str) -> set:
    return {e["ID"] for e in parse_entries(text)}


@pytest.mark.parametrize(
    "start",
    [PUBLISHED, PREPRINT + "\n" + PUBLISHED],
    ids=["published-only", "both-keys"],
)
def test_preprint_and_published_merge_is_a_fixed_point(tmp_path, start):
    # Arrange
    bib_dir = _project(tmp_path, start)
    # Act
    first = _merge(bib_dir)
    second = _merge(bib_dir)
    third = _merge(bib_dir)
    # Assert: merge(merge(x)) == merge(x), byte for byte
    assert (second, third) == (first, first)


@pytest.mark.parametrize(
    "start",
    [PUBLISHED, PREPRINT + "\n" + PUBLISHED],
    ids=["published-only", "both-keys"],
)
def test_preprint_and_published_both_keys_survive(tmp_path, start):
    # Arrange
    bib_dir = _project(tmp_path, start)
    # Act
    first = _merge(bib_dir)
    second = _merge(bib_dir)
    # Assert
    assert (_keys(first), _keys(second)) == (KEYS, KEYS)


def test_both_starting_forms_settle_on_the_same_entries(tmp_path):
    # Arrange
    one = _project(tmp_path / "one", PUBLISHED)
    two = _project(tmp_path / "two", PREPRINT + "\n" + PUBLISHED)
    # Act
    settled = (_merge(one), _merge(two))
    # Assert
    by_key = [sorted(parse_entries(t), key=lambda e: e["ID"]) for t in settled]
    assert by_key[0] == by_key[1]


def test_merge_entries_never_renames_the_base_entry():
    # Arrange
    base = {"ID": "short", "title": "T"}
    duplicate = {"ID": "a_much_longer_cite_key", "title": "T", "year": "2020"}
    # Act
    merged = merge_entries(base, duplicate)
    # Assert
    assert (merged["ID"], merged["year"]) == ("short", "2020")


def test_stored_key_is_kept_when_a_real_entry_replaces_a_stub():
    """Real-beats-stub makes the REAL entry the merge base; the stored (stub)
    key must still name the stored entry, and the real key is kept as well."""
    # Arrange
    entries = [
        {
            "ID": "Stub2020",
            "doi": "10.1/x",
            "note": "Auto-generated stub; replace before submission",
        },
        {"ID": "Real2020", "doi": "10.1/x", "journal": "Nature"},
    ]
    # Act
    unique, _ = deduplicate_entries(entries)
    # Assert
    assert [(e["ID"], e["journal"]) for e in unique] == [
        ("Stub2020", "Nature"),
        ("Real2020", "Nature"),
    ]


# EOF
