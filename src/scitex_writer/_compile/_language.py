#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_language.py

"""Build a translation: the paper with ``languages/<code>/`` laid over it.

A translation mirrors only the texts; figures, references, values and every
text not translated yet come from the original. :func:`language_workspace`
makes that paper in a folder of its own, and :func:`compile_language` compiles
it there and puts the PDF beside the original's, as ``manuscript.ja.pdf``. The
person's own files are read, never changed.

Files of the paper are opened through :class:`WorkspaceFiles`, folder by folder
and without following a link (``_language_files``); a link of the paper stays a
link in the copy, for the compile's own check to judge.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Callable, Optional

from scitex_logging import getLogger

from .._dataclasses.config import DOC_TYPE_DIRS
from .._utils._paper_languages import (
    AUTHORS,
    CODE,
    FOLDER,
    has_text,
    paper_languages,
)
from .._utils._workspace_files import UNREADABLE, WorkspaceFiles
from ._confine import links_refused
from ._event_log import LOG_RELPATH
from ._language_files import (
    keep_result,
    lay,
    made_files,
    own_file,
    own_folder,
    real_folder,
)
from ._language_turn import copy_turn, size_limit
from ._slot_files import LEFT_OUT
from ._slot_queue import standing_for

logger = getLogger(__name__)

UNKNOWN_LANGUAGE = "unknown-language"
NO_COMPARISON_NOTE = (
    "A translation is built without the comparison with its earlier version."
)
#: The copy says its language here (``scripts/python/_label_words.py``): LaTeX's
#: own words, "Table" and "Figure", are then printed in it.
LANGUAGE_FILE = ".writer-language"
#: Kept beside the PDF: which original the translation belongs to.
BELONGS_TO = ".pdf-translation.json"
BELONGS_TO_SCHEMA = "scitex-writer.translation/v1"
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
    # The author's version that nobody began yet reads as the original does.
    begun = real_folder(WorkspaceFiles(workspace), Path(FOLDER) / language)
    if begun is None and not language.endswith(AUTHORS):
        raise UnknownLanguageError(
            f"config.yaml names {language!r}, but there is no folder "
            f"{FOLDER}/{language}/ in this paper"
        )
    return True


def _in_language(name: str, doc_type: str, language: str) -> str:
    """``manuscript.pdf-anchors.json`` -> ``manuscript.ja.pdf-anchors.json``."""
    return f"{doc_type}.{language}{name[len(doc_type) :]}"


def _not_yet_translated(files: WorkspaceFiles, folder: Path) -> set[str]:
    """Texts with nothing but comments: the original's is printed, as the editor says."""
    root, names = files.workspace / folder, set()
    for path in root.rglob("*.tex"):
        name = path.relative_to(root).as_posix()
        try:
            text = files.read_text(folder / name, errors="replace")
        except UNREADABLE:
            continue
        if not has_text(text) and files.is_file(name):
            names.add(name)
    return names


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
    files = WorkspaceFiles(workspace)
    count = size_limit()
    lay(files, Path(), copy, skip=_NOT_COPIED | LEFT_OUT, count=count)
    folder = Path(FOLDER) / language
    if real_folder(files, folder) is not None:
        leave = _not_yet_translated(files, folder)
        lay(files, folder, copy, leave=leave, count=count)
    (copy / LANGUAGE_FILE).unlink(missing_ok=True)
    (copy / LANGUAGE_FILE).write_text(f"{language}\n")
    for doc_type, folder in DOC_TYPE_DIRS.items():
        if not os.path.lexists(copy / folder):
            continue
        # The build writes here: never through a link into the person's folder.
        own_folder(files, copy, copy / folder)
        if os.path.lexists(copy / folder / "logs"):
            own_folder(files, copy, copy / folder / "logs")
        # No PDF of the original may pass for the translation's. The .aux stays:
        # main text and supplement read each other's numbers from it.
        for result in [
            *(copy / folder).glob(f"{doc_type}.pdf*"),
            copy / folder / "logs" / f"{doc_type}.log",
        ]:
            result.unlink(missing_ok=True)
        for aux in (f"{doc_type}.aux", f"logs/{doc_type}.aux"):
            own_file(files, copy, copy / folder / aux)
        translated = Path(folder) / f"{doc_type}.{language}.aux"
        if files.is_file(translated):
            (copy / folder / f"{doc_type}.aux").write_bytes(files.read_bytes(translated))
    return copy


