#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_slot_files.py

"""Files on their way into a compile slot, and back.

In: a link inside the workspace stays a link (the engine writes one name and
reads the other: ``contents/bibliography.bib``, ``contents/latex_styles``); one
to a file elsewhere in the project becomes that file; one that leads out of the
project refuses the compile. A link to a FOLDER elsewhere in the project is left
out, and the log says so: no paper reads one, and a few that lead to each other
would become any number of folders. ``.git`` stays out. Every file is checked by
where it really is AFTER it was opened: the project's owner may exchange files
while they are copied.

Back: what a compile made is data from a stranger. It is written into the
workspace only as regular files, by plain relative names, never through a link,
and never over a file that changed while the compile ran.
"""

from __future__ import annotations

import filecmp
import os
import secrets
import shutil
import stat
from pathlib import Path
from typing import Optional

from ._confine import (
    CONFINE_LINKS_ENV,
    InputPathRefused,
    confinement_root,
    outside_target,
)
from ._slot_words import SLOT_EXPLANATIONS, TOO_LARGE
from ._slot_worker import MAX_DEPTH, MAX_FILES

#: What is copied into a slot at most (its /tmp holds it and all it makes).
COPY_FILES = 20_000
COPY_BYTES = 400 * 1024**2
#: The largest paper workspace known to us has 832 folders.
COPY_FOLDERS = 5_000
#: Folders of a workspace no compile reads: history, and copies of results.
LEFT_OUT = frozenset({".git", ".preview", "archive", "node_modules", "__pycache__"})
#: What the preamble of a preview is made of.
PREAMBLE_SUFFIXES = frozenset({".tex", ".sty", ".cls", ".def", ".cfg", ".yaml"})


class SlotUnavailable(RuntimeError):
    """No slot took the compile, or one gave no usable answer; ``reason`` says."""

    def __init__(self, reason: str, detail: str = ""):
        self.reason = reason
        title, next_step = SLOT_EXPLANATIONS[reason]
        super().__init__(f"{title}. {next_step}." + (f" ({detail})" if detail else ""))


def _state(info) -> tuple:
    return info.st_size, info.st_mtime_ns


def _opened(path: Path, root: Path):
    """*path* opened for reading; ``InputPathRefused`` if that led out of *root*."""
    reader = os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK), "rb")
    real = os.readlink(f"/proc/self/fd/{reader.fileno()}")
    if real.endswith(" (deleted)") or outside_target(real, root) is not None:
        reader.close()
        raise InputPathRefused([path.name])
    return reader


