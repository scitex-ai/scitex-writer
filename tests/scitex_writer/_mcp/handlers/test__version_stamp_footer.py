#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_mcp/handlers/test__version_stamp_footer.py

"""The compile stamp's footer switch and text (no TeX needed).

The PDF itself is checked in tests/integration/test_version_stamp_pdf.py; these
pin the decisions that feed it, against real files and real dicts.
"""

from pathlib import Path

from scitex_writer._mcp.handlers._compile import _inject_version_stamp
from scitex_writer._mcp.handlers._version_truth import (
    STAMP_FOOTER_SENTINEL,
    compiled_with_text,
    resolve_footer_enabled,
    version_stamp_tex,
)


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_footer_is_on_by_default(tmp_path):
    # Arrange
    home = tmp_path / "home"
    # Act
    enabled = resolve_footer_enabled(tmp_path, environ={}, home=home)
    # Assert
    assert enabled is True


def test_project_config_turns_the_footer_off(tmp_path):
    # Arrange
    _write(tmp_path / "config.yaml", "signature_footer: false\n")
    # Act
    enabled = resolve_footer_enabled(tmp_path, environ={}, home=tmp_path / "home")
    # Assert
    assert enabled is False


def test_user_config_turns_the_footer_off(tmp_path):
    # Arrange
    home = tmp_path / "home"
    _write(home / ".scitex" / "writer" / "config.yaml", "signature_footer: off\n")
    # Act
    enabled = resolve_footer_enabled(tmp_path / "ws", environ={}, home=home)
    # Assert
    assert enabled is False


def test_project_config_beats_user_config(tmp_path):
    # Arrange
    home = tmp_path / "home"
    _write(home / ".scitex" / "writer" / "config.yaml", "signature_footer: false\n")
    _write(tmp_path / "config.yaml", "signature_footer: true\n")
    # Act
    enabled = resolve_footer_enabled(tmp_path, environ={}, home=home)
    # Assert
    assert enabled is True


def test_env_zero_beats_project_config(tmp_path):
    # Arrange
    _write(tmp_path / "config.yaml", "signature_footer: true\n")
    env = {"SCITEX_WRITER_SIGNATURE_FOOTER": "0"}
    # Act
    enabled = resolve_footer_enabled(tmp_path, environ=env, home=tmp_path / "home")
    # Assert
    assert enabled is False


def test_explicit_argument_beats_env(tmp_path):
    # Arrange
    env = {"SCITEX_WRITER_SIGNATURE_FOOTER": "0"}
    # Act
    enabled = resolve_footer_enabled(
        tmp_path, explicit=True, environ=env, home=tmp_path / "home"
    )
    # Assert
    assert enabled is True


def test_non_boolean_config_value_is_ignored(tmp_path):
    # Arrange
    _write(tmp_path / "config.yaml", "signature_footer: maybe\n")
    # Act
    enabled = resolve_footer_enabled(tmp_path, environ={}, home=tmp_path / "home")
    # Assert
    assert enabled is True


def test_footer_text_names_both_versions():
    # Arrange
    writer, umbrella = "2.49.0", "2.9.1"
    # Act
    text = compiled_with_text(writer, umbrella)
    # Assert
    assert text == "Compiled with SciTeX Writer v2.49.0 · scitex v2.9.1"


def test_footer_text_omits_an_absent_umbrella():
    # Arrange
    writer = "2.49.0"
    # Act
    text = compiled_with_text(writer, None)
    # Assert
    assert text == "Compiled with SciTeX Writer v2.49.0"


def test_stamp_without_footer_has_no_shipout_hook():
    # Arrange
    version = "2.49.0"
    # Act
    tex = version_stamp_tex(version, footer=False)
    # Assert
    assert "AtBeginShipout" not in tex


def test_stamp_with_footer_carries_the_sentinel():
    # Arrange
    version = "2.49.0"
    # Act
    tex = version_stamp_tex(version, footer=True)
    # Assert
    assert STAMP_FOOTER_SENTINEL in tex


def test_stamp_uses_no_at_letter_macro_names():
    # Arrange: an older packages.tex inputs the stamp inside an \IfFileExists
    # argument, where @ is not a letter; a \foo@bar name would typeset as text.
    tex = version_stamp_tex("2.49.0", scitex_version="2.9.1", footer=True)
    # Act
    bare = [
        line
        for line in tex.splitlines()
        if "@"
        in line.replace("\\csname @mainaux\\endcsname", "").replace(
            "\\csname strip@pt\\endcsname", ""
        )
    ]
    # Assert
    assert bare == []


def test_stamp_strips_unsafe_version_characters():
    # Arrange
    hostile = "1.0}\\input{/etc/passwd"
    # Act
    tex = version_stamp_tex(hostile, footer=False)
    # Assert
    assert "\\input{/etc" not in tex


def test_compile_honours_a_project_that_turned_the_footer_off(tmp_path):
    # Arrange
    (tmp_path / "00_shared").mkdir()
    _write(tmp_path / "config.yaml", "signature_footer: false\n")
    # Act
    _inject_version_stamp(tmp_path)
    # Assert
    stamp = (tmp_path / "00_shared" / "scitex_writer_version.tex").read_text()
    assert STAMP_FOOTER_SENTINEL not in stamp


# EOF
