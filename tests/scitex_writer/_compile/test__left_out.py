#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_compile/test__left_out.py

"""The editor's question: which sections are not in the PDF yet."""

from scitex_writer._compile._left_out import left_out_sections


def paper(root, results):
    contents = root / "01_manuscript" / "contents"
    contents.mkdir(parents=True)
    (contents / "results.tex").write_text(f"\\section{{Results}}\n{results}\n")
    (root / "01_manuscript" / "base.tex").write_text(
        "\\documentclass{article}\n\\begin{document}\n"
        "\\input{./01_manuscript/contents/results.tex}\n\\end{document}\n"
    )
    return root


def test_an_unwritten_section_is_named_with_its_file(tmp_path):
    # Arrange
    project = paper(tmp_path, "% to do")
    # Act
    result = left_out_sections(project)
    # Assert
    assert result == [("Results", "01_manuscript/contents/results.tex")]


def test_a_written_section_is_not_named(tmp_path):
    # Arrange
    project = paper(tmp_path, "They ran.")
    # Act
    result = left_out_sections(project)
    # Assert
    assert result == []


def test_a_document_the_project_lacks_leaves_nothing_out(tmp_path):
    # Arrange
    project = paper(tmp_path, "% to do")
    # Act
    result = left_out_sections(project, "supplementary")
    # Assert
    assert result == []


# EOF
