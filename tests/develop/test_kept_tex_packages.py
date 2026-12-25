#!/usr/bin/env python3
# File: tests/develop/test_kept_tex_packages.py

"""TeX packages kept between CI runs are checked, and only a test job reads them."""

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
_SCRIPT = _REPO / ".github/ci/checked_debs.sh"
_WORKFLOWS = _REPO / ".github/workflows"

needs_apt = pytest.mark.skipif(
    not (shutil.which("apt-get") and shutil.which("dpkg-deb")), reason="needs apt"
)


@pytest.fixture
def archive(tmp_path):
    """A small package archive with one package, and apt settings that know only it."""
    source = tmp_path / "source/DEBIAN"
    source.mkdir(parents=True)
    control = "Package: stxw-sample\nVersion: 1.0\nArchitecture: all\n"
    control += "Maintainer: T <t@example.com>\nDescription: sample\n"
    (source / "control").write_text(control)
    shelf, name = tmp_path / "shelf", "stxw-sample_1.0_all.deb"
    shelf.mkdir()
    subprocess.run(
        ["dpkg-deb", "--root-owner-group", "--build", source.parent, shelf / name],
        check=True, capture_output=True,
    )  # fmt: skip
    data = (shelf / name).read_bytes()
    (shelf / "Packages").write_text(
        f"{control}Filename: ./{name}\nSize: {len(data)}\n"
        f"SHA256: {hashlib.sha256(data).hexdigest()}\n"
    )
    for folder in ("state/lists/partial", "cache/archives/partial", "parts", "kept"):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "sources.list").write_text(f"deb [trusted=yes] file:{shelf} ./\n")
    (tmp_path / "status").touch()
    (tmp_path / "apt.conf").write_text(
        f'''Dir::State "{tmp_path}/state";
Dir::State::status "{tmp_path}/status";
Dir::Cache "{tmp_path}/cache";
Dir::Etc::sourcelist "{tmp_path}/sources.list";
Dir::Etc::sourceparts "{tmp_path}/parts";
APT::Sandbox::User "";
'''
    )
    env = {**os.environ, "APT_CONFIG": str(tmp_path / "apt.conf")}
    subprocess.run(["apt-get", "update"], env=env, check=True, capture_output=True)
    return shelf / name, tmp_path / "kept", env


def _check(kept, env):
    subprocess.run(["bash", _SCRIPT, kept, "stxw-sample"], env=env, check=True)
    return [file.name for file in kept.glob("*.deb")]


@needs_apt
def test_the_right_package_file_is_kept(archive):
    # Arrange
    package, kept, env = archive
    shutil.copy(package, kept)
    # Act
    left = _check(kept, env)
    # Assert
    assert left == [package.name]


@needs_apt
def test_a_changed_file_of_the_same_size_is_removed(archive):
    # Arrange
    package, kept, env = archive
    data = bytearray(package.read_bytes())
    data[-1] ^= 1
    (kept / package.name).write_bytes(data)
    # Act
    left = _check(kept, env)
    # Assert
    assert left == []


@needs_apt
def test_a_file_nobody_asked_for_is_removed(archive):
    # Arrange
    package, kept, env = archive
    shutil.copy(package, kept / "other_1.0_all.deb")
    # Act
    left = _check(kept, env)
    # Assert
    assert left == []


def test_only_the_tex_tests_read_kept_files():
    # Arrange
    files = sorted(_WORKFLOWS.glob("*.y*ml"))
    # Act
    readers = [f.name for f in files if "actions/cache" in f.read_text(encoding="utf-8")]
    # Assert
    assert readers == ["latex-tests.yml"]


# EOF