def surround(copy: Path, workspace: Path) -> None:
    """Show the copy the project around ``<project>/.scitex/writer``, by links.

    The figure check looks for ``<project>/scripts/`` above the workspace, and
    clew for the project's records; without them they would judge the copy
    differently from the paper. For a build on this machine only: a compile
    place refuses links that lead out, so there nothing is shown. The history is
    left out.
    """
    if links_refused() or workspace.parts[-2:] != (".scitex", "writer"):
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
    try:
        # Not through a link into another project, where links are confined.
        text = WorkspaceFiles(copy).read_text("config.yaml")
    except UNREADABLE:
        return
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


def take_results(
    copy: Path, workspace: Path, doc_type: str, language: str, with_pdf: bool = True
) -> dict[str, str]:
    """Put what the build made beside the original's; ``{made: kept}`` paths.

    The log always, the PDF and what belongs to it only ``with_pdf``.
    """
    folder = DOC_TYPE_DIRS[doc_type]
    files, kept = WorkspaceFiles(workspace), {}
    for made, data, mode in made_files(copy, folder, doc_type, with_pdf):
        sub = "logs" if made.suffix == ".log" else "."
        name = Path(folder) / sub / _in_language(made.name, doc_type, language)
        keep_result(files, name, data, mode)
        kept[str(made)] = str(workspace / name)
    return kept


def original_of(workspace: Path, doc_type: str, language: str) -> dict:
    """The original a translation made now belongs to: its texts, and its PDF."""
    files = WorkspaceFiles(workspace)
    pdf = f"{DOC_TYPE_DIRS[doc_type]}/{doc_type}.pdf"
    made = files.read_bytes(pdf) if files.is_file(pdf) else None
    return {
        "schema": BELONGS_TO_SCHEMA,
        "original": paper_languages(files)[0],
        "language": language,
        "source_text_sha256": _texts_sha256(files, language),
        "source_pdf_sha256": made and hashlib.sha256(made).hexdigest(),
    }


def _texts_sha256(files: WorkspaceFiles, language: str) -> str:
    """One checksum over the original's texts that have a translation."""
    digest, folder = hashlib.sha256(), Path(FOLDER) / language
    root = real_folder(files, folder)
    names = sorted(
        path.relative_to(root).as_posix()
        for path in (root.rglob("*") if root else ())
        if path.is_file()
    )
    for name in names:
        try:
            text = hashlib.sha256(files.read_bytes(name)).hexdigest()
        except UNREADABLE:
            text = "-"
        digest.update(f"{name}\0{text}\n".encode())
    return digest.hexdigest()


def language_versions(workspace: Path, doc_type: str = "manuscript") -> list[dict]:
    """The PDFs a document has in the paper's other languages.

    Per language: ``language``; ``files``, the PDF and what belongs to it under
    the names the original's have; ``translation``, which original it was made
    from; and ``texts_unchanged``: whether the original's texts are still those.
    A new PDF of the same texts changes nothing there.
    """
    workspace = Path(os.path.realpath(workspace))
    files, versions = WorkspaceFiles(workspace), []
    for language in paper_languages(files)[1]:
        folder, start = DOC_TYPE_DIRS[doc_type], f"{doc_type}.{language}.pdf"
        if not files.is_file(f"{folder}/{start}"):
            continue
        kept = sorted(p.name for p in (workspace / folder).glob(f"{start}*"))
        said = None
        note = f"{folder}/{doc_type}.{language}{BELONGS_TO}"
        try:
            said = json.loads(files.read_text(note))
        except (*UNREADABLE, ValueError):
            pass
        said = said if isinstance(said, dict) else {}
        texts = said.get("source_text_sha256")
        versions.append(
            {
                "language": language,
                "files": {
                    f"{doc_type}.pdf{name[len(start) :]}": workspace / folder / name
                    for name in kept
                },
                "translation": said,
                "texts_unchanged": texts == _texts_sha256(files, language),
            }
        )
    return versions


