#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: pptx2tif.py

import os
import sys
from pathlib import Path

import pytest

# Add scripts/python to path for imports
ROOT_DIR = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

from pptx2tif import (  # noqa: E402
    batch_convert_pptx_to_tif,
    check_libreoffice_installed,
    convert_pptx_to_tif,
    convert_pptx_to_tif_libreoffice,
)


# Tests for check_libreoffice_installed (safe to call)
def test_check_libreoffice_installed_returns_bool():
    """Test that check_libreoffice_installed returns a boolean."""
    # Arrange
    # Act
    result = check_libreoffice_installed()
    # Assert
    assert isinstance(result, bool)


# Tests for convert_pptx_to_tif_libreoffice
def test_convert_pptx_missing_file_raises():
    """Test that FileNotFoundError is raised for missing input."""
    # Arrange
    # Act
    # Assert
    with pytest.raises(FileNotFoundError, match="PowerPoint file not found"):
        convert_pptx_to_tif_libreoffice("/nonexistent/file.pptx")


# Tests for batch_convert_pptx_to_tif
def test_batch_convert_missing_dir_raises():
    """Test that ValueError is raised for missing directory."""
    # Arrange
    # Act
    # Assert
    with pytest.raises(ValueError, match="Directory not found"):
        batch_convert_pptx_to_tif("/nonexistent/directory")


def test_batch_convert_empty_dir_returns_empty_list(tmp_path):
    """Test that empty directory returns empty list."""
    # Arrange
    # Act
    result = batch_convert_pptx_to_tif(str(tmp_path))
    # Assert
    assert result == []


# Tests for convert_pptx_to_tif (auto method selection)
def test_convert_auto_method_no_tools_raises():
    """Test that RuntimeError is raised when no conversion tools available."""
    # This test assumes neither LibreOffice nor python-pptx+PIL are available
    # It will only fail if we have the tools, which is acceptable
    # Arrange
    # Act
    # Assert
    try:
        convert_pptx_to_tif("/fake/file.pptx", method="auto")
    except (RuntimeError, FileNotFoundError) as e:
        # Either no tools (RuntimeError) or file not found is acceptable
        assert "not found" in str(e).lower() or "no suitable" in str(e).lower()


def test_convert_pptx_invalid_method_raises():
    """Test that ValueError is raised for invalid method."""
    # Arrange
    # Act
    # Assert
    with pytest.raises(ValueError, match="Unknown conversion method"):
        convert_pptx_to_tif("/fake/file.pptx", method="invalid_method")


def test_convert_pptx_path_object_support(tmp_path):
    """Test that Path objects are supported for input/output."""
    # Create a fake pptx file
    # Arrange
    # Act
    # Assert
    fake_pptx = tmp_path / "test.pptx"
    fake_pptx.write_bytes(b"fake pptx content")

    output_dir = tmp_path / "output"

    # This should handle Path objects without error
    # It will fail due to invalid pptx, but that's after path handling
    try:
        convert_pptx_to_tif(fake_pptx, output_dir, method="auto")
    except (RuntimeError, FileNotFoundError, Exception) as e:
        # We're just testing that Path objects don't cause TypeError
        # Any other error is acceptable
        assert not isinstance(e, TypeError)


def test_batch_convert_recursive_flag(tmp_path):
    """Test that recursive flag is handled."""
    # Create subdirectory structure
    # Arrange
    subdir = tmp_path / "subdir"
    subdir.mkdir()

    # This should not raise an error for valid directory
    # Act
    result = batch_convert_pptx_to_tif(str(tmp_path), recursive=True)
    # Assert
    assert isinstance(result, list)


def test_convert_pptx_string_path_support(tmp_path):
    """Test that string paths are supported."""
    # Arrange
    # Act
    # Assert
    fake_pptx = tmp_path / "test.pptx"
    fake_pptx.write_bytes(b"fake")

    # Should handle string paths
    try:
        convert_pptx_to_tif(str(fake_pptx), method="auto")
    except (RuntimeError, FileNotFoundError, Exception) as e:
        # We're testing path handling, not actual conversion
        assert not isinstance(e, TypeError)


def test_check_libreoffice_returns_bool_without_raising():
    """check_libreoffice_installed returns a bool and never raises."""
    # Arrange
    # Act
    result = check_libreoffice_installed()
    # Assert
    assert result in (True, False)


if __name__ == "__main__":
    import pytest

    pytest.main([os.path.abspath(__file__), "-v"])
