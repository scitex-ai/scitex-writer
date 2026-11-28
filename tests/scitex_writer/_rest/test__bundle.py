#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: src/scitex_writer/_rest/_bundle.py

"""Bundle validation refuses unsafe paths, oversize bundles and shell primitives."""

from __future__ import annotations

import base64

import pytest
from scitex_sdk.app.api_exec import ApiProblem
from scitex_sdk.app.api_tier import PROFILES

from scitex_writer._rest._bundle import validate_bundle

PUBLIC = PROFILES["pdf-compile-public"]


def _entry(path, data=b"x"):
    return {"path": path, "content_base64": base64.b64encode(data).decode()}


def _code(files, main="main.tex", limits=None):
    try:
        validate_bundle(files, main, limits)
    except ApiProblem as exc:
        return exc.code
    return None


@pytest.mark.parametrize(
    "path",
    [
        "../main.tex",
        "a/../../main.tex",
        "/etc/passwd.tex",
        "a\\main.tex",
        "a\x00.tex",
        ".latexmkrc.tex",
        "a//main.tex",
        "fig/evil$.png",
    ],
)
def test_an_unsafe_path_is_refused(path):
    # Arrange
    files = [_entry("main.tex"), _entry(path)]
    # Act
    code = _code(files)
    # Assert
    assert code == "writer.invalid_bundle"


@pytest.mark.parametrize("path", ["latexmkrc", "run.sh", "x.lua", "main.TEX.exe"])
def test_an_unlisted_extension_is_refused(path):
    # Arrange
    files = [_entry("main.tex"), _entry(path)]
    # Act
    code = _code(files)
    # Assert
    assert code == "writer.invalid_bundle"


def test_too_many_files_is_a_413_for_the_public_class():
    # Arrange
    files = [_entry(f"s{i}.tex") for i in range(201)]
    # Act
    code = _code(files, main="s0.tex", limits=PUBLIC)
    # Assert
    assert code == "writer.bundle_too_large"


def test_too_many_bytes_is_a_413_for_the_public_class():
    # Arrange
    files = [_entry("main.tex"), _entry("big.dat", b"0" * 20_000_001)]
    # Act
    code = _code(files, limits=PUBLIC)
    # Assert
    assert code == "writer.bundle_too_large"


def test_members_have_a_larger_hard_cap():
    # Arrange
    files = [_entry(f"s{i}.tex") for i in range(201)]
    # Act
    code = _code(files, main="s0.tex")
    # Assert
    assert code is None


@pytest.mark.parametrize(
    "source",
    [
        rb"\immediate\write18{touch /tmp/x}",
        rb"\write18{ls}",
        rb"\directlua{os.execute('ls')}",
        rb"\input|ls",
        rb'\input{"|ls"}',
        rb'\openin\fh="|cat /etc/passwd"',
        rb"\ShellEscape{ls}",
        rb"^^5cwrite18{ls}",
    ],
)
def test_a_program_running_primitive_is_refused(source):
    # Arrange
    files = [_entry("main.tex", source)]
    # Act
    code = _code(files)
    # Assert
    assert code == "writer.forbidden_primitive"


def test_a_tabular_column_spec_is_not_mistaken_for_a_pipe():
    # Arrange
    source = rb"\input{table}\begin{tabular}{|c|c|}a & b\end{tabular}"
    files = [_entry("main.tex", source), _entry("table.tex")]
    # Act
    code = _code(files)
    # Assert
    assert code is None


def test_main_must_be_one_of_the_files():
    # Arrange
    files = [_entry("paper.tex")]
    # Act
    code = _code(files, main="main.tex")
    # Assert
    assert code == "writer.invalid_bundle"


def test_an_unknown_file_key_is_refused():
    # Arrange
    files = [{**_entry("main.tex"), "mode": "0755"}]
    # Act
    code = _code(files)
    # Assert
    assert code == "writer.invalid_bundle"


def test_invalid_base64_is_refused():
    # Arrange
    files = [{"path": "main.tex", "content_base64": "not base64!"}]
    # Act
    code = _code(files)
    # Assert
    assert code == "writer.invalid_bundle"


def test_a_file_used_as_a_directory_is_refused():
    # Arrange
    files = [_entry("main.tex"), _entry("a.tex"), _entry("a.tex/b.tex")]
    # Act
    code = _code(files)
    # Assert
    assert code == "writer.invalid_bundle"


def test_a_valid_bundle_decodes():
    # Arrange
    files = [_entry("main.tex", b"hi"), _entry("fig/a.png", b"\x89PNG")]
    # Act
    out = validate_bundle(files, "main.tex", PUBLIC)
    # Assert
    assert out == [("main.tex", b"hi"), ("fig/a.png", b"\x89PNG")]
