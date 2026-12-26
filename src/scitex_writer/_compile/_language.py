#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_language.py

"""Build a translation: the paper with ``languages/<code>/`` laid over it.

A translation mirrors only the texts; figures, references, values and every
text not translated yet come from the original. :func:`language_workspace`
makes that paper in a folder of its own, and :func:`compile_language` compiles
it there and puts the PDF beside the original's, as ``manuscript.ja.pdf``. The
person's own files are read, never changed.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Callable, Optional

from scitex_logging import getLogger

from .._dataclasses.config import DOC_TYPE_DIRS
from .._utils._paper_languages import CODE, FOLDER, paper_languages
from .._utils._workspace_files import UNREADABLE, WorkspaceFiles
from ._event_log import LOG_RELPATH

logger = getLogger(__name__)

UNKNOWN_LANGUAGE = "unknown-language"
NO_COMPARISON_NOTE = (
    "A translation is built without the comparison with its earlier version."
)
#: Not part of the paper's text; a build makes its own.
_NOT_COPIED = {".git", FOLDER, "logs", "archive"}


class UnknownLanguageError(ValueError):
    """The paper has no translation of this name."""


def is_translation(workspace: Path, language: Optional[str]) -> bool:
    """False for the original (or no language named); raises for an unknown one."""
    if language is None:
        return False
    original, others = paper_languages(WorkspaceFiles(workspace))
    if not (isinstance(language, str) and CODE.fullmatch(language)):
        raise UnknownLanguageError(
            f"a language is named by its code (ja, pt-BR, zh-Hans), not {language!r}"
        )
    if language == original:
        return False
    if language not in others:
        known = ", ".join([original, *others])
        raise UnknownLanguageError(
            f"this paper has no {language!r}: config.yaml names {known} "
            f"(languages: {{original: {original}, others: [{language}]}})"
        )
    if not (Path(workspace) / FOLDER / language).is_dir():
        raise UnknownLanguageError(
            f"config.yaml names {language!r}, but there is no folder "
            f"{FOLDER}/{language}/ in {workspace}"
        )
    return True


def _new_target(link: Path, workspace: Path, copy: Path, at: Path, language: str):
    """Where the copied ``link`` has to point, so that it opens the same file.

    A link to a file of the paper opens the copy's file; one that leaves the
    paper (a figure made by a script of the project) opens the project's.
    """
    target = Path(os.path.normpath(link.parent / os.readlink(link)))
    for base in (workspace / FOLDER / language, workspace):
        if target.is_relative_to(base):
            return os.path.relpath(copy / target.relative_to(base), at.parent)
    return target


def _own_folder(folder: Path) -> None:
    """Make ``folder`` a real folder of the copy.

    One that was a link becomes a folder of links to what the link showed:
    a text laid into it must not end up in the person's own folder.
    """
    if folder.is_symlink():
        shown = sorted(Path(os.path.realpath(folder)).iterdir())
        folder.unlink()
        folder.mkdir()
        for path in shown:
            (folder / path.name).symlink_to(path)
    else:
        folder.mkdir(exist_ok=True)


def _lay(source: Path, workspace: Path, copy: Path, language: str, skip=()) -> None:
    """Copy the tree ``source`` over ``copy``; an earlier file or link gives way."""
    for folder, names, files in os.walk(source):
        here = Path(folder)
        if here == source:
            names[:] = [n for n in names if n not in skip]
        for name in [*names, *files]:
            old, new = here / name, copy / here.relative_to(source) / name
            if old.is_symlink():
                if new.is_symlink() or new.is_file():
                    new.unlink()
                elif new.is_dir():
                    shutil.rmtree(new)
                new.symlink_to(_new_target(old, workspace, copy, new, language))
            elif old.is_dir():
                _own_folder(new)
            elif old.is_file():
                # Never write through a link: it may open the person's own file.
                if new.is_symlink():
                    new.unlink()
                shutil.copy2(old, new)
        # A linked folder is one link, not a tree to walk.
        names[:] = [n for n in names if not (here / n).is_symlink()]


def _in_language(name: str, doc_type: str, language: str) -> str:
    """``manuscript.pdf-anchors.json`` -> ``manuscript.ja.pdf-anchors.json``."""
    return f"{doc_type}.{language}{name[len(doc_type) :]}"


def language_workspace(workspace: Path, language: str, into: Path) -> Path:
    """The paper in ``language`` as a workspace of its own inside ``into``.

    ``into`` is an empty folder of the caller's. Nothing in ``workspace``
    changes. A text without a translation is the original's. Only links of the
    paper that lead out of it lead out of the copy; what the checks look for
    above the workspace is :func:`surround`.
    """
    workspace = Path(os.path.realpath(workspace))
    if not is_translation(workspace, language):
        raise UnknownLanguageError(f"{language!r} is the original, not a translation")
    copy = Path(into) / workspace.name
    if workspace.parts[-2:] == (".scitex", "writer"):
        copy = Path(into) / workspace.parts[-3] / ".scitex" / "writer"
    copy.mkdir(parents=True)
    _lay(workspace, workspace, copy, language, skip=_NOT_COPIED)
    _lay(workspace / FOLDER / language, workspace, copy, language)
    for doc_type, folder in DOC_TYPE_DIRS.items():
        # No PDF of the original may pass for the translation's. The .aux stays:
        # main text and supplement read each other's numbers from it.
        (copy / folder / f"{doc_type}.pdf").unlink(missing_ok=True)
        aux = workspace / folder / f"{doc_type}.{language}.aux"
        if aux.is_file():
            shutil.copy2(aux, copy / folder / f"{doc_type}.aux")
    return copy


def surround(copy: Path, workspace: Path) -> None:
    """Show the copy the project around ``<project>/.scitex/writer``, by links.

    The figure check looks for ``<project>/scripts/`` above the workspace, and
    clew for the project's records; without them they would judge the copy
    differently from the paper. For a build on this machine only: a compile
    place refuses links that lead out. The history is left out.
    """
    if workspace.parts[-2:] != (".scitex", "writer"):
        return
    for real, made in (
        (workspace.parent, copy.parent),
        (workspace.parent.parent, copy.parent.parent),
    ):
        for path in real.iterdir():
            if path.name != ".git" and not os.path.lexists(made / path.name):
                (made / path.name).symlink_to(path)


def carry_version(copy: Path, workspace: Path) -> None:
    """Name the paper's version in the copy, which has no git history to ask.

    Without it the foot of a translation's pages would say "Draft" and the date
    only. A paper that turned the line off, or has no version, stays so.
    """
    from .._mcp.handlers._paper_version import resolve_paper_version

    version = resolve_paper_version(workspace)
    if not version:
        return
    config = copy / "config.yaml"
    text = config.read_text(encoding="utf-8")
    text = re.sub(r"(?m)^paper_version[ \t]*:.*\n?", "", text).rstrip("\n")
    if config.is_symlink():
        config.unlink()  # never write through a link into the person's file
    config.write_text(f'{text}\npaper_version: "{version}"\n', encoding="utf-8")


def keep_events(copy: Path, workspace: Path, language: str, paths) -> None:
    """Move what the build wrote into the event log over to the paper's own log."""
    try:
        lines = WorkspaceFiles(copy).read_text(LOG_RELPATH).splitlines()
    except UNREADABLE:
        return
    records = [_with_paths(json.loads(line), paths) for line in lines if line]
    text = "".join(
        json.dumps(record | {"language": language}, ensure_ascii=False) + "\n"
        for record in records
    )
    try:
        WorkspaceFiles(workspace).append_text(LOG_RELPATH, text)
    except UNREADABLE as exc:
        logger.error(f"could not keep the event log of the translation: {exc}")


