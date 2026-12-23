#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_compile/_diagnostics/test__outcome.py

"""Every compile reason maps to words a researcher can act on."""

from __future__ import annotations

import pytest

from scitex_writer._compile._diagnostics import (
    diagnose_compile,
    diagnose_exception,
    explain_failure,
    explain_reason,
    failure_reason,
)
from scitex_writer._compile._diagnostics._outcome import (
    REASON_EXPLANATIONS,
    UNKNOWN_REASON,
)
from scitex_writer._compile._event_log import FAILURE_REASONS, REFUSAL_REASONS


@pytest.mark.parametrize("reason", sorted(REFUSAL_REASONS | FAILURE_REASONS))
def test_every_event_log_reason_has_its_own_explanation(reason):
    # Arrange
    known = set(REASON_EXPLANATIONS)
    # Act
    explained = reason in known
    # Assert
    assert explained


def test_unknown_reason_gets_the_generic_explanation():
    # Arrange
    reason = "no-such-reason"
    # Act
    pair = explain_reason(reason)
    # Assert
    assert pair == REASON_EXPLANATIONS[UNKNOWN_REASON]


def test_success_has_no_failure():
    # Arrange
    result = {"success": True}
    # Act
    failure = explain_failure(result)
    # Assert
    assert failure is None


def test_explicit_reason_wins():
    # Arrange
    result = {"success": False, "reason": "claims-render-failed", "error": "x"}
    # Act
    failure = explain_failure(result)
    # Assert
    assert (failure["reason"], failure["title"]) == (
        "claims-render-failed",
        "Claims could not be rendered",
    )


def test_failure_detail_is_the_error_text():
    # Arrange
    result = {"success": False, "reason": "timeout", "error": "late"}
    # Act
    failure = explain_failure(result)
    # Assert
    assert failure["detail"] == "late"


def test_claims_store_unavailable_result_is_a_claims_failure():
    # Arrange
    result = {"success": False, "error_kind": "claims_store_unavailable"}
    # Act
    reason = failure_reason(result)
    # Assert
    assert reason == "claims-render-failed"


def test_engine_nonzero_with_latex_errors_reads_as_latex_error(tmp_path):
    # Arrange: a real LaTeX error in the console output the analyser reads.
    diagnostics = diagnose_compile(
        tmp_path,
        "manuscript",
        exit_code=1,
        compile_failed=True,
        stdout="! Undefined control sequence.\nl.12 \\foo\n",
    )
    result = {"success": False, "reason": "engine-nonzero", "diagnostics": diagnostics}
    # Act
    reason = failure_reason(result)
    # Assert
    assert reason == "latex-error"


def test_timeout_status_without_reason_reads_as_timeout(tmp_path):
    # Arrange
    diagnostics = diagnose_compile(
        tmp_path,
        "manuscript",
        exit_code=None,
        compile_failed=True,
        timed_out_after_seconds=5,
    )
    # Act
    reason = failure_reason({"success": False, "diagnostics": diagnostics})
    # Assert
    assert reason == "timeout"


@pytest.mark.parametrize("reason", [None, "engine-nonzero"])
def test_a_script_that_says_compiling_is_turned_off_is_no_failure_of_the_text(reason):
    # Arrange
    result = {
        "success": False,
        "reason": reason,
        "stderr": "ERROR: Compiling is temporarily turned off on this server. "
        "Your files are unchanged.\n",
    }
    # Act
    failure = explain_failure(result)
    # Assert
    assert (failure["reason"], failure["title"], failure["next_step"]) == (
        "turned-off",
        "Compiling is turned off on this server for now",
        "Your files are unchanged, and you can go on writing",
    )


def test_unclassified_exception_without_reason_is_unknown():
    # Arrange
    result = {"success": False, "diagnostics": diagnose_exception("boom")}
    # Act
    reason = failure_reason(result)
    # Assert
    assert reason == UNKNOWN_REASON


# EOF
