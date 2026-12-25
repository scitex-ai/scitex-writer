#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/migration/_into_project.py

"""Put a :class:`~._paper.Paper` into a writer project, without losing text.

Two steps. :func:`plan_import` says which files would be replaced, taken out
and added, and gives that answer a version. :func:`bring_in` does exactly that
and nothing else: when one of the files changed in between, it refuses. Every
file it replaces or takes out is first copied to
``archive/before-import-<time>/`` of the writer folder; when a step fails, all
files are put back.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Union

from .._utils._workspace_files import WorkspaceFiles
from ._paper import Paper
from ._paper_sections import ALL_SECTIONS

__all__ = ["ARCHIVE", "Import", "ProjectChanged", "bring_in", "plan_import"]

ARCHIVE = "archive"
_SHARED = "00_shared"
_CONTENTS = "01_manuscript/contents"
_BIB = f"{_SHARED}/bib_files"
_NO_JOURNAL = r"""%% No journal is set, so the first page names none. To name one, put this
%% line in place of everything below: \journal{Name of the journal}
\makeatletter
\def\ps@pprintTitle{%
  \let\@oddhead\@empty\let\@evenhead\@empty
  \def\@oddfoot{\hfil}\let\@evenfoot\@oddfoot}
\makeatother
"""
#: What the template says before anybody named a journal.
_TEMPLATE_JOURNAL = r"\journal{Journal Name Here}"


class ProjectChanged(Exception):
    """A file changed after the import was planned; nothing was written."""


@dataclass(frozen=True)
class _File:
    """``name`` below the project folder, or below the writer folder."""

    name: str
    in_project: bool = False
    #: New contents; ``None`` takes the file out.
    new: Union[bytes, Path, None] = None

    def read_new(self) -> bytes:
        return self.new.read_bytes() if isinstance(self.new, Path) else self.new


@dataclass
class Import:
    """What :func:`bring_in` would do. ``version`` stands for all of it."""

    replaced: list = field(default_factory=list)
    taken_out: list = field(default_factory=list)
    added: list = field(default_factory=list)
    version: str = ""
    #: ``(file, bytes now or None)``.
    steps: list = field(default_factory=list)


def _tex(body: str) -> bytes:
    return f"%% -*- coding: utf-8 -*-\n{body.strip()}\n\n%%%% EOF\n".encode()


def _texts_of(paper: Paper) -> dict:
    """File of the writer folder -> contents."""
    texts = {}
    if paper.title:
        texts[f"{_SHARED}/title.tex"] = _tex(
            "\\newcommand{\\scitexmanuscripttitle}{%\n"
            f"{paper.title}\n}}\n\\title{{\\scitexmanuscripttitle}}"
        )
    if paper.authors.tex:
        texts[f"{_SHARED}/authors.tex"] = _tex(paper.authors.tex)
    words = " \\sep ".join(paper.keywords)
    texts[f"{_SHARED}/keywords.tex"] = _tex(
        f"\\begin{{keyword}}\n{words}\n\\end{{keyword}}"
        if words
        else "%% The paper has no keywords."
    )
    texts[f"{_CONTENTS}/abstract.tex"] = _tex(
        "\\begin{abstract}\n  \\pdfbookmark[1]{Abstract}{abstract}\n\n"
        f"{paper.abstract}\n\\end{{abstract}}"
        if paper.abstract
        else "%% The paper has no abstract."
    )
    for name in ALL_SECTIONS:
        texts[f"{_CONTENTS}/{name}.tex"] = _tex(
            paper.sections.texts.get(name) or "%% The paper has no text for this file."
        )
    for name in ("highlights", "graphical_abstract"):
        texts[f"{_CONTENTS}/{name}.tex"] = _tex("%% The paper has none.")
    for name, text in paper.bibliographies.items():
        texts[f"{_BIB}/{name}"] = text.encode()
    return texts


def _entries(files: WorkspaceFiles, folder: str, pattern: str = "*") -> list:
    """Names of the files and links in ``folder`` (not of its folders)."""
    return [
        f"{folder}/{name}"
        for name in files.names(folder, pattern)
        if name != "README.md" and not (files.workspace / folder / name).is_dir()
    ]


def _wanted(files: WorkspaceFiles, paper: Paper) -> list:
    """Every file the import would write or take out."""
    texts = _texts_of(paper)
    preamble = f"{_SHARED}/preamble.tex"
    if paper.preamble.tex:
        texts[preamble] = _tex(
            "%% Commands and packages the text of the paper uses.\n"
            + paper.preamble.tex
        )
    journal = f"{_SHARED}/journal_name.tex"
    try:
        if _TEMPLATE_JOURNAL in files.read_text(journal, errors="replace"):
            texts[journal] = _tex(_NO_JOURNAL)
    except FileNotFoundError:
        texts[journal] = _tex(_NO_JOURNAL)
    wanted = [_File(name, new=text) for name, text in texts.items()]
    # The writer folder may be the project folder: one file, named once.
    wanted += [
        _File(name, in_project=True, new=path)
        for name, path in paper.files.items()
        if name not in texts
    ]
    old = []
    for kind in ("figures", "tables"):
        old += _entries(files, f"{_CONTENTS}/{kind}/caption_and_media")
    if paper.bibliographies:
        old += _entries(files, _BIB, "*.bib")
    if not paper.preamble.tex and files.exists(preamble):
        old.append(preamble)
    return wanted + [_File(name) for name in old if name not in texts]


class _Project:
    """The two folders of a project, read and written through one door."""

    def __init__(self, files: WorkspaceFiles):
        from .._ports.project_figures import project_root_of

        self.files, self.top = files, project_root_of(files.workspace)

    def _named(self, file: _File) -> tuple:
        if file.in_project:
            return self.top / file.name, self.top
        return file.name, None

    def now(self, file: _File) -> Optional[bytes]:
        name, inside = self._named(file)
        try:
            return self.files.read_bytes(name, inside)
        except FileNotFoundError:
            path = self.files.workspace / file.name
            if not file.in_project and path.is_symlink():  # it leads nowhere
                return f"link to {os.readlink(path)}\n".encode()
            return None

    def write(self, file: _File, data: bytes, old: Optional[bytes]) -> None:
        from scitex_sdk.file_versions import NO_FILE, file_version

        name, inside = self._named(file)
        expected = NO_FILE if old is None else file_version(old)
        self.files.save(name, data, expected=expected, inside=inside)

    def take_out(self, file: _File) -> None:
        """Delete the entry itself: a link goes, what it leads to stays."""
        name, _inside = self._named(file)
        path = Path(name)
        with self.files.open_folder(path.parent) as folder:
            os.unlink(path.name, dir_fd=folder)


def plan_import(files: WorkspaceFiles, paper: Paper) -> Import:
    """What bringing ``paper`` into the project would change."""
    project, plan, digest = _Project(files), Import(), hashlib.sha256()
    for file in _wanted(files, paper):
        old = project.now(file)
        new = None if file.new is None else file.read_new()
        for part in (file.name.encode(), old, new):
            digest.update(b"-" if part is None else hashlib.sha256(part).digest())
        if old == new:
            continue
        kind = plan.added if old is None else plan.replaced
        (plan.taken_out if new is None else kind).append(file.name)
        plan.steps.append((file, old))
    plan.version = digest.hexdigest()
    return plan


def _put_back(project: _Project, done: list) -> None:
    for file, old, new in reversed(done):
        if old is None:
            project.take_out(file)
        else:
            project.write(file, old, new)


def bring_in(
    files: WorkspaceFiles,
    paper: Paper,
    version: Optional[str] = None,
    original: Optional[bytes] = None,
    ending: str = ".zip",
) -> tuple:
    """Do what :func:`plan_import` says. Returns ``(plan, archive folder)``.

    ``version`` is the one of the plan the person agreed to; another state of
    the project raises :class:`ProjectChanged`. ``original`` (the bytes of
    the paper's file, which ends in ``ending``) is kept beside the replaced files.
    """
    from scitex_sdk.file_versions import FileChanged

    project, plan = _Project(files), plan_import(files, paper)
    if version is not None and version != plan.version:
        raise ProjectChanged("The project changed after the import was planned")
    time = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    kept = f"{ARCHIVE}/before-import-{time}"
    for file, old in plan.steps:
        if old is not None:
            place = "project" if file.in_project else "writer"
            files.write_bytes(f"{kept}/{place}/{file.name}", old)
    if original is not None:
        files.write_bytes(f"{kept}/imported{ending}", original)
    done: list = []
    try:
        for file, old in plan.steps:
            if file.new is None:
                if project.now(file) != old:
                    raise ProjectChanged(file.name)
                project.take_out(file)
                done.append((file, old, None))
            else:
                new = file.read_new()
                project.write(file, new, old)
                done.append((file, old, new))
    except FileChanged as changed:
        _put_back(project, done)
        raise ProjectChanged(changed.path) from changed
    except BaseException:
        _put_back(project, done)
        raise
    return plan, kept


# EOF
