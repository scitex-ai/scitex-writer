#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/migration/test__paper_authors.py

"""Names and institutions of the common classes, as elsarticle reads them."""

import pytest

from scitex_writer.migration._paper_authors import read_authors

_A = r"\author[1]{Ada One}"
_B = r"\author[1,2]{Ben Two}"
_PLACES = "\\address[1]{Uni A}\n\\address[2]{Uni B}"
_EXPECTED = "\n".join([_A, _B, _PLACES])

_AUTHBLK = r"\author[1]{Ada One}\author[1,2]{Ben Two}\affil[1]{Uni A}\affil[2]{Uni B}"
_LNCS = (
    r"\author{Ada One\inst{1} \and Ben Two\inst{1,2}}\institute{Uni A \and Uni B}"
)
_REVTEX = (
    r"\author{Ada One}\affiliation{Uni A}"
    r"\author{Ben Two}\affiliation{Uni A}\affiliation{Uni B}"
)


@pytest.mark.parametrize("written", [_AUTHBLK, _LNCS, _REVTEX])
def test_names_keep_their_institutions(written):
    # Arrange
    document_class = "article"
    # Act
    authors = read_authors(written, document_class)
    # Assert
    assert authors.tex == _EXPECTED


def test_an_article_names_the_place_below_the_author():
    # Arrange
    written = "\\author{Ada One\\\\ Uni A \\and Ben Two\\\\ Uni B}"
    # Act
    authors = read_authors(written, "article")
    # Assert
    assert authors.tex == (
        "\\author[1]{Ada One}\n\\author[2]{Ben Two}\n" + _PLACES
    )


def test_ieee_blocks_are_read():
    # Arrange
    written = (
        r"\author{\IEEEauthorblockN{Ada One}\IEEEauthorblockA{Uni A}"
        r"\and\IEEEauthorblockN{Ben Two}\IEEEauthorblockA{Uni B}}"
    )
    # Act
    authors = read_authors(written, "IEEEtran")
    # Assert
    assert authors.tex == (
        "\\author[1]{Ada One}\n\\author[2]{Ben Two}\n" + _PLACES
    )


def test_a_note_at_a_name_becomes_a_footnote():
    # Arrange
    written = r"\author{Ada One\thanks{Equal work.}}"
    # Act
    authors = read_authors(written, "article")
    # Assert
    assert authors.tex == "\\author{Ada One\\fnref{fn1}}\n\\fntext[fn1]{Equal work.}"


def test_elsarticle_is_kept_word_for_word():
    # Arrange
    written = "\\author[a]{Ada One\\corref{c}}\n\\address[a]{Uni A}\n\\cortext[c]{Mail}"
    # Act
    authors = read_authors(written, "elsarticle")
    # Assert
    assert authors.tex == written


def test_a_paper_without_authors_gives_nothing():
    # Arrange
    written = r"\title{Only a title}"
    # Act
    authors = read_authors(written, "article")
    # Assert
    assert (authors.tex, authors.names) == ("", [])


# EOF
