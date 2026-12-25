#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/migration/_zip_files.py

"""Unpack a ZIP that comes from a stranger, or refuse it in one sentence.

Only ordinary files with plain relative names are written, below one empty
folder. Everything is checked before the first byte is written, and the bytes
are counted again while they are written: what a ZIP says about itself is not
trusted. Nothing in it is ever run.
"""

from __future__ import annotations

import lzma
import stat
import unicodedata
import zipfile
import zlib
from pathlib import Path, PurePosixPath
from typing import BinaryIO, Union

__all__ = [
    "MAX_FILES",
    "MAX_UNPACKED_BYTES",
    "MAX_ZIP_BYTES",
    "ZipRefused",
    "unpack",
]

MAX_ZIP_BYTES = 50 * 1024 * 1024
MAX_UNPACKED_BYTES = 200 * 1024 * 1024
MAX_FILES = 2000

_MB = 1024 * 1024
_CHUNK = 1024 * 1024
_MAX_NAME_BYTES = 255

#: Code -> what the person reads. The page has the same codes in Japanese.
REFUSALS = {
    "zip_broken": "This file is not a ZIP, or it is damaged.",
    "zip_encrypted": "This ZIP has a password. Make one without a password.",
    "zip_unsafe_path": (
        "This ZIP has a file that would land outside your project: {name}"
    ),
    "zip_link": "This ZIP has a link in place of a file: {name}",
    "zip_twice": "This ZIP has two files with the same name: {name}",
    "zip_too_many": "This ZIP has more than {limit} files.",
    "zip_too_large": "This file is larger than {limit} MB.",
    "zip_unpacks_too_large": "Unpacked, this file is larger than {limit} MB.",
    "no_paper": (
        "No LaTeX paper was found: no .tex file here has \\documentclass."
    ),
    "not_there": "This file is not in your project.",
    "paper_type": "Choose a {kinds} file.",
    "word_broken": (
        "This Word file cannot be read. Save it in Word as .docx, without a password."
    ),
    "word_empty": "This Word file has no text.",
    "text_too_large": "The text of this paper is too long to bring in.",
}


class ZipRefused(ValueError):
    """The ZIP is not brought in; ``code`` and ``values`` say why."""

    def __init__(self, code: str, **values):
        self.code = code
        self.values = {name: str(value) for name, value in values.items()}
        super().__init__(REFUSALS[code].format(**self.values))


def _shown(name) -> str:
    """A name out of the ZIP, short and without control characters."""
    plain = "".join(ch if ch.isprintable() else "?" for ch in str(name))
    return plain if len(plain) <= 80 else plain[:77] + "..."


def _relative_name(info: zipfile.ZipInfo) -> PurePosixPath:
    """The path of a member below the target folder."""
    raw = info.orig_filename
    path = PurePosixPath(raw)
    if (
        not path.parts
        or "\x00" in raw
        or "\\" in raw
        or path.is_absolute()
        or ".." in path.parts
        or path.parts[0].endswith(":")
    ):
        raise ZipRefused("zip_unsafe_path", name=_shown(raw))
    name = PurePosixPath(unicodedata.normalize("NFC", path.as_posix()))
    if any(len(part.encode()) > _MAX_NAME_BYTES for part in name.parts):
        raise ZipRefused("zip_broken")
    return name


def _is_ordinary(info: zipfile.ZipInfo) -> bool:
    """False for a link, a device, a pipe. ZIPs made on Windows say nothing."""
    return stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG, stat.S_IFDIR)


def _checked_members(archive: zipfile.ZipFile) -> list:
    members, seen = [], set()
    infos = archive.infolist()
    if len(infos) > MAX_FILES:
        raise ZipRefused("zip_too_many", limit=MAX_FILES)
    if sum(info.file_size for info in infos) > MAX_UNPACKED_BYTES:
        raise ZipRefused("zip_unpacks_too_large", limit=MAX_UNPACKED_BYTES // _MB)
    for info in infos:
        name = _relative_name(info)
        if not _is_ordinary(info):
            raise ZipRefused("zip_link", name=_shown(name))
        if info.flag_bits & 0x1:
            raise ZipRefused("zip_encrypted")
        if info.is_dir():
            continue
        if str(name) in seen:
            raise ZipRefused("zip_twice", name=_shown(name))
        seen.add(str(name))
        # What macOS adds is no part of the paper.
        if name.parts[0] != "__MACOSX" and name.name != ".DS_Store":
            members.append((info, name))
    return members


def unpack(source: Union[str, Path, BinaryIO], target: Path) -> Path:
    """Unpack ``source`` below the empty folder ``target``.

    Returns the folder the paper is in: ``target``, or the one folder that
    holds everything. Raises :class:`ZipRefused`.
    """
    target = Path(target).resolve()
    left = MAX_UNPACKED_BYTES
    try:
        with zipfile.ZipFile(source) as archive:
            for info, name in _checked_members(archive):
                place = target / name
                place.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as packed, place.open("xb") as out:
                    while chunk := packed.read(_CHUNK):
                        left -= len(chunk)
                        if left < 0:
                            raise ZipRefused(
                                "zip_unpacks_too_large",
                                limit=MAX_UNPACKED_BYTES // _MB,
                            )
                        out.write(chunk)
    except (
        zipfile.BadZipFile,
        zlib.error,
        lzma.LZMAError,
        EOFError,
        NotImplementedError,  # a compression this Python does not know
        FileExistsError,  # "a" and "a/b"
        NotADirectoryError,
        UnicodeError,
    ) as error:
        raise ZipRefused("zip_broken") from error
    top = list(target.iterdir())
    if len(top) == 1 and top[0].is_dir():
        return top[0]
    return target


# EOF