def _each_text(value, change: Callable[[str], str]):
    """``value`` with every text in it changed, at any depth."""
    if isinstance(value, dict):
        return {k: _each_text(v, change) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(_each_text(v, change) for v in value)
    return change(value) if isinstance(value, str) else value


def _with_paths(value, paths: list[tuple[str, str]]):
    """``value`` with the paths of the temporary copy replaced, at any depth."""

    def change(text: str) -> str:
        for made, kept in paths:
            text = text.replace(made, kept)
        return text

    return _each_text(value, change)


def _translated_texts(workspace: Path, language: str) -> list[str]:
    """The texts of the paper that a build in ``language`` takes from there."""
    files, folder = WorkspaceFiles(workspace), Path(FOLDER) / language
    root = real_folder(files, folder)
    if root is None:
        return []
    names = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    return sorted(names - _not_yet_translated(files, folder))


def _with_translated_texts(value, names: list[str], workspace: Path, language: str):
    """``value`` with a translated text named where the person finds it.

    In the copy the translation stands under the original's name. A message about
    line 3 of it would lead to line 3 of the original, which is not at fault.
    """
    if not names:
        return value
    one_of = "|".join(map(re.escape, sorted(names, key=len, reverse=True)))
    named = re.compile(
        rf"({re.escape(str(workspace))}/|(?<![\w./-])(?:\./)?)"
        rf"({one_of})(?![\w/-]|\.\w)"
    )
    return _each_text(
        value, lambda text: named.sub(rf"\g<1>{FOLDER}/{language}/\g<2>", text)
    )


def compile_language(
    workspace: Path, doc_type: str, language: str, build: Callable[[Path], dict]
) -> dict:
    """Run ``build(copy)`` on the paper in ``language`` and keep its results.

    ``build`` compiles the workspace it is given and answers the dict of the
    project-level compile functions; the answer comes back with the paths of
    the kept files and ``language``.
    """
    workspace = Path(os.path.realpath(workspace))
    made = tempfile.TemporaryDirectory(prefix="scitex-writer-language-")
    with made as folder, copy_turn(workspace):
        into = Path(os.path.realpath(folder))
        copy = language_workspace(workspace, language, into)
        surround(copy, workspace)
        carry_version(copy, workspace)
        paths = [(str(copy), str(workspace))]
        belongs_to = original_of(workspace, doc_type, language)
        texts = _translated_texts(workspace, language)
        try:
            with standing_for(workspace, f"{doc_type} {language}"):
                result = build(copy)
            with_pdf = bool(result.get("success"))
            if with_pdf:
                note = copy / DOC_TYPE_DIRS[doc_type] / f"{doc_type}{BELONGS_TO}"
                note.unlink(missing_ok=True)
                note.write_text(json.dumps(belongs_to, indent=2) + "\n")
            kept = take_results(copy, workspace, doc_type, language, with_pdf)
            # The longest path first: the copy's folder is the start of all others.
            paths[:0] = sorted(kept.items(), key=lambda p: len(p[0]), reverse=True)
        finally:
            keep_events(copy, workspace, language, paths)
        result = _with_paths(result, paths)
        result = _with_translated_texts(result, texts, workspace, language)
        return {**result, "language": language}


__all__ = [
    "UNKNOWN_LANGUAGE",
    "UnknownLanguageError",
    "carry_version",
    "compile_language",
    "is_translation",
    "keep_events",
    "language_versions",
    "language_workspace",
    "surround",
    "take_results",
]

# EOF
