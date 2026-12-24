#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The compile places' reasons are known everywhere they are read."""

import re
from pathlib import Path

import scitex_writer
from scitex_writer._compile._content_slots import EXIT_CODES
from scitex_writer._compile._diagnostics import explain_failure
from scitex_writer._compile._event_log import FAILURE_REASONS, REFUSAL_REASONS
from scitex_writer._compile._slot_words import NOT_IN_A_PLACE, SLOT_EXPLANATIONS

PAGE = Path(scitex_writer.__file__).parent / "_django/frontend/src/compile-place.ts"


def test_the_page_has_every_reason_in_japanese():
    # Arrange
    text = PAGE.read_text(encoding="utf-8")
    table = text[text.index("PLACE_REASONS_JA") : text.index("function japanese")]
    # Act
    reasons = set(re.findall(r'^  "([a-z-]+)": \{', table, re.M))
    # Assert
    assert reasons == set(SLOT_EXPLANATIONS)


def test_the_event_log_knows_every_reason():
    # Arrange
    known = REFUSAL_REASONS | FAILURE_REASONS
    # Act
    unknown = set(SLOT_EXPLANATIONS) - known
    # Assert
    assert unknown == set()


def test_every_reason_a_preview_can_have_has_an_exit_code():
    # Arrange
    reasons = set(SLOT_EXPLANATIONS) - {NOT_IN_A_PLACE}
    # Act
    named = set(EXIT_CODES)
    # Assert
    assert named == reasons


def test_our_fault_is_said_when_a_place_ends():
    # Arrange
    result = {"success": False, "reason": "compile-place-lost", "error": "x"}
    # Act
    failure = explain_failure(result)
    # Assert
    assert "our fault" in failure["next_step"]


# EOF
