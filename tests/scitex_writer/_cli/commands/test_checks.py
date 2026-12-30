"""Smoke test: `scitex_writer._cli.commands.checks` imports cleanly."""

import importlib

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
