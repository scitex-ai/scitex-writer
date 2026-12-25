#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/migration/test__zip_files.py

"""A ZIP from a stranger is unpacked below its folder, or refused with a reason."""

import io
import stat
import zipfile

import pytest

from scitex_writer.migration import _zip_files
from scitex_writer.migration._zip_files import ZipRefused, unpack


def _zip(*members) -> io.BytesIO:
    """Members are ``(name or ZipInfo, text)``."""
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in members:
            archive.writestr(name, text)
    stream.seek(0)
    return stream


def _code_of(source, target) -> str:
    target.mkdir()
    try:
        unpack(source, target)
    except ZipRefused as refused:
        return refused.code
    return "unpacked"


def _link(name: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name)
    info.create_system = 3
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    return info


def _refusal(read, *arguments) -> ZipRefused:
    """What ``read`` refuses with."""
    try:
        read(*arguments)
    except ZipRefused as refused:
        return refused
    raise AssertionError("not refused")


@pytest.mark.parametrize(
    "name", ["../evil.tex", "a/../../evil.tex", "/etc/evil.tex", "C:/evil.tex"]
)
def test_a_path_out_of_the_target_is_refused(tmp_path, name):
    # Arrange
    source = _zip(("main.tex", "x"), (name, "evil"))
    # Act
    code = _code_of(source, tmp_path / "in")
    # Assert
    assert code == "zip_unsafe_path"


def test_nothing_is_written_when_one_member_is_refused(tmp_path):
    # Arrange
    source = _zip(("main.tex", "x"), ("../evil.tex", "evil"))
    # Act
    _code_of(source, tmp_path / "in")
    # Assert
    assert [p.name for p in tmp_path.rglob("*")] == ["in"]


def test_a_link_is_refused(tmp_path):
    # Arrange
    source = _zip((_link("figures"), "/etc"))
    # Act
    code = _code_of(source, tmp_path / "in")
    # Assert
    assert code == "zip_link"


def test_too_many_files_are_refused(tmp_path):
    # Arrange
    source = _zip(*((f"{n}.txt", "") for n in range(_zip_files.MAX_FILES + 1)))
    # Act
    code = _code_of(source, tmp_path / "in")
    # Assert
    assert code == "zip_too_many"


def test_files_that_unpack_too_large_are_refused(tmp_path):
    # Arrange
    big = b"0" * (_zip_files.MAX_UNPACKED_BYTES // 4 + 1)
    source = _zip(*((f"{n}.txt", big) for n in range(4)))
    # Act
    code = _code_of(source, tmp_path / "in")
    # Assert
    assert code == "zip_unpacks_too_large"


def test_a_zip_with_a_password_is_refused(tmp_path):
    # Arrange: the flag of an encrypted member, in both headers of the ZIP.
    data = bytearray(_zip(("main.tex", "x")).getvalue())
    data[data.index(b"PK\x03\x04") + 6] |= 1
    data[data.index(b"PK\x01\x02") + 8] |= 1
    # Act
    code = _code_of(io.BytesIO(bytes(data)), tmp_path / "in")
    # Assert
    assert code == "zip_encrypted"


def test_a_file_that_is_no_zip_is_refused(tmp_path):
    # Arrange
    source = io.BytesIO(b"%PDF-1.5 not a zip")
    # Act
    code = _code_of(source, tmp_path / "in")
    # Assert
    assert code == "zip_broken"


def test_a_zip_with_changed_bytes_is_refused(tmp_path):
    # Arrange
    data = bytearray(_zip(("main.tex", "hello " * 50)).getvalue())
    data[40] ^= 0xFF
    # Act
    code = _code_of(io.BytesIO(bytes(data)), tmp_path / "in")
    # Assert
    assert code == "zip_broken"


def test_a_name_that_is_a_file_and_a_folder_is_refused(tmp_path):
    # Arrange
    source = _zip(("a", "file"), ("a/b", "below"))
    # Act
    code = _code_of(source, tmp_path / "in")
    # Assert
    assert code == "zip_broken"


def test_the_one_folder_around_everything_is_left_out(tmp_path):
    # Arrange
    source = _zip(("paper/main.tex", "x"), ("__MACOSX/paper/._main.tex", "x"))
    # Act
    folder = unpack(source, tmp_path)
    # Assert
    assert folder == (tmp_path / "paper").resolve()


def test_the_reason_is_one_sentence_with_the_name(tmp_path):
    # Arrange
    source = _zip(("../evil.tex", "evil"))
    # Act
    refused = _refusal(unpack, source, tmp_path)
    # Assert
    assert str(refused).endswith("outside your project: ../evil.tex")


# EOF
