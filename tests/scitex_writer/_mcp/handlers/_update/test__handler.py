"""Smoke test: `scitex_writer._mcp.handlers._update._handler` imports cleanly."""

import importlib

from scitex_writer._mcp.handlers._update._handler import (
    _restamp_version_tex,
    update_project,
)


def test_module_exposes_collect_sync_files():
    # Arrange
    # Act
    module = importlib.import_module("scitex_writer._mcp.handlers._update._handler")
    # Assert
    assert hasattr(module, "collect_sync_files")


def _legacy_project(root):
    """A project as a pre-2.49 release left it: content plus a vendored engine."""
    (root / "00_shared").mkdir()
    (root / "00_shared" / "title.tex").write_text("\\title{Mine}\n")
    (root / "compile.sh").write_text("#!/bin/bash\n")
    module = root / "scripts" / "shell" / "modules" / "cleanup.sh"
    module.parent.mkdir(parents=True)
    module.write_text("#!/bin/bash\n")
    return root


def test_update_project_removes_the_vendored_engine(tmp_path):
    # Arrange
    project = _legacy_project(tmp_path)
    # Act
    result = update_project(
        str(project), dry_run=False, force=True, allow_outdated=True
    )
    # Assert
    assert (
        result["success"],
        sorted(result["engine_removed"]),
        (project / "compile.sh").exists(),
        (project / "scripts").exists(),
    ) == (True, ["compile.sh", "scripts/shell/modules/cleanup.sh"], False, False)


def test_update_project_preview_lists_but_keeps_the_vendored_engine(tmp_path):
    # Arrange
    project = _legacy_project(tmp_path)
    # Act
    result = update_project(str(project), dry_run=True, allow_outdated=True)
    # Assert
    assert result["engine_removed"] and (project / "compile.sh").is_file()


def test_restamp_version_tex_sets_colophon_version(tmp_path):
    # Arrange
    (tmp_path / "00_shared").mkdir()
    # Act
    _restamp_version_tex(tmp_path, "2.24.0")
    # Assert
    text = (tmp_path / "00_shared" / "scitex_writer_version.tex").read_text()
    assert "\\def\\ScitexWriterVersion{2.24.0}" in text


def test_restamp_version_tex_noop_without_00shared(tmp_path):
    # Arrange
    target = tmp_path / "00_shared" / "scitex_writer_version.tex"
    # Act
    _restamp_version_tex(tmp_path, "2.24.0")
    # Assert
    assert not target.exists()
