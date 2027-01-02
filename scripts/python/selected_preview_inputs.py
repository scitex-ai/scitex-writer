"""Capture preview inputs within a byte budget and replay their recorded contents."""

import hashlib
import json
import os
import stat
from pathlib import Path

from scitex_writer._compile._slot_files import _opened


class Inputs:
    def __init__(self, root, *, max_bytes=1024 * 1024, max_entries=256):
        self.root = root
        self.remaining = max_bytes
        self.max_entries = max_entries
        self.files = {}
        self.probes = {}
        self.listings = {}
        self.links = {}

    def _check_count(self):
        if (
            len(self.files.keys() | self.probes.keys() | self.links.keys())
            + sum(1 + len(names) for names in self.listings.values())
            > self.max_entries
        ):
            raise ValueError("preview input count exceeded")

    def _name(self, path):
        rel = path.relative_to(self.root)
        if ".." in rel.parts:
            raise ValueError("invalid preview path")
        return rel

    def read(self, path, *, errors="strict"):
        rel = self._name(path)
        if rel not in self.files:
            try:
                with _opened(path, self.root) as stream:
                    if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                        raise ValueError("expected a regular preview file")
                    data = stream.read(self.remaining + 1)
            except (FileNotFoundError, NotADirectoryError):
                data = None
            if data is not None:
                self.remaining -= len(data)
                if self.remaining < 0:
                    raise ValueError("preview input size exceeded")
            self.files[rel] = data
            self._check_count()
        data = self.files[rel]
        if data is None:
            raise FileNotFoundError(path)
        return (
            data.decode("utf-8", errors=errors)
            .replace("\r\n", "\n")
            .replace("\r", "\n")
        )

    def consider(self, path, present):
        rel = self._name(path)
        self.probes[rel] = present
        if present:
            for parent in tuple(reversed(rel.parents))[1:] + (rel,):
                node = self.root / parent
                if node.is_symlink():
                    destination = node.resolve(strict=True).relative_to(self.root)
                    old = self.links.setdefault(parent, destination)
                    if old != destination:
                        raise ValueError("preview link changed during capture")
                    break
        self._check_count()

    def sections(self, folder):
        rel = self._name(folder)
        if rel not in self.listings:
            names = []
            try:
                with os.scandir(folder) as entries:
                    for index, entry in enumerate(entries, 1):
                        if index > self.max_entries:
                            raise ValueError(
                                "preview section directory entry count exceeded"
                            )
                        if entry.name.endswith(".tex"):
                            names.append(entry.name)
            except (FileNotFoundError, NotADirectoryError):
                pass
            self.listings[rel] = tuple(sorted(names))
            self._check_count()
        return [folder / name for name in self.listings[rel]]

    def stage(self, root):
        for name, data in self.files.items():
            if data is not None:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
        for source, destination in self.links.items():
            target = root / destination
            if target.exists():
                path = root / source
                path.parent.mkdir(parents=True, exist_ok=True)
                path.symlink_to(os.path.relpath(target, path.parent), target.is_dir())

    def key(self):
        entries = [
            (str(path), None if data is None else hashlib.sha256(data).hexdigest())
            for path, data in sorted(self.files.items())
        ]
        listings = [(str(path), names) for path, names in sorted(self.listings.items())]
        links = [
            (str(source), str(target)) for source, target in sorted(self.links.items())
        ]
        return hashlib.sha256(
            json.dumps(
                [
                    entries,
                    listings,
                    links,
                    sorted(
                        (str(path), present) for path, present in self.probes.items()
                    ),
                ]
            ).encode()
        ).hexdigest()
