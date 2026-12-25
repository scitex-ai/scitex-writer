#!/usr/bin/env python3
# File: tests/scripts/python/test__bib_same_paper.py

"""Which entries are one paper. Made-up references."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "python"))

from _bib_same_paper import one_work, same_paper  # noqa: E402


def _entry(title="Sleep in mice", author="Lee, Ann", year="2021", **fields):
    return {"title": title, "author": author, "year": year, **fields}


@pytest.mark.parametrize(
    "other",
    [
        _entry(author="Ann Lee"),
        _entry(author="Lee A"),
        _entry(author="Lee, Ann and Ito, Ken"),
        _entry(title="{Sleep} in \\emph{mice}"),
        _entry(title="Sleep in mice: a review"),
        _entry(year="2022"),
        _entry(author=""),
        _entry(title=""),
    ],
)
def test_one_key_and_a_fuller_or_other_spelling_is_one_paper(other):
    # Arrange
    entry = _entry(doi="10.1/a")
    # Act
    same = same_paper(entry, other, one_key=True)
    # Assert
    assert same


@pytest.mark.parametrize(
    "other",
    [
        _entry(author="Ito, Ken"),
        _entry(title="Sleep in rats"),
        _entry(title="Sleep in mice: Part II"),
        _entry(title="Sleep in mice and men"),
        _entry(year="1999"),
        _entry(doi="10.2/b"),
    ],
)
def test_one_key_and_other_content_is_two_papers(other):
    # Arrange
    entry = _entry(doi="10.1/a")
    # Act
    same = same_paper(entry, other, one_key=True)
    # Assert
    assert not same


@pytest.mark.parametrize(
    "written",
    ["https://doi.org/10.1/A_b", "doi:10.1/a_b", "http://dx.doi.org/10.1/a\\_b"],
)
def test_one_doi_in_two_forms_is_one_paper(written):
    # Arrange
    entry = _entry(doi="10.1/a_b")
    # Act
    same = same_paper(entry, _entry(author="", doi=written), one_key=False)
    # Assert
    assert same


@pytest.mark.parametrize(
    "names", ["M{\\\"u}ller, Jan", "Müller, Jan", "Mueller, J.", "Jan M\\\"uller"]
)
def test_an_umlaut_does_not_make_another_author(names):
    # Arrange
    entry = _entry(author="Müller, Jan")
    # Act
    same = same_paper(entry, _entry(author=names), one_key=False)
    # Assert
    assert same


@pytest.mark.parametrize(
    "other",
    [
        _entry(author=""),
        _entry(author="Lee, Ann and Ito, Ken"),
        _entry(journal="Kidney", pages="1--2"),
    ],
)
def test_two_keys_stay_apart_when_in_doubt(other):
    # Arrange
    entry = _entry(journal="Brain", pages="100--101")
    # Act
    same = same_paper(entry, other, one_key=False)
    # Assert
    assert not same


EDITORIAL = _entry("Editorial", doi="10.1/a", journal="Brain", volume="1", pages="1--2")


@pytest.mark.parametrize(
    "a, b, one",
    [
        (EDITORIAL, {**EDITORIAL, "doi": "10.1/b"}, True),
        (EDITORIAL, {**EDITORIAL, "doi": "10.1/b", "volume": "9"}, False),
        (EDITORIAL, {**EDITORIAL, "doi": "10.48550/arXiv.1", "volume": "abs/1"}, True),
        (EDITORIAL, {**EDITORIAL, "doi": ""}, False),
    ],
    ids=["same place", "another volume", "volume of a preprint", "one doi only"],
)
def test_two_dois_of_one_work_by_content(a, b, one):
    # Arrange
    missing = ""
    # Act
    answer = one_work(a, b)
    # Assert
    assert answer == (one, missing)


# EOF
