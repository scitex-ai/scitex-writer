#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: check_overflow.py

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

# Add scripts/python to path for imports
ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

from check_overflow import (  # noqa: E402
    load_overflow_config,
    parse_overflows,
    small_tables,
)

_SCRIPT = ROOT_DIR / "scripts" / "python" / "check_overflow.py"

_TABLE_LOG = "Overfull \\hbox (31.07352pt too wide) in alignment at lines 120--145\n"
_PAGE_LOG = "Overfull \\vbox (40.0pt too high) has occurred while \\output is active\n"


def test_a_long_table_name_is_read_over_two_lines_of_the_log():
    # Arrange
    name = "01_" + "a_long_name_" * 5
    line = f"scitex-table 9pt 800.0pt in 400.0pt {name}"
    # Act
    found = small_tables(f"{line[:79]}\n{line[79:]}\n", 6.0)
    # Assert
    assert found == [(name, 4.5)]


def test_the_last_pass_gives_the_letter_size():
    # Arrange
    log = "".join(f"scitex-table 9pt {w}pt in 400.0pt 01_a\n" for w in (800, 400))
    # Act
    found = small_tables(log, 6.0)
    # Assert
    assert found == []


# ============================================================================
# parse_overflows
# ============================================================================


def test_parse_overflows_table_box_context_is_alignment():
    """A wide tabular is reported with the alignment (table) context."""
    # Arrange
    log = _TABLE_LOG
    # Act
    boxes = parse_overflows(log, 5.0)
    # Assert
    assert boxes[0]["context"] == "alignment"


def test_parse_overflows_table_box_keeps_line_range():
    """The source line range of a wide tabular is preserved."""
    # Arrange
    log = _TABLE_LOG
    # Act
    boxes = parse_overflows(log, 5.0)
    # Assert
    assert boxes[0]["lines"] == "120--145"


def test_parse_overflows_table_box_extracts_points():
    """The overflow magnitude in points is parsed as a float."""
    # Arrange
    log = _TABLE_LOG
    # Act
    boxes = parse_overflows(log, 5.0)
    # Assert
    assert abs(boxes[0]["pts"] - 31.07352) < 0.001


def test_parse_overflows_skips_cosmetic_below_threshold():
    """A box overflowing by less than min_pt is ignored as cosmetic."""
    # Arrange
    log = "Overfull \\hbox (2.05426pt too wide) in paragraph at lines 5--6\n"
    # Act
    boxes = parse_overflows(log, 5.0)
    # Assert
    assert boxes == []


def test_parse_overflows_dedupes_repeated_boxes():
    """A box repeated across compile passes is reported once."""
    # Arrange
    log = _TABLE_LOG * 3
    # Act
    boxes = parse_overflows(log, 5.0)
    # Assert
    assert len(boxes) == 1


def test_parse_overflows_vbox_kind_is_v():
    """An over-tall box is parsed as a vbox."""
    # Arrange
    log = _PAGE_LOG
    # Act
    boxes = parse_overflows(log, 5.0)
    # Assert
    assert boxes[0]["kind"] == "v"


def test_parse_overflows_vbox_classified_as_page():
    """A vbox with no line range is classified as a page overflow."""
    # Arrange
    log = _PAGE_LOG
    # Act
    boxes = parse_overflows(log, 5.0)
    # Assert
    assert boxes[0]["context"] == "page"


# ============================================================================
# load_overflow_config
# ============================================================================


def test_load_overflow_config_reads_strict(tmp_path):
    """load_overflow_config reads the strict flag from the block."""
    # Arrange
    cfg = tmp_path / "config_manuscript.yaml"
    cfg.write_text("overflow:\n  strict: true\n  max_pt: 3.0\n")
    # Act
    out = load_overflow_config(cfg)
    # Assert
    assert out["strict"] is True


def test_load_overflow_config_reads_max_pt(tmp_path):
    """load_overflow_config reads the max_pt threshold from the block."""
    # Arrange
    cfg = tmp_path / "config_manuscript.yaml"
    cfg.write_text("overflow:\n  strict: true\n  max_pt: 3.0\n")
    # Act
    out = load_overflow_config(cfg)
    # Assert
    assert out["max_pt"] == 3.0


def test_load_overflow_config_no_block_returns_empty(tmp_path):
    """load_overflow_config returns {} when there is no overflow: block."""
    # Arrange
    cfg = tmp_path / "config_manuscript.yaml"
    cfg.write_text("limits:\n  strict: false\n")
    # Act
    out = load_overflow_config(cfg)
    # Assert
    assert out == {}


def test_load_overflow_config_bad_shape_returns_none(tmp_path):
    """load_overflow_config fails loud (None) when overflow: is not a mapping."""
    # Arrange
    cfg = tmp_path / "config_manuscript.yaml"
    cfg.write_text("overflow:\n  - 1\n  - 2\n")
    # Act
    out = load_overflow_config(cfg)
    # Assert
    assert out is None


# ============================================================================
# End-to-end script behaviour (reads a .log; no LaTeX toolchain needed)
# ============================================================================


def _make_project_with_log(tmp_path, strict, overfull_pt):
    config = tmp_path / "config"
    config.mkdir()
    logs = tmp_path / "01_manuscript" / "logs"
    logs.mkdir(parents=True)
    (logs / "manuscript.log").write_text(
        f"Overfull \\hbox ({overfull_pt}pt too wide) in alignment at lines 10--20\n"
    )
    (config / "config_manuscript.yaml").write_text(
        f"overflow:\n  strict: {str(strict).lower()}\n  max_pt: 5.0\n"
    )
    return tmp_path


