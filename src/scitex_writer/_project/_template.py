#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_project/_template.py

"""The workspace template this package carries, copied without a network.

There is one template: the manuscript tree at the root of the scitex-writer
repository (``00_shared/`` ... ``03_revision/``, ``config/``). The build puts it
into the wheel at ``scitex_writer/_template/`` (``force-include`` in
``pyproject.toml``); a development checkout uses its own root.

A wheel cannot hold a symbolic link, and an installer need not keep a mode.
Both are therefore written down in ``template_files.list``, one line per path as
Git knows it, and :func:`copy_template` makes the same tree a clone would. The
list also keeps out whatever else lies in a checkout, such as compiled PDFs.
After adding or removing a template file, write the list again::

    python -c "from scitex_writer._project import _template; _template.write_list()"
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import NamedTuple, Optional

#: What a workspace takes from the template: the manuscript tree, the config
#: YAML and the README. ``.gitignore`` is not among them: a workspace gets its
#: own (:mod:`._workspace_files`).
TEMPLATE_PATHS = (
    "00_shared",
    "01_manuscript",
    "02_supplementary",
    "03_revision",
    "config",
    "README.md",
)

#: Where the build puts the template, inside the package.
PACKAGED = "_template"

FILE, SCRIPT, LINK = "100644", "100755", "120000"
_ARROW = " -> "
_LIST = Path(__file__).with_name("template_files.list")


class TemplateEntry(NamedTuple):
    """One path of the template: Git's mode, and the target of a link."""

    mode: str
    path: str
    target: str = ""

    def line(self) -> str:
        return f"{self.mode} {self.path}{_ARROW if self.target else ''}{self.target}"


class TemplateNotFoundError(RuntimeError):
    """The installed package carries no template (a stripped or broken install)."""


def template_entries() -> list[TemplateEntry]:
    """The template's files and links, from ``template_files.list``."""
    entries = []
    for line in _LIST.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            mode, rest = line.split(" ", 1)
            path, _, target = rest.partition(_ARROW)
            entries.append(TemplateEntry(mode, path, target))
    return entries


def template_root() -> Path:
    """The directory that holds the template: in the package, or the checkout.

    Raises
    ------
    TemplateNotFoundError
        Naming the places looked at.
    """
    package = Path(__file__).resolve().parents[1]
    candidates = (package / PACKAGED, package.parents[1])
    for candidate in candidates:
        if (candidate / "01_manuscript" / "base.tex").is_file():
            return candidate
    raise TemplateNotFoundError(
        "the installed scitex-writer carries no workspace template (looked in "
        f"{' and '.join(map(str, candidates))}). Reinstall it: "
        "`pip install --force-reinstall scitex-writer`."
    )


def copy_template(destination: Path) -> None:
    """Make the template tree at ``destination``, as a clone of it would be.

    The same bytes, the same links, and the right to run where the template has
    it. Modes follow the umask, as Git's do.
    """
    root = template_root()
    destination = Path(destination)
    destination.mkdir(parents=True)
    try:
        for entry in template_entries():
            _copy_entry(entry, root, destination)
    except BaseException:
        # Half a project would be taken for a finished one the next time.
        shutil.rmtree(destination, ignore_errors=True)
        raise


def _copy_entry(entry: TemplateEntry, root: Path, destination: Path) -> None:
    target = destination / entry.path
    target.parent.mkdir(parents=True, exist_ok=True)
    if entry.mode == LINK:
        os.symlink(entry.target, target)
        return
    mode = 0o777 if entry.mode == SCRIPT else 0o666
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    with (
        open(root / entry.path, "rb") as source,
        os.fdopen(os.open(target, flags, mode), "wb") as copy,
    ):
        shutil.copyfileobj(source, copy)


def tracked_entries(root: Path) -> list[TemplateEntry]:
    """The template as Git tracks it in the checkout at ``root``."""
    listed = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-s", "-z", "--", *TEMPLATE_PATHS],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    entries = []
    for row in filter(None, listed.split("\0")):
        meta, path = row.split("\t", 1)
        mode = meta.split(" ", 1)[0]
        target = os.readlink(Path(root) / path) if mode == LINK else ""
        entries.append(TemplateEntry(mode, path, target))
    return sorted(entries, key=lambda entry: entry.path)


def write_list(root: Optional[Path] = None) -> Path:
    """Write ``template_files.list`` from the checkout; returns its path."""
    lines = [entry.line() for entry in tracked_entries(root or template_root())]
    head = "# Written by scitex_writer._project._template.write_list().\n"
    _LIST.write_text(head + "\n".join(lines) + "\n", encoding="utf-8")
    return _LIST


__all__ = [
    "PACKAGED",
    "TEMPLATE_PATHS",
    "TemplateEntry",
    "TemplateNotFoundError",
    "copy_template",
    "template_entries",
    "template_root",
    "tracked_entries",
    "write_list",
]

# EOF
