#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_mcp/handlers/test__cleanup.py

"""Tests for the cleanup handler (pure-Python cleanup engine)."""

import pytest

from scitex_writer._mcp.handlers import _cleanup

_CONFIG = (
    "paths:\n"
    '  doc_root_dir: "./01_manuscript"\n'
    '  doc_log_dir: "./01_manuscript/logs"\n'
)


def _seed_project(tmp_path):
    """Seed a minimal manuscript project tree and return (project, doc_root)."""
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "config_manuscript.yaml").write_text(_CONFIG, encoding="utf-8")
    doc_root = tmp_path / "01_manuscript"
    (doc_root / "sub").mkdir(parents=True)
    return tmp_path, doc_root


class TestCleanupErrors:
    def test_invalid_doc_type_returns_actionable_error(self):
        # Arrange
        bad_doc_type = "poster"
        # Act
        result = _cleanup.clean(".", bad_doc_type)
        # Assert
        assert result["success"] is False and "poster" in result["error"]

    def test_missing_project_dir_returns_error_with_hint(self, tmp_path):
        # Arrange
        absent = tmp_path / "nope"
        # Act
        result = _cleanup.clean(str(absent), "manuscript")
        # Assert
        assert result["success"] is False and "not found" in result["error"]

    def test_missing_config_returns_error_with_hint(self, tmp_path):
        # Arrange
        (tmp_path / "01_manuscript").mkdir()
        # Act
        result = _cleanup.clean(str(tmp_path), "manuscript")
        # Assert
        assert result["success"] is False and "Config not found" in result["error"]


class TestCleanupSweeps:
    @pytest.mark.parametrize(
        "name",
        [
            "01_manuscript/contents/discussion_bak.tex",
            "01_manuscript/contents/figures/caption_and_media/02_subakut.tif",
            "01_manuscript/contents/#discussion.tex#",
            "01_manuscript/contents/progress.log",
            "01_manuscript/minutes_of_the_meeting.log",
            "response_v2.tex",
            "supplier_volume.pdf",
        ],
    )
    def test_a_file_of_the_author_stays_whatever_its_name(self, tmp_path, name):
        # Arrange
        project, _ = _seed_project(tmp_path)
        (project / name).parent.mkdir(parents=True, exist_ok=True)
        (project / name).write_text("my work")
        # Act
        _cleanup.clean(str(project), "manuscript")
        # Assert
        assert (project / name).is_file()

    def test_a_file_that_looks_like_an_old_copy_is_named(self, tmp_path):
        # Arrange
        project, doc_root = _seed_project(tmp_path)
        (doc_root / "sub" / "old.bak").write_text("x")
        # Act
        result = _cleanup.clean(str(project), "manuscript")
        # Assert
        assert result["left_in_place"] == ["01_manuscript/sub/old.bak"]

    def test_moves_toplevel_aux_files_to_log_dir(self, tmp_path):
        # Arrange
        project, doc_root = _seed_project(tmp_path)
        (doc_root / "manuscript.aux").write_text("x")
        # Act
        result = _cleanup.clean(str(project), "manuscript")
        # Assert
        assert (doc_root / "logs" / "manuscript.aux").exists() and result["aux_moved"] == 1


class TestCleanupDryRun:
    def test_dry_run_previews_without_moving(self, tmp_path):
        # Arrange
        project, doc_root = _seed_project(tmp_path)
        target = doc_root / "manuscript.log"
        target.write_text("x")
        # Act
        result = _cleanup.clean(str(project), "manuscript", dry_run=True)
        # Assert
        assert result["aux_moved"] == 1 and target.exists()


class TestCleanupRootGuard:
    def test_refuses_when_doc_root_escapes_project_root(self, tmp_path):
        # Arrange
        project = tmp_path / "proj"
        project.mkdir()
        cfg = project / "config"
        cfg.mkdir()
        (cfg / "config_manuscript.yaml").write_text(
            'paths:\n  doc_root_dir: "../outside"\n  doc_log_dir: "./01_manuscript/logs"\n',
            encoding="utf-8",
        )
        outside_bak = tmp_path / "outside" / "keep.bak"
        outside_bak.parent.mkdir()
        outside_bak.write_text("x")
        # Act
        result = _cleanup.clean(str(project), "manuscript")
        # Assert
        assert result["success"] is False and outside_bak.exists()


if __name__ == "__main__":
    import sys

    sys.exit(pytest.main([__file__, "-v"]))

# EOF
