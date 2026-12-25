#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_utils/test__tex_text.py

"""Plain text prints as it was typed."""

from scitex_writer._utils._tex_text import escape


def test_signs_with_a_meaning_in_latex_are_escaped():
    # Arrange
    typed = "5% of A&B, a_b, {x}, #1, $2"
    # Act
    tex = escape(typed)
    # Assert
    assert tex == r"5\% of A\&B, a\_b, \{x\}, \#1, \$2"


# EOF
