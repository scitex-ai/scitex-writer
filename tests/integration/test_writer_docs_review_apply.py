"""The checks apply_docs_review_patch.py runs before applying a CI docs patch.

A release bumps the version, the vendor check rebuilds the offline docs and
uploads the difference; the helper applies it to the release branch. These
tests pin what it refuses (a patch for another commit, a patch whose bytes do
not match the manifest, a patch touching files outside the docs bundle) and
what it reports as more than a version bump. No mocks: real patch text in
git's format, built the way prepare_docs_update.py writes it.
"""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from apply_docs_review_patch import (  # noqa: E402
    check_patch,
    content_changes,
    paths_outside_bundle,
)

HEAD = "4d3b6bcfcb435d1b01df8f77ef50f1b131043e99"
INDEX = "src/scitex_writer/_sphinx_html/index.html"


def _patch(path, old, new):
    return (
        f"diff --git a/{path} b/{path}\n"
        "index 1111111..2222222 100644\n"
        f"--- a/{path}\n+++ b/{path}\n"
        "@@ -1,3 +1,3 @@\n <html>\n"
        f"-{old}\n+{new}\n </html>\n"
    )


_VERSION_BUMP = _patch(
    INDEX, "<title>SciTeX Writer 2.51.1</title>", "<title>SciTeX Writer 2.51.2</title>"
) + _patch(
    "src/scitex_writer/_sphinx_html/search.html",
    '<script src="_static/documentation_options.js?v=f927341e"></script>',
    '<script src="_static/documentation_options.js?v=cedfbe74"></script>',
)


def _manifest(patch_bytes, base=HEAD):
    return {
        "base_commit": base,
        "patch_sha256": hashlib.sha256(patch_bytes).hexdigest(),
    }


def test_version_bump_has_no_content_changes():
    # Arrange
    patch = _VERSION_BUMP
    # Act
    changes = content_changes(patch)
    # Assert
    assert changes == []


def test_text_change_is_reported():
    # Arrange
    patch = _patch(INDEX, "<p>Install with pip.</p>", "<p>Install with uv.</p>")
    # Act
    changes = content_changes(patch)
    # Assert
    assert changes == ["-<p>Install with pip.</p>", "+<p>Install with uv.</p>"]


def test_file_outside_the_bundle_is_found():
    # Arrange
    patch = _VERSION_BUMP + _patch("pyproject.toml", 'version = "1"', 'version = "2"')
    # Act
    outside = paths_outside_bundle(patch)
    # Assert
    assert outside == ["pyproject.toml"]


def test_patch_for_this_commit_is_accepted():
    # Arrange
    raw = _VERSION_BUMP.encode()
    # Act
    text = check_patch(raw, _manifest(raw), HEAD)
    # Assert
    assert text == _VERSION_BUMP


def test_patch_built_for_another_commit_is_refused():
    # Arrange
    raw = _VERSION_BUMP.encode()
    manifest = _manifest(raw, base="0" * 40)
    # Act
    refuse = pytest.raises(SystemExit, match="was built for")
    # Assert
    with refuse:
        check_patch(raw, manifest, HEAD)


def test_patch_not_matching_its_manifest_is_refused():
    # Arrange
    raw = _VERSION_BUMP.encode()
    manifest = _manifest(b"other bytes")
    # Act
    refuse = pytest.raises(SystemExit, match="SHA-256")
    # Assert
    with refuse:
        check_patch(raw, manifest, HEAD)


def test_patch_touching_files_outside_the_bundle_is_refused():
    # Arrange
    raw = (_VERSION_BUMP + _patch("README.md", "a", "b")).encode()
    manifest = _manifest(raw)
    # Act
    refuse = pytest.raises(SystemExit, match="README.md")
    # Assert
    with refuse:
        check_patch(raw, manifest, HEAD)
