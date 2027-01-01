#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/integration/test_installed_wheel_makes_a_project.py

"""The built wheel, installed, makes a whole project and asks nobody for it.

The suite runs on a checkout, where the template is at the repository root
anyway. Only the installed wheel shows whether the build put it in, and whether
the links and the right to run survive an installer.
"""

from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

from scitex_writer._project import _template

pytest.importorskip("build", reason="the dev extra brings the builder")

ROOT = Path(__file__).resolve().parents[2]
MAKE = """
import sys
from pathlib import Path
import scitex_writer
from scitex_writer import Writer
assert Path(scitex_writer.__file__).is_relative_to(sys.argv[1]), scitex_writer.__file__
Writer(sys.argv[2], git_strategy="none")
"""


def _run(*command, **options) -> None:
    done = subprocess.run(
        [sys.executable, *map(str, command)], capture_output=True, text=True, **options
    )
    assert done.returncode == 0, (done.stdout + done.stderr)[-3000:]


def _install(wheel: Path, site: Path) -> None:
    """The wheel alone, into *site*; by uv where this Python has no pip."""
    options = ("install", "--no-deps", "--no-index", "--target", site, wheel)
    if importlib.util.find_spec("pip"):
        return _run("-m", "pip", *options)
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("needs pip or uv")
    command = [uv, "pip", options[0], "--python", sys.executable, *options[1:]]
    done = subprocess.run([*map(str, command)], capture_output=True, text=True)
    assert done.returncode == 0, (done.stdout + done.stderr)[-3000:]


@pytest.fixture(scope="module")
def project(tmp_path_factory) -> Path:
    """A project made by the wheel: sdist, wheel, install, no network."""
    work = tmp_path_factory.mktemp("wheel")
    _run("-m", "build", "--outdir", work / "dist", ROOT)
    (wheel,) = (work / "dist").glob("*.whl")
    site = work / "site"
    _install(wheel, site)
    # The wheel first; what it needs may be on PYTHONPATH alone.
    path = os.pathsep.join(filter(None, [str(site), os.environ.get("PYTHONPATH")]))
    env = {**os.environ, "PYTHONPATH": path, "GIT_ALLOW_PROTOCOL": "none"}
    env |= {name: "http://127.0.0.1:9" for name in ("https_proxy", "HTTPS_PROXY")}
    env.pop("SCITEX_WRITER_TEMPLATE_URL", None)
    _run("-c", MAKE, site, work / "paper", env=env, cwd=work)
    return work / "paper"


def _expected() -> dict:
    """Path -> link target, or whether it may be run; the engine stays out."""
    return {
        entry.path: entry.target or entry.mode == _template.SCRIPT
        for entry in _template.template_entries()
        if entry.path != "config/load_config.sh"
    }


def test_the_project_has_every_template_file_link_and_mode(project):
    # Arrange
    expected = _expected()
    # Act
    made = {
        path: os.readlink(project / path)
        if (project / path).is_symlink()
        else os.access(project / path, os.X_OK)
        for path in expected
        if os.path.lexists(project / path)
    }
    # Assert
    assert made == expected


def test_the_files_are_those_of_the_repository(project):
    # Arrange: written anew for every project, see _workspace_files.py.
    own = {"00_shared/scitex_writer_version.tex"}
    paths = [path for path, link in _expected().items() if link in (True, False)]
    # Act
    different = [
        path
        for path in paths
        if (project / path).read_bytes() != (ROOT / path).read_bytes()
    ]
    # Assert
    assert set(different) <= own


#: What a source archive may hold at its top, and where the wheel puts the same.
OWN = {
    *("00_shared", "01_manuscript", "02_supplementary", "03_revision", "config"),
    *("scripts", "src", "compile.sh", "README.md", "CHANGELOG.md", "LICENSE"),
    *("pyproject.toml", ".gitignore"),
}
ENGINE = ("scripts/", "compile.sh", "config/load_config.sh")
MAIL = re.compile(rb"[\w.+%-]{2,}@((?:[\w-]+\.)+[a-z]{2,6})\b")
MAIL_OF_NOBODY = {b"example.com", b"example.org", b"institution.edu", b"scitex.ai"}
HOME = re.compile(rb"/(?:home|Users)/([A-Za-z][\w.-]*)")
#: The account of a container image, and the one inside PDF.js.
HOME_OF_NOBODY = {b"mermaidcli", b"web_user"}


def _in_the_repository(name: str) -> str:
    """Where a file of the wheel lies in the repository."""
    inside = name.removeprefix("scitex_writer/")
    if inside.startswith("_template/"):
        return inside.removeprefix("_template/")
    return inside if inside.startswith(ENGINE) else f"src/{name}"


def _published_files(dist: Path) -> dict:
    """(archive, path in the repository) -> bytes, of the wheel and the source archive."""
    (wheel,), (source,) = dist.glob("*.whl"), dist.glob("*.tar.gz")
    files = {}
    with zipfile.ZipFile(wheel) as inside:
        for name in inside.namelist():
            if ".dist-info/" not in name:
                files["wheel", _in_the_repository(name)] = inside.read(name)
    with tarfile.open(source) as archive:
        for member in filter(tarfile.TarInfo.isfile, archive):
            name = member.name.split("/", 1)[1]
            if name != "PKG-INFO":
                files["source", name] = archive.extractfile(member).read()
    assert len(files) > 2000, "the archives were not read"
    return files


@pytest.fixture(scope="module")
def published(project) -> dict:
    return _published_files(project.parent / "dist")


def test_the_published_files_are_all_tracked(published):
    # Arrange: a draft, a log or settings beside the code are not.
    command = ["git", "-C", str(ROOT), "ls-files", "-z"]
    listed = subprocess.run(command, capture_output=True, text=True, check=True)
    tracked = set(listed.stdout.split("\0"))
    # Act
    others = [(kind, name) for kind, name in published if name not in tracked]
    # Assert
    assert others == []


def test_the_published_files_are_of_the_package(published):
    # Arrange
    tops = {name.split("/")[0] for _, name in published}
    # Act
    others = tops - OWN
    # Assert
    assert others == set()


def test_the_published_files_hold_no_settings_of_a_machine_or_an_agent(published):
    # Arrange
    settings = re.compile(
        r"(^|/)(\.env[^/]*|\.mcp\.json|\.(claude|codex|cursor|agents|scitex|worktrees)"
        r"|CLAUDE[^/]*|AGENTS?\.md|GITIGNORED|HANDOFF[^/]*|[^/]+\.(pid|log|bak|swp))(/|$)",
        re.IGNORECASE,
    )
    # Act
    found = [(kind, name) for kind, name in published if settings.search(name)]
    # Assert
    assert found == []


def test_the_published_files_name_no_mail_address_of_a_person(published):
    # Arrange
    texts = published.items()
    # Act: where, and never the address itself.
    found = {
        place
        for place, data in texts
        for domain in MAIL.findall(data)
        if domain not in MAIL_OF_NOBODY
    }
    # Assert
    assert found == set()


def test_the_published_files_name_no_home_folder_of_a_person(published):
    # Arrange
    texts = published.items()
    # Act
    found = {
        place
        for place, data in texts
        for account in HOME.findall(data)
        if account not in HOME_OF_NOBODY
    }
    # Assert
    assert found == set()


def test_the_project_holds_no_settings_of_a_shell(project):
    # Arrange
    own = "/.git/"
    # Act
    settings = [str(p) for p in project.rglob(".env*") if own not in str(p)]
    # Assert
    assert settings == []


# EOF
