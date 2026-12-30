"""Smoke test: `scitex_writer.project` imports cleanly."""

import importlib


def test_module_exposes_clone():
    # Arrange
    # Act
    module = importlib.import_module("scitex_writer.project")
    # Assert
    assert hasattr(module, "clone")


def test_clone_reports_existing_destination(tmp_path):
    # Arrange
    from scitex_writer.project import clone

    # Act
    result = clone(str(tmp_path))

    # Assert
    assert result == {
        "success": False,
        "error": f"Directory already exists: {tmp_path}",
    }
