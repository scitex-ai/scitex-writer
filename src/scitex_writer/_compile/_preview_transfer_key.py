"""Fingerprint inputs selected by the legacy preview worker's transfer rules."""

import hashlib
import json
import os
import stat
from pathlib import Path

from ._confine import InputPathRefused
from ._slot_files import (
    COPY_BYTES,
    COPY_FILES,
    COPY_FOLDERS,
    PREAMBLE_SUFFIXES,
    _Copy,
    _opened,
)


def _key(entries):
    return hashlib.sha256(
        json.dumps(sorted(entries), ensure_ascii=True).encode()
    ).hexdigest()


class _ReadOnly(_Copy):
    def __init__(self, source, suffixes):
        super().__init__(
            source,
            Path("/preview-snapshot"),
            suffixes,
            (COPY_FILES, COPY_BYTES, COPY_FOLDERS),
            lambda: None,
        )
        self.entries = []

    def make_folder(self, target):
        pass

    def link(self, path, target):
        try:
            inside = Path(os.path.realpath(path)).relative_to(self.project)
        except ValueError:
            return False
        self.count(files=1)
        relative = target.relative_to(self.target).as_posix()
        self.entries.append(
            (relative, "link", os.path.relpath(self.target / inside, target.parent))
        )
        return True

    def file(self, path, target, linked):
        try:
            reader = _opened(path, self.root)
        except InputPathRefused:
            self.refuse(path)
        with reader:
            info = os.fstat(reader.fileno())
            if not stat.S_ISREG(info.st_mode):
                return
            self.count(files=1, size=info.st_size)
            digest = hashlib.sha256()
            remaining = info.st_size
            while remaining and (block := reader.read(min(remaining, 1024**2))):
                digest.update(block)
                remaining -= len(block)
        self.entries.append(
            (target.relative_to(self.target).as_posix(), "file", digest.hexdigest())
        )


def lookup(source, suffixes=PREAMBLE_SUFFIXES | {".bib"}):
    walker = _ReadOnly(source, suffixes)
    walker.folder(source, walker.target)
    return _key(walker.entries)


def materialized(target):
    entries = []
    for directory, folders, files in os.walk(target):
        for name in (*folders, *files):
            path = Path(directory) / name
            rel = path.relative_to(target).as_posix()
            if path.is_symlink():
                entries.append((rel, "link", str(path.readlink())))
            elif path.is_file():
                with path.open("rb") as stream:
                    entries.append(
                        (rel, "file", hashlib.file_digest(stream, "sha256").hexdigest())
                    )
    return _key(entries)
