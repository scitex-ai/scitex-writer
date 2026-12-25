#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/shell/test_compile_options_accepted.py

"""Every option the Python layer passes is known to the compile script.

An unknown option makes a compile script print its help and exit 0 without
building a PDF. The runner passed ``--figs`` to ``compile_supplementary.sh``,
which does not know it. The scripts' own ``parse_arguments`` runs here, cut out of the
real file, so no LaTeX is needed.
"""

import subprocess
from pathlib import Path

import pytest

_SHELL = Path(__file__).resolve().parents[3] / "scripts" / "shell"

_COMMON = ("--no_figs", "--no_tables", "--draft", "--dark_mode")
_VOLUME = ("--quiet", "--verbose")
_IMAGES = ("--ppt2tif", "--crop_tif")
_OPTIONS = {
    "manuscript": (*_COMMON, *_VOLUME, *_IMAGES, "--no_diff", "--force"),
    "supplementary": (*_COMMON, *_VOLUME, *_IMAGES, "--no_diff"),
    "revision": (*_COMMON, *_VOLUME),
}


def _parse(doc_type: str, option: str) -> subprocess.CompletedProcess:
    script = _SHELL / f"compile_{doc_type}.sh"
    code = (
        f"eval \"$(sed -n '/^parse_arguments() {{/,/^}}/p' '{script}')\"\n"
        "usage() { exit 9; }\n"
        'parse_arguments "$1" && echo accepted\n'
    )
    return subprocess.run(
        ["bash", "-c", code, "bash", option], capture_output=True, text=True
    )


@pytest.mark.parametrize(
    "doc_type,option",
    [(doc_type, option) for doc_type, opts in _OPTIONS.items() for option in opts],
)
def test_script_accepts_the_option(doc_type, option):
    # Arrange
    expected = "accepted\n"
    # Act
    result = _parse(doc_type, option)
    # Assert
    assert result.stdout == expected


@pytest.mark.parametrize("doc_type", sorted(_OPTIONS))
def test_script_refuses_an_unknown_option(doc_type):
    # Arrange
    option = "--no-such-option"
    # Act
    result = _parse(doc_type, option)
    # Assert
    assert result.stdout != "accepted\n"


# EOF
