#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: src/scitex_writer/_compile/_timeout.py (+ its use in _runner)

"""The compile timeout scales with the manuscript; a timeout after the PDF is
a warning, not a failure.

A manuscript with ~900 claims hit the fixed 300 s cap while its claim steps
were still running AFTER the PDF was written, and the compile was reported as
failed. Real files; the run itself goes through run_compile's documented
``command_runner`` seam (same contract as ``_run_sh_command``), so the
timed-out shape is exercised without a multi-minute LaTeX build.
"""

import json
import time
from pathlib import Path

from scitex_writer._compile._runner import run_compile
from scitex_writer._compile._timeout import (
    BASE_TIMEOUT_SEC,
    PER_CLAIM_SEC,
    default_timeout,
    resolve_timeout,
)


def _claims_json(project: Path, n: int) -> None:
    shared = project / "00_shared"
    shared.mkdir(parents=True, exist_ok=True)
    claims = {f"c{i}": {"type": "value", "value": {"value": i}} for i in range(n)}
    (shared / "claims.json").write_text(json.dumps({"claims": claims}))


def _write_pdf(project: Path, pages: int = 3) -> None:
    doc = project / "01_manuscript"
    (doc / "logs").mkdir(parents=True, exist_ok=True)
    body = b"".join(b"/Type /Page\n" for _ in range(pages))
    (doc / "manuscript.pdf").write_bytes(b"%PDF-1.5\n" + body + b"%%EOF\n")
    (doc / "logs" / "manuscript.log").write_text(
        f"Output written on 01_manuscript/logs/manuscript.pdf ({pages} pages, 1 bytes).\n"
    )


class _TimedOutRunner:
    """A run killed at its timeout; ``write_pdf`` says whether the PDF was
    written before that (the post-PDF claim steps were still running)."""

    def __init__(self, project: Path, write_pdf: bool):
        self.project, self.write_pdf, self.timeout = project, write_pdf, None

    def __call__(self, cmd, **kwargs):
        self.timeout = kwargs.get("timeout")
        if self.write_pdf:
            _write_pdf(self.project)
        return {
            "stdout": "",
            "stderr": f"Command timed out after {self.timeout} seconds",
            "exit_code": -1,
            "success": False,
            "timed_out": True,
        }


def test_default_timeout_without_claims_is_the_base(tmp_path):
    # Arrange
    project = tmp_path
    # Act
    seconds = default_timeout(project)
    # Assert
    assert seconds == BASE_TIMEOUT_SEC


def test_default_timeout_grows_with_the_claim_count(tmp_path):
    # Arrange
    _claims_json(tmp_path, 900)
    # Act
    seconds = default_timeout(tmp_path)
    # Assert
    assert seconds == int(BASE_TIMEOUT_SEC + PER_CLAIM_SEC * 900)


def test_an_explicit_timeout_is_kept(tmp_path):
    # Arrange
    _claims_json(tmp_path, 900)
    # Act
    seconds = resolve_timeout(tmp_path, 42)
    # Assert
    assert seconds == 42


def test_runner_passes_the_scaled_timeout_to_the_engine(valid_project):
    # Arrange
    _claims_json(valid_project, 900)
    runner = _TimedOutRunner(valid_project, write_pdf=True)
    # Act
    run_compile("manuscript", valid_project, command_runner=runner)
    # Assert
    assert runner.timeout == 750


def test_timeout_after_the_pdf_was_written_is_a_success(valid_project):
    # Arrange
    runner = _TimedOutRunner(valid_project, write_pdf=True)
    # Act
    result = run_compile("manuscript", valid_project, command_runner=runner)
    # Assert
    assert result.success


def test_timeout_after_the_pdf_was_written_says_so(valid_project):
    # Arrange
    runner = _TimedOutRunner(valid_project, write_pdf=True)
    # Act
    result = run_compile("manuscript", valid_project, command_runner=runner)
    # Assert
    assert "timeout after the PDF was written" in result.warnings[0]


def test_timeout_before_any_pdf_is_a_failure(valid_project):
    # Arrange
    runner = _TimedOutRunner(valid_project, write_pdf=False)
    # Act
    result = run_compile("manuscript", valid_project, command_runner=runner)
    # Assert
    assert not result.success


def test_a_stale_pdf_from_an_earlier_run_does_not_rescue_a_timeout(valid_project):
    # Arrange: a PDF older than this run is not this run's artifact
    _write_pdf(valid_project)
    old = time.time() - 3600
    pdf = valid_project / "01_manuscript" / "manuscript.pdf"
    import os

    os.utime(pdf, (old, old))
    runner = _TimedOutRunner(valid_project, write_pdf=False)
    # Act
    result = run_compile("manuscript", valid_project, command_runner=runner)
    # Assert
    assert not result.success


def test_mcp_path_reports_a_timed_out_run_with_its_pdf_as_success(tmp_path):
    # Arrange: the CLI path (run_compile_script) after subprocess timeout
    from scitex_writer._mcp.utils import _timed_out_but_built

    started = time.time() - 1
    _write_pdf(tmp_path)
    # Act
    result = _timed_out_but_built(tmp_path, "manuscript", started, 300)
    # Assert
    assert (result["success"], result["timed_out"]) == (True, True)


def test_mcp_path_reports_a_timed_out_run_without_a_pdf_as_failure(tmp_path):
    # Arrange
    from scitex_writer._mcp.utils import _timed_out_but_built

    started = time.time() - 1
    # Act
    result = _timed_out_but_built(tmp_path, "manuscript", started, 300)
    # Assert
    assert result is None


# EOF