def _place(source: Path, target: Path) -> None:
    """Replace ``target`` in one step, so that no reader sees half a file."""
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.")
    os.close(handle)
    try:
        shutil.copyfile(source, name)
        os.chmod(name, source.stat().st_mode & 0o777)
        os.replace(name, target)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def take_results(
    copy: Path, workspace: Path, doc_type: str, language: str, with_pdf: bool = True
) -> dict[str, str]:
    """Put what the build made beside the original's; ``{made: kept}`` paths.

    The log always, the PDF and what belongs to it only ``with_pdf``.
    """
    folder = DOC_TYPE_DIRS[doc_type]
    kept = {}
    found = [copy / folder / "logs" / f"{doc_type}.log"]
    if with_pdf:
        found += sorted((copy / folder).glob(f"{doc_type}.pdf*"))
        # Beside the PDF only for the supplement; the main text's is in logs/.
        beside = copy / folder / f"{doc_type}.aux"
        logged = copy / folder / "logs" / f"{doc_type}.aux"
        found.append(logged if logged.is_file() else beside)
    for made in found:
        if made.is_file():
            sub = "logs" if made.suffix == ".log" else "."
            name = _in_language(made.name, doc_type, language)
            target = workspace / folder / sub / name
            _place(made, target)
            kept[str(made)] = str(target)
    return kept


def _with_paths(value, paths: list[tuple[str, str]]):
    """``value`` with the paths of the temporary copy replaced, at any depth."""
    if isinstance(value, dict):
        return {k: _with_paths(v, paths) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(_with_paths(v, paths) for v in value)
    if isinstance(value, str):
        for made, kept in paths:
            value = value.replace(made, kept)
    return value


def compile_language(
    workspace: Path, doc_type: str, language: str, build: Callable[[Path], dict]
) -> dict:
    """Run ``build(copy)`` on the paper in ``language`` and keep its results.

    ``build`` compiles the workspace it is given and answers the dict of the
    project-level compile functions; the answer comes back with the paths of
    the kept files and ``language``.
    """
    workspace = Path(os.path.realpath(workspace))
    with tempfile.TemporaryDirectory(prefix="scitex-writer-language-") as folder:
        into = Path(os.path.realpath(folder))
        copy = language_workspace(workspace, language, into)
        surround(copy, workspace)
        carry_version(copy, workspace)
        paths = [(str(copy), str(workspace))]
        try:
            result = build(copy)
            with_pdf = bool(result.get("success"))
            kept = take_results(copy, workspace, doc_type, language, with_pdf)
            # The longest path first: the copy's folder is the start of all others.
            paths[:0] = sorted(kept.items(), key=lambda p: len(p[0]), reverse=True)
        finally:
            keep_events(copy, workspace, language, paths)
        return {**_with_paths(result, paths), "language": language}


__all__ = [
    "UNKNOWN_LANGUAGE",
    "UnknownLanguageError",
    "carry_version",
    "compile_language",
    "is_translation",
    "keep_events",
    "language_workspace",
    "surround",
    "take_results",
]

# EOF