def _run(project):
    return subprocess.run(
        [sys.executable, str(_SCRIPT), str(project)],
        capture_output=True,
        text=True,
    )


def test_check_overflow_strict_exits_nonzero_when_overflowing(tmp_path):
    """Strict mode returns a non-zero exit when a box overflows past max_pt."""
    # Arrange
    project = _make_project_with_log(tmp_path, strict=True, overfull_pt="40.0")
    # Act
    proc = _run(project)
    # Assert
    assert proc.returncode == 1


def test_check_overflow_nonstrict_exits_zero(tmp_path):
    """Non-strict mode still exits zero on an overflow (warning only)."""
    # Arrange
    project = _make_project_with_log(tmp_path, strict=False, overfull_pt="40.0")
    # Act
    proc = _run(project)
    # Assert
    assert proc.returncode == 0


def test_check_overflow_nonstrict_reports_too_wide(tmp_path):
    """Non-strict mode names the overflow in its output."""
    # Arrange
    project = _make_project_with_log(tmp_path, strict=False, overfull_pt="40.0")
    # Act
    proc = _run(project)
    # Assert
    assert "too wide" in proc.stdout


_FLOAT_LOG = (
    "LaTeX Warning: Float too large for page by 25.78133pt on input line 6932.\n"
)


def test_parse_overflows_reports_a_float_taller_than_its_page():
    """LaTeX prints no Overfull box for it, but its last lines are cut off."""
    # Arrange
    log = _FLOAT_LOG * 2  # repeated by the second pass
    # Act
    boxes = parse_overflows(log, 5.0)
    # Assert
    assert [(b["context"], b["pts"], b["lines"]) for b in boxes] == [
        ("float", 25.78133, "6932")
    ]


def test_parse_overflows_skips_a_float_below_the_threshold():
    """A float that is too tall by less than min_pt loses nothing visible."""
    # Arrange
    log = _FLOAT_LOG
    # Act
    boxes = parse_overflows(log, 30.0)
    # Assert
    assert boxes == []


# ============================================================================
# nothing to judge is not PASS
# ============================================================================

_START = "2026-12-26T01:00:00.000+00:00"
_LATER, _EARLIER = 4_000_000_000, 1_000_000_000  # mtimes around _START


def _events(project, *kinds):
    lines = [
        json.dumps({"ts": _START, "kind": k, "doc_type": "manuscript", "attempt_id": "a"})
        for k in kinds
    ]
    (project / "logs").mkdir()
    (project / "logs/compile-events.jsonl").write_text("\n".join(lines) + "\n")


def _compiled(project, log="[1] [2]\n", made=_LATER):
    """A document with this LaTeX log and a PDF of this time."""
    logs = project / "01_manuscript/logs"
    logs.mkdir(parents=True)
    (logs / "manuscript.log").write_text(log)
    pdf = project / "01_manuscript/manuscript.pdf"
    pdf.write_bytes(b"%PDF-1.5")
    os.utime(pdf, (made, made))
    return project


def test_a_compiled_document_without_boxes_passes(tmp_path):
    # Arrange
    project = _compiled(tmp_path)
    # Act
    said = _run(project).stdout
    # Assert
    assert "[PASS]" in said


def test_a_document_without_a_pdf_does_not_pass(tmp_path):
    # Arrange
    project = _compiled(tmp_path)
    (project / "01_manuscript/manuscript.pdf").unlink()
    # Act
    said = _run(project).stdout
    # Assert
    assert ("[PASS]" in said, "there is no 01_manuscript/manuscript.pdf" in said) == (False, True)


def test_the_log_of_the_compile_script_is_not_the_log_of_latex(tmp_path):
    # Arrange
    project = _compiled(tmp_path)
    logs = project / "01_manuscript/logs"
    (logs / "manuscript.log").rename(logs / "global.log")
    # Act
    said = _run(project).stdout
    # Assert
    assert ("[PASS]" in said, "not checked: No .log found" in said) == (False, True)


@pytest.mark.parametrize(
    "end",
    [
        "!  ==> Fatal error occurred, no output PDF file produced!\n",
        "./manuscript.tex:1946: Emergency stop.\n",
        "No pages of output.\n",
    ],
)
def test_a_compile_that_latex_stopped_does_not_pass(tmp_path, end):
    # Arrange
    project = _compiled(tmp_path, log=end)
    # Act
    said = _run(project).stdout
    # Assert
    assert ("[PASS]" in said, "stopped before it made a PDF" in said) == (False, True)


@pytest.mark.parametrize(
    ("kinds", "made", "passes"),
    [
        (("attempt", "failure"), _EARLIER, False),
        (("attempt",), _EARLIER, False),
        (("attempt", "failure"), _LATER, True),
        (("attempt", "success"), _EARLIER, True),
    ],
    ids=["failed", "cut-off", "made-later-by-hand", "nothing-to-do"],
)
def test_the_pdf_of_an_earlier_compile_does_not_pass(tmp_path, kinds, made, passes):
    # Arrange
    project = _compiled(tmp_path, made=made)
    _events(project, *kinds)
    # Act
    said = _run(project).stdout
    # Assert
    assert ("[PASS]" in said) == passes


@pytest.mark.parametrize(("strict", "code"), [((), 0), (("--strict",), 1)])
def test_nothing_to_judge_is_an_error_only_when_strict(tmp_path, strict, code):
    # Arrange
    (tmp_path / "01_manuscript").mkdir()
    # Act
    done = subprocess.run([sys.executable, str(_SCRIPT), str(tmp_path), *strict])
    # Assert
    assert done.returncode == code
