#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_mcp/handlers/test__reader_text.py
# Test file for: src/scitex_writer/_mcp/handlers/_reader_text.py

r"""A LaTeX sentence as the reader sees it: pure, no store, no TeX run."""

from __future__ import annotations

from scitex_writer._mcp.handlers._reader_text import aux_labels, reader_text


def test_value_claim_is_replaced_by_its_value():
    # Arrange
    sentence = r"Accuracy was \vclaim{acc}."
    # Act
    text = reader_text(sentence, values={"acc": "0.94"})
    # Assert
    assert text == "Accuracy was 0.94."


def test_clewval_with_latex_value_becomes_plain():
    # Arrange
    sentence = r"Mean \clewval{m}."
    # Act
    text = reader_text(sentence, values={"m": r"$1.2 \pm 0.1$~ms"})
    # Assert
    assert text == "Mean 1.2 ± 0.1 ms."


def test_unknown_value_names_its_id():
    # Arrange
    # Act
    text = reader_text(r"Rate \vclaim{e3_rate}.")
    # Assert
    assert text == "Rate [e3_rate]."


def test_ref_without_label_is_a_neutral_placeholder():
    # Arrange
    # Act
    text = reader_text(r"(Fig.~\ref{fig:e3_faults}B)")
    # Assert
    assert text == "(Fig. [ref]B)"


def test_ref_with_label_prints_it():
    # Arrange
    # Act
    text = reader_text(r"(Fig.~\ref{fig:a})", refs={"fig:a": "2"})
    # Assert
    assert text == "(Fig. 2)"


def test_citations_print_their_labels_or_keys():
    # Arrange
    # Act
    text = reader_text(r"as shown \citep{A2020,B2021}", cites={"A2020": "4"})
    # Assert
    assert text == "as shown [4, B2021]"


def test_escaped_characters_and_formatting_become_plain():
    # Arrange
    sentence = r"\textbf{Most} runs\_a reached 5\% --- \emph{fast}."
    # Act
    text = reader_text(sentence)
    # Assert
    assert text == "Most runs_a reached 5% — fast."


def test_no_backslash_survives():
    # Arrange
    sentence = r"Clew reported \vclaim{e3_x} claims (\unknowncmd{kept}) \relax."
    # Act
    text = reader_text(sentence, values={"e3_x": "7"})
    # Assert
    assert "\\" not in text


def test_aux_labels_reads_refs_and_bibcites(tmp_path):
    # Arrange
    aux = tmp_path / "m.aux"
    aux.write_text(
        "\\newlabel{fig:a}{{2}{5}{cap}{figure.2}{}}\n"
        "\\bibcite{A2020}{{7}{2020}{{Doe}}{{}}}\n",
        encoding="utf-8",
    )
    # Act
    refs, cites = aux_labels([aux])
    # Assert
    assert (refs, cites) == ({"fig:a": "2"}, {"A2020": "7"})


# EOF