class _Copy:
    """One copy of a workspace, its limits and what was seen of the files."""

    def __init__(
        self, project: Path, target: Path, suffixes: Optional[frozenset], limits, beat
    ):
        self.beat = beat
        self.left_out: list = []
        self.project, self.target, self.suffixes = project, target, suffixes
        self.max_files, self.max_bytes, self.max_folders = limits
        # Strict whatever this machine allows a person's own compiles.
        self.root = confinement_root(
            project, {**os.environ, CONFINE_LINKS_ENV: "refuse"}
        )
        self.state: dict = {}
        self.staged_targets: set[Path] = set()
        self.bytes = self.files = self.folders = 0

    def refuse(self, path: Path):
        shown = path.relative_to(self.project)
        raise InputPathRefused([f"{shown} is a link out of the project"])

    def count(self, *, files: int = 0, size: int = 0, folders: int = 0) -> None:
        """One more thing to make in the slot; refuses the first one too many."""
        self.beat()
        self.files, self.bytes = self.files + files, self.bytes + size
        self.folders += folders
        if self.files > self.max_files or self.bytes > self.max_bytes:
            limit = f"{self.max_files} files and {self.max_bytes // 1024**2} MB"
            raise SlotUnavailable(TOO_LARGE, f"the limit is {limit}")
        if self.folders > self.max_folders:
            raise SlotUnavailable(TOO_LARGE, f"the limit is {self.max_folders} folders")

    def folder(self, source: Path, target: Path, depth: int = 0) -> None:
        if depth > MAX_DEPTH:
            shown = f"folders in folders, more than {MAX_DEPTH} deep"
            raise SlotUnavailable(TOO_LARGE, shown)
        for entry in sorted(os.scandir(source), key=lambda e: e.name):
            if entry.name in LEFT_OUT:
                continue
            path = Path(entry.path)
            wanted = self.suffixes is None or path.suffix.lower() in self.suffixes
            if entry.is_symlink():
                if not wanted and not path.is_dir():
                    continue
                if self.link(path, target / entry.name):
                    continue
                if not path.exists():
                    continue  # leads nowhere: the engine reports what misses it
                if outside_target(path, self.root) is not None:
                    self.refuse(path)
                if path.is_dir():
                    self.left_out.append(path.relative_to(self.project).as_posix())
                    continue
            try:
                # A folder exchanged for a link meanwhile is no folder here.
                if entry.is_dir(follow_symlinks=False) and not path.is_symlink():
                    self.count(folders=1)
                    (target / entry.name).mkdir(mode=0o755)
                    self.folder(path, target / entry.name, depth + 1)
                elif stat.S_ISREG(path.stat().st_mode) and wanted:
                    self.file(path, target / entry.name, entry.is_symlink())
            except FileNotFoundError:
                continue  # removed while this was copied

    def link(self, path: Path, target: Path) -> bool:
        """Make the same link in the copy, when it stays in the workspace."""
        try:
            inside = Path(os.path.realpath(path)).relative_to(self.project)
        except ValueError:
            return False
        self.count(files=1)
        os.symlink(os.path.relpath(self.target / inside, target.parent), target)
        return True

    def staged_file(self, path: Path, base: Path, name: str) -> None:
        """Copy a staged file to a canonical name inside the private payload."""
        parts = plain_name(name)
        if not parts or LEFT_OUT.intersection(parts):
            raise InputPathRefused([name])
        base = base.resolve(strict=True)
        try:
            # The copied workspace may have an internal directory link.
            # Resolve it inside the payload, then write by the real path.
            parent = base.joinpath(*parts[:-1]).resolve()
            relative = parent.relative_to(base)
        except (OSError, RuntimeError, ValueError) as error:
            raise InputPathRefused([name]) from error
        if LEFT_OUT.intersection(relative.parts):
            raise InputPathRefused([name])
        if max(len(parts) - 1, len(relative.parts)) > MAX_DEPTH:
            raise SlotUnavailable(TOO_LARGE, f"folders more than {MAX_DEPTH} deep")
        folder = base
        for dirname in relative.parts:
            folder /= dirname
            if folder.exists() and not folder.is_dir():
                raise InputPathRefused([name])
            if not folder.exists():
                self.count(folders=1)
                folder.mkdir(mode=0o755)
        target = folder / parts[-1]
        if target.is_symlink():
            raise InputPathRefused([name])
        if target.exists():
            if target in self.staged_targets and filecmp.cmp(path, target, shallow=False):
                return
            raise InputPathRefused([name])
        with path.open("rb") as reader:
            info = os.fstat(reader.fileno())
            self.write_file(reader, info, target)
        self.staged_targets.add(target)

    def file(self, path: Path, target: Path, linked: bool) -> None:
        try:
            reader = _opened(path, self.root)
        except InputPathRefused:
            self.refuse(path)
        with reader:
            info = os.fstat(reader.fileno())
            if not stat.S_ISREG(info.st_mode):
                return
            self.write_file(reader, info, target)
        # The engine compares ages to see what it need not make again.
        os.utime(target, ns=(info.st_atime_ns, info.st_mtime_ns))
        if not linked:
            self.state[path.relative_to(self.project).as_posix()] = _state(info)

    def write_file(self, reader, info, target: Path) -> None:
        self.count(files=1, size=info.st_size)
        with target.open("xb") as writer:
            left = info.st_size  # no more than was counted, should it grow
            while left > 0 and (chunk := reader.read(min(left, 1024**2))):
                writer.write(chunk)
                left -= len(chunk)
                self.beat()
        os.chmod(target, 0o644)


def copy_in(
    project: Path,
    target: Path,
    suffixes: Optional[frozenset] = None,
    limits: tuple = (COPY_FILES, COPY_BYTES, COPY_FOLDERS),
    beat=lambda: None,
    notes: Optional[list] = None,
) -> dict:
    """Copy the workspace to *target*; ``{relative path: state}`` of its files.

    *suffixes* takes only files with one of these endings, *limits* is
    ``(files, bytes, folders)``, *beat* is called while it copies, *notes* takes
    what was left out, in words. Raises ``InputPathRefused`` for a link out of
    the project around the workspace and :class:`SlotUnavailable` for a project
    over the limits.
    """
    target.mkdir(mode=0o755)
    copy = _Copy(project, target, suffixes, limits, beat)
    copy.folder(project, target)
    if copy.left_out and notes is not None:
        shown = ", ".join(copy.left_out[:5])
        more = len(copy.left_out) - 5
        notes.append(
            f"Left out, for a link to a folder is not followed here: {shown}"
            + (f" and {more} more" if more > 0 else "")
            + ". If the paper needs it, put the folder itself there."
        )
    return copy.state


