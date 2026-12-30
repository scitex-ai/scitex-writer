"""Smoke test: `scitex_writer._cli.commands.checks` imports cleanly."""

import importlib
import json
import os
import subprocess
import sys

import pytest
from click.testing import CliRunner


def test_module_exposes_check_limits_cmd():
    # Arrange
    # Act
    module = importlib.import_module("scitex_writer._cli.commands.checks")
    # Assert
    assert hasattr(module, "check_limits_cmd")


def test_module_exposes_all_check_commands():
    # Arrange
    module = importlib.import_module("scitex_writer._cli.commands.checks")
    expected = {
        "check_limits_cmd",
        "check_overflow_cmd",
        "check_paper_symlink_cmd",
        "check_references_cmd",
        "check_citation_trust_cmd",
    }
    # Act
    present = {name for name in expected if hasattr(module, name)}
    # Assert
    assert present == expected


def test_check_pdf_layout_exits_nonzero_for_a_file_that_is_no_pdf(tmp_path):
    # Arrange
    module = importlib.import_module("scitex_writer._cli.commands.checks")
    path = tmp_path / "broken.pdf"
    path.write_text("not a PDF")
    # Act
    result = CliRunner().invoke(
        module.check_pdf_layout_cmd, [str(path)], standalone_mode=False
    )
    # Assert
    assert result.return_value == 2


def _in_a_closed_folder(tmp_path):
    folder = tmp_path / "closed"
    folder.mkdir()
    (folder / "paper.pdf").write_bytes(b"%PDF-1.4")
    folder.chmod(0o600)
    return folder / "paper.pdf"


def _without_read_permission(tmp_path):
    path = tmp_path / "locked.pdf"
    path.write_bytes(b"%PDF-1.4")
    path.chmod(0o000)
    return path


def _link_to_itself(tmp_path):
    path = tmp_path / "loop.pdf"
    path.symlink_to(path)
    return path


@pytest.fixture(params=[_in_a_closed_folder, _without_read_permission, _link_to_itself])
def pdf_out_of_reach(request, tmp_path):
    """A path the system refuses to open, each for another reason."""
    if os.geteuid() == 0 and request.param is not _link_to_itself:
        pytest.skip("root may open every file")
    yield request.param(tmp_path)
    if (tmp_path / "closed").exists():
        (tmp_path / "closed").chmod(0o700)


def test_check_pdf_layout_exits_two_with_a_message_when_out_of_reach(pdf_out_of_reach):
    # Arrange
    module = importlib.import_module("scitex_writer._cli.commands.checks")
    # Act
    result = CliRunner().invoke(
        module.check_pdf_layout_cmd, [str(pdf_out_of_reach)], standalone_mode=False
    )
    # Assert
    assert (result.return_value, "cannot read" in result.output) == (2, True)


def test_check_pdf_layout_exits_two_with_json_when_out_of_reach(pdf_out_of_reach):
    # Arrange
    module = importlib.import_module("scitex_writer._cli.commands.checks")
    # Act
    result = CliRunner().invoke(
        module.check_pdf_layout_cmd,
        [str(pdf_out_of_reach), "--json"],
        standalone_mode=False,
    )
    told = json.loads(result.output or "{}")
    # Assert
    assert (result.return_value, told.get("exit_code")) == (2, 2)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="the system has no named pipes")
def test_check_pdf_layout_does_not_wait_for_a_pipe_nobody_writes_to(tmp_path):
    # Arrange
    pipe = tmp_path / "pipe.pdf"
    os.mkfifo(pipe)
    command = [sys.executable, "-m", "scitex_writer", "check-pdf-layout", str(pipe)]
    # Act
    result = subprocess.run(command, capture_output=True, text=True, timeout=20)
    # Assert
    assert (result.returncode, "not a regular file" in result.stderr) == (2, True)
