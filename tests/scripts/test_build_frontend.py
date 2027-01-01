"""scripts/build_frontend.py: which files of earlier builds go."""

from __future__ import annotations

import importlib.util
import json
import subprocess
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
    names = [
        "assets/index.js",
        "assets/pdf-AAAAAAAA.js",
        "assets/pdf-BBBBBBBB.js",
        "assets/pdf-BBBBBBBB.js.map",
        "js/article-CCCCCCCC.js",
    ]
    for name in names:
        (tmp_path / name).write_text("x")
    # Act
    removed = build.remove_leftovers(tmp_path, {"assets/pdf-AAAAAAAA.js"})
    # Assert
    assert removed == ["assets/pdf-BBBBBBBB.js", "assets/pdf-BBBBBBBB.js.map"]


def test_a_manifest_names_its_files_and_their_source_maps(build, tmp_path):
    # Arrange
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps({"a": {"file": "assets/a.js", "css": ["assets/a.css"]}})
    )
    # Act
    named = build.manifest_files(manifest)
    # Assert
    assert named == {
        "assets/a.js",
        "assets/a.js.map",
        "assets/a.css",
        "assets/a.css.map",
    }


def test_without_a_manifest_nothing_is_named(build, tmp_path):
    # Arrange
    missing = tmp_path / "manifest.json"
    # Act
    named = build.manifest_files(missing)
    # Assert
    assert named == set()


def test_a_normal_rebuild_retains_older_editor_assets(build, tmp_path):
    # Arrange
    assets = tmp_path / "assets"
    assets.mkdir()
    old = assets / "writer-AAAAAAAA.js"
    old.write_text("asset an open editor can still request")

    # Act
    removed = build.finish_assets(tmp_path, tmp_path, {"assets/writer-BBBBBBBB.js"})

    # Assert
    assert (removed, old.is_file()) == ([], True)


@pytest.fixture
def refs(build):
    """The builds that may still be open in somebody's browser."""
    found = build.open_builds(SCRIPT.parents[1])
    if not found:
        pytest.skip("no release tag in this copy of the repository")
    return found


def test_the_page_carries_every_file_of_the_builds_that_may_still_be_open(build, refs):
    # Arrange
    root = SCRIPT.parents[1]
    # Act
    missing = {
        ref: sorted(
            n
            for n in build.build_files(root, ref)
            if not (root / build.STATIC / n).is_file()
        )
        for ref in refs
    }
    # Assert
    assert missing == {ref: [] for ref in refs}


def test_two_builds_in_a_row_keep_the_released_one(build, tmp_path):
    # Arrange: a release, then a build that knew it and one that did not.
    static = tmp_path / build.STATIC
    (static / ".vite").mkdir(parents=True)
    (static / "assets").mkdir()
    released = static / "assets/pdf-AAAAAAAA.js"
    released.write_text("released")
    (static / ".vite/manifest.json").write_text(
        '{"p": {"file": "assets/pdf-AAAAAAAA.js"}}'
    )
    git = ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t"]
    for words in (
        ["init", "-q"],
        ["add", "-A"],
        ["commit", "-qm", "release"],
        ["tag", "v1.0.0"],
    ):
        subprocess.run([*git, *words], check=True)
    build.STILL_OPEN = ()
    # Act
    for name in ("BBBBBBBB", "CCCCCCCC"):
        (static / f"assets/pdf-{name}.js").write_text(name)
        previous = build.manifest_files(static / ".vite/manifest.json")
        new = {f"assets/pdf-{name}.js"}
        (static / ".vite/manifest.json").write_text(
            json.dumps({"p": {"file": min(new)}})
        )
        kept = build.keep_open_builds(tmp_path, static)
        build.remove_leftovers(static, previous | kept | new)
    # Assert
    assert released.read_text() == "released"


def test_the_built_page_names_whose_icons_it_shows(build):
    # Arrange
    built = SCRIPT.parents[1] / build.STATIC
    ours = build.manifest_files(built / ".vite/manifest.json")
    page = [(built / n).read_text(encoding="utf-8") for n in ours if n.endswith(".js")]
    # Act
    named = [
        text
        for text in page
        if "Icons: Font Awesome Free 6.7.2 by Fonticons, Inc." in text
    ]
    # Assert
    assert len(named) == 1 and "CC BY 4.0" in named[0]