def copy_preview_in(
    project: Optional[Path],
    target: Path,
    snippet: Path,
    build: Path,
    staged: dict[str, Path],
    explicit: tuple[str, ...],
    beat,
) -> None:
    """Stage all preview inputs within one transfer budget."""
    copy = _Copy(
        project or build,
        target,
        PREAMBLE_SUFFIXES,
        (COPY_FILES, COPY_BYTES, COPY_FOLDERS),
        beat,
    )
    if project is not None:
        target.mkdir(mode=0o755)
        copy.folder(project, target)
    snippet.mkdir()
    copy.staged_file(build / "body.tex", snippet, "body.tex")
    provided = {f"figures/{name}" for name in explicit}
    for name in sorted(provided):
        copy.staged_file(build / name, snippet, name)
    for name, path in staged.items():
        if name in provided:
            continue
        # The worker applies the explicit-figure naming rules to the snippet.
        # Workspace pictures keep their original names in the project payload.
        copy.staged_file(path, target, name)
    readable(snippet)


def readable(folder: Path) -> None:
    """Let the engine, which is another user, read what is below *folder*."""
    os.chmod(folder, 0o755)
    for root, names, files in os.walk(folder):
        for entry in names:
            os.chmod(os.path.join(root, entry), 0o755)
        for entry in files:
            os.chmod(os.path.join(root, entry), 0o644)


def read_text(path: Path, limit: int = 32 * 1024**2) -> str:
    """A small file of a slot, never through a link."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as reader:
        return reader.read(limit).decode("utf-8", "replace")


def plain_name(name) -> Optional[tuple]:
    """The parts of a relative path that stays below its folder, else None."""
    if not isinstance(name, str) or not name or "\0" in name or name.startswith("/"):
        return None
    parts = tuple(name.split("/"))
    if any(part in ("", ".", "..") or part.lower() == ".git" for part in parts):
        return None
    return parts


def take_back(
    project: Path, source: Path, answer: dict, before: dict, beat=lambda: None
) -> list:
    """Write the returned files into the workspace; what was left out, in words."""
    notes = [str(answer["note"])] if answer.get("note") else []
    files = answer.get("files")
    kept = 0
    for item in files[:MAX_FILES] if isinstance(files, list) else ():
        parts = plain_name(item.get("path")) if isinstance(item, dict) else None
        if parts is None:
            continue
        beat()
        if not write_back(project, parts, source.joinpath(*parts), before):
            kept += 1
    if kept:
        notes.append(
            f"{kept} file(s) changed while the paper was compiled, or lie behind a "
            "link; they were left as they are."
        )
    return notes


def write_back(project: Path, parts: tuple, source: Path, before: dict) -> bool:
    """Replace one file of the workspace, opening no folder through a link.

    False when the user's own version was kept. A name that is a link stays one:
    what it leads to is given back by its own name, or is not the paper's.
    """
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    folder = os.open(project, flags)
    try:
        if os.readlink(f"/proc/self/fd/{folder}") != str(project):
            return False  # a folder above it was exchanged for a link
        for part in parts[:-1]:
            try:
                os.mkdir(part, 0o755, dir_fd=folder)
            except FileExistsError:
                pass
            inner = os.open(part, flags, dir_fd=folder)
            os.close(folder)
            folder = inner
        name = parts[-1]
        try:
            now = os.stat(name, dir_fd=folder, follow_symlinks=False)
        except FileNotFoundError:
            now = None
        if now is not None and stat.S_ISLNK(now.st_mode):
            return True
        known = before.get("/".join(parts))
        if now is not None and (not stat.S_ISREG(now.st_mode) or known != _state(now)):
            return False
        if now is None and known is not None:
            return False  # deleted by the user meanwhile
        mode = stat.S_IMODE(now.st_mode) if now is not None else 0o644
        with open(os.open(source, os.O_RDONLY | os.O_NOFOLLOW), "rb") as reader:
            _replace(folder, name, mode, reader)
        return True
    except OSError:
        return False
    finally:
        os.close(folder)


def _replace(folder: int, name: str, mode: int, reader) -> None:
    """Write *reader* as *name* in one step."""
    temp = f".{secrets.token_hex(8)}.new"
    made = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode, dir_fd=folder)
    try:
        with open(made, "wb") as writer:
            shutil.copyfileobj(reader, writer)
        os.replace(temp, name, src_dir_fd=folder, dst_dir_fd=folder)
    except OSError:
        os.unlink(temp, dir_fd=folder)
        raise


__all__ = [
    "PREAMBLE_SUFFIXES",
    "SlotUnavailable",
    "copy_in",
    "plain_name",
    "read_text",
    "readable",
    "take_back",
    "write_back",
]

# EOF
