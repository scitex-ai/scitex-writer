#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: scripts/python/_citation_sources.py (bib reader) and
#                scripts/python/_citation_trust_verifier.py (shared scorer)
#
# A braced acronym in mid-title ({EEG}) made the trust check report a real,
# DOI-resolved citation as a "weak title match" (0.715 < 0.8): the bib
# reader cut the title at the first inner '}'. These tests pin the reader
# (whole values, every value form) and that the trust check scores titles
# with scitex-clew's normaliser, the one clew's own citation check uses.
# Synthetic entries only; no network, no mocks (PA-306).

import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

from _citation_sources import iter_bib_entries  # noqa: E402
from _citation_trust_verifier import shared_title_similarity  # noqa: E402

_BIB = r"""
@article{Braced2025,
  author = {Carre{\~n}o, Mar and Rold{\'a}n, Pedro},
  title = {Preictal states in epilepsy: evidence of intracranial {EEG}, interplay with the onset zone},
  journal = {Journal of Examples},
  year = {2025},
  doi = {10.5555/braced.2025},
}

@misc{Forms2020,
  title = "Quoted {fMRI} title",
  year = 2020,
  note = {part one} # { and part two},
  month = jan,
}
"""


@pytest.fixture
def entries():
    return dict(iter_bib_entries(_BIB))


def test_braced_acronym_does_not_truncate_the_title(entries):
    # Arrange
    expected = (
        "Preictal states in epilepsy: evidence of intracranial {EEG}, "
        "interplay with the onset zone"
    )
    # Act
    title = entries["Braced2025"]["title"]
    # Assert
    assert title == expected


def test_accented_author_is_read_whole(entries):
    # Arrange
    # Act
    author = entries["Braced2025"]["author"]
    # Assert
    assert author == r"Carre{\~n}o, Mar and Rold{\'a}n, Pedro"


def test_fields_after_a_nested_value_are_still_read(entries):
    # Arrange
    # Act
    doi = entries["Braced2025"]["doi"]
    # Assert
    assert doi == "10.5555/braced.2025"


def test_quoted_value_with_braces_is_read_whole(entries):
    # Arrange
    # Act
    title = entries["Forms2020"]["title"]
    # Assert
    assert title == "Quoted {fMRI} title"


def test_bare_number_value_is_read(entries):
    # Arrange
    # Act
    year = entries["Forms2020"]["year"]
    # Assert
    assert year == "2020"


def test_concatenated_value_is_joined(entries):
    # Arrange
    # Act
    note = entries["Forms2020"]["note"]
    # Assert
    assert note == "part one and part two"


def test_bare_macro_value_is_read(entries):
    # Arrange
    # Act
    month = entries["Forms2020"]["month"]
    # Assert
    assert month == "jan"


def test_trust_check_scores_titles_with_clews_normaliser():
    # Arrange
    pytest.importorskip("scitex_clew", reason="scitex-clew ships in [all]")
    from scitex_clew import title_similarity

    # Act
    scorer = shared_title_similarity()
    # Assert
    assert scorer is title_similarity


def test_braced_bib_title_matches_the_registry_title(entries):
    # Arrange
    pytest.importorskip("scitex_clew", reason="scitex-clew ships in [all]")
    registry = (
        "Preictal states in epilepsy: evidence of intracranial EEG, "
        "interplay with the onset zone"
    )
    # Act
    score = shared_title_similarity()(entries["Braced2025"]["title"], registry)
    # Assert
    assert score == 1.0


# EOF
