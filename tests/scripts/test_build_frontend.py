"""scripts/build_frontend.py: which files of earlier builds go."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/build_frontend.py"


@pytest.fixture
def build():
    spec = importlib.util.spec_from_file_location("build_frontend", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_only_hashed_files_outside_the_kept_builds_are_removed(build, tmp_path):
    # Arrange
    (tmp_path / "assets").mkdir()
    (tmp_path / "js").mkdir()
    names = ["assets/index.js", "assets/pdf-AAAAAAAA.js", "assets/pdf-BBBBBBBB.js",
             "assets/pdf-BBBBBBBB.js.map", "js/article-CCCCCCCC.js"]
    for name in names:
        (tmp_path / name).write_text("x")
    # Act
    removed = build.remove_leftovers(tmp_path, {"assets/pdf-AAAAAAAA.js"})
    # Assert
    assert removed == ["assets/pdf-BBBBBBBB.js", "assets/pdf-BBBBBBBB.js.map"]


def test_a_manifest_names_its_files_and_their_source_maps(build, tmp_path):
    # Arrange
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"a": {"file": "assets/a.js", "css": ["assets/a.css"]}}))
    # Act
    named = build.manifest_files(manifest)
    # Assert
    assert named == {"assets/a.js", "assets/a.js.map", "assets/a.css", "assets/a.css.map"}


def test_without_a_manifest_nothing_is_named(build, tmp_path):
    # Arrange
    missing = tmp_path / "manifest.json"
    # Act
    named = build.manifest_files(missing)
    # Assert
    assert named == set()
