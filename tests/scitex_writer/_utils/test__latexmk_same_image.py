#!/usr/bin/env python3
# File: tests/scitex_writer/_utils/test__latexmk_same_image.py

"""The PDF of the differences is built with the image of the manuscript.

The settings are the template's; the images are empty files.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from scitex_writer._mcp.handlers import _diff_pipeline
from scitex_writer._utils import _latexmk

_REPO = Path(__file__).resolve().parents[3]
_VARIABLE = _latexmk.TEXLIVE_SIF_ENV
_USUAL = "~/.scitex/writer/containers/texlive.sif"
_AS_THE_COMPILE = f"""
source "{_REPO}/config/load_config.sh" manuscript >/dev/null
source "{_REPO}/scripts/shell/modules/container_runtime.src"
_writer_resolve_sif texlive {_VARIABLE} >/dev/null
printf %s "${_VARIABLE}"
"""

needs_yq = pytest.mark.skipif(shutil.which("yq") is None, reason="needs yq")


@pytest.fixture
def place(tmp_path):
    """A paper, a home folder with an image, and two more images."""
    (tmp_path / "home/.scitex/writer/containers").mkdir(parents=True)
    (tmp_path / "home/.scitex/writer/containers/texlive.sif").touch()
    (tmp_path / "paper/config").mkdir(parents=True)
    for name in ("own.sif", "named.sif"):
        (tmp_path / name).touch()
    return tmp_path


def _environment(place, named):
    dropped = ("BASH_ENV", "CONFIG_LOADED", "CONFIG_FILE", _VARIABLE)
    env = {k: v for k, v in os.environ.items() if k not in dropped}
    env.update(
        HOME=str(place / "home"),
        SCITEX_WRITER_PROJECT_ROOT=str(place / "paper"),
        SCITEX_WRITER_LOG_DIR=str(place),
    )
    return env | ({_VARIABLE: str(place / named)} if named else {})


_CASES = [
    ("own.sif", "", "own.sif"),
    ("own.sif", "named.sif", "named.sif"),
    ("own.sif", "typo.sif", "home/.scitex/writer/containers/texlive.sif"),
    ("gone.sif", "", "home/.scitex/writer/containers/texlive.sif"),
    ("", "", "home/.scitex/writer/containers/texlive.sif"),
]


@pytest.mark.parametrize(("own", "named", "used"), _CASES)
def test_the_image_comes_from_variable_settings_home_in_this_order(
    place, own, named, used
):
    # Arrange
    setting = str(place / own) if own else _USUAL
    # Act
    image, _ = _latexmk.find_texlive_image(place, setting, _environment(place, named))
    # Assert
    assert image == place / used


@needs_yq
@pytest.mark.parametrize(("own", "named", "used"), _CASES)
def test_the_compile_takes_the_same_image(place, own, named, used):
    # Arrange
    setting = str(place / own) if own else _USUAL
    text = (_REPO / "config/config_manuscript.yaml").read_text()
    (place / "paper/config/config_manuscript.yaml").write_text(
        text.replace(_USUAL, setting)
    )
    env = _environment(place, named)
    # Act
    done = subprocess.run(
        ["bash", "-c", _AS_THE_COMPILE],
        cwd=place / "paper", env=env, capture_output=True, text=True,
    )  # fmt: skip
    # Assert
    python = str(_latexmk.find_texlive_image(place, setting, env)[0])
    assert [done.stdout, python] == [str(place / used)] * 2, done.stderr


def test_a_variable_without_its_file_is_named(place):
    # Arrange
    env = _environment(place, "typo.sif")
    # Act
    _, said = _latexmk.find_texlive_image(place, _USUAL, env)
    # Assert
    assert said == f"{_VARIABLE} names no file: {place / 'typo.sif'}"


@needs_yq
@pytest.mark.parametrize(
    ("setting", "reported"),
    [
        ("/opt/typo.sif", True),
        ("~/typo.sif", True),
        (_USUAL, False),
        ("./.cache/containers/texlive_container.sif", False),
        ("null", False),
        ("", False),
    ],
)
def test_both_sides_report_a_setting_without_its_file(place, setting, reported):
    # Arrange
    (place / "home/.scitex/writer/containers/texlive.sif").unlink()
    text = (_REPO / "config/config_manuscript.yaml").read_text()
    (place / "paper/config/config_manuscript.yaml").write_text(
        text.replace(_USUAL, setting)
    )
    env = _environment(place, "")
    # Act
    done = subprocess.run(
        ["bash", "-c", _AS_THE_COMPILE],
        cwd=place / "paper", env=env, capture_output=True, text=True,
    )  # fmt: skip
    _, said = _latexmk.find_texlive_image(place / "paper", setting, env)
    # Assert
    words = "paths.texlive_apptainer_sif in the project's settings names no file: "
    assert [words in done.stderr, words in said] == [reported] * 2


def test_on_a_server_the_settings_name_no_image(place):
    # Arrange
    env = _environment(place, "") | {"SCITEX_WRITER_CONFINE_LINKS": "refuse"}
    env.pop("SCITEX_WRITER_LIBRARY_LINK", None)
    # Act
    image, _ = _latexmk.find_texlive_image(place, str(place / "own.sif"), env)
    # Assert
    assert image == place / "home/.scitex/writer/containers/texlive.sif"


def test_a_setting_that_is_no_path_stops_the_build(place):
    # Arrange
    setting = "-x:$(touch marker)"
    # Act
    # Assert
    with pytest.raises(_latexmk.LatexmkUnavailableError, match="not usable"):
        _latexmk.find_texlive_image(place, setting, _environment(place, ""))


@pytest.fixture
def differences(place):
    """Run the diff where TeX is only in a container; the images it started.

    The container program is a stand-in that writes down its arguments.
    """
    if shutil.which("latexdiff") is None:
        pytest.skip("needs latexdiff")
    paper, programs = place / "paper", place / "bin"
    programs.mkdir()
    for name in ("git", "latexdiff"):
        (programs / name).symlink_to(shutil.which(name))
    (programs / "apptainer").write_text(
        f'#!/bin/sh\nfor a; do case "$a" in *.sif) echo "$a" >>"{place}/used" ;; esac; done\nexit 1\n'
    )
    (programs / "apptainer").chmod(0o755)
    text = (_REPO / "config/config_manuscript.yaml").read_text()
    (paper / "config/config_manuscript.yaml").write_text(
        text.replace(_USUAL, str(place / "own.sif"))
    )
    (paper / "01_manuscript").mkdir()
    git = ["git", "-C", str(paper), "-c", "user.name=T", "-c", "user.email=t@example.com"]
    subprocess.run([*git, "init", "-q"], check=True)
    for words in ("First.", "Second."):
        (paper / "01_manuscript/manuscript.tex").write_text(
            f"\\documentclass{{article}}\n\\begin{{document}}\n{words}\n\\end{{document}}\n"
        )
        subprocess.run([*git, "add", "-A"], check=True)
        subprocess.run([*git, "commit", "-q", "-m", words], check=True)
    before = dict(os.environ)
    os.environ.update(HOME=str(place / "home"), PATH=str(programs))
    os.environ.pop(_VARIABLE, None)
    try:
        result = _diff_pipeline.process(str(paper), "manuscript")
    finally:
        os.environ.clear()
        os.environ.update(before)
    return place, result


def test_the_differences_are_built_with_the_image_of_the_settings(differences):
    # Arrange
    place, result = differences
    # Act
    used = place / "used"
    # Assert
    assert used.is_file() and used.read_text() == f"{place}/own.sif\n", result


# EOF
