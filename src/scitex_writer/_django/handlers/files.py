#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""File tree and file read/write handlers."""

from __future__ import annotations

import json
import re
from pathlib import Path

from django.http import JsonResponse
from scitex_sdk.file_versions import NO_FILE, FileBusy, FileChanged
from scitex_sdk.host import CapabilityUnavailable

from scitex_writer._utils._paper_languages import (
    AUTHORS,
    OriginalIsKept,
    has_text,
    in_language,
    is_own,
    paper_languages,
    refuse_a_person,
    without_language,
)
from scitex_writer._utils._workspace_files import UNREADABLE, AccessError

from ..._utils._approvals import Unreadable
from ..._utils._history import remember
from ..._utils._in_step import begin_from_original
from ..._utils._in_use import InUse
from ..._utils._manuscript_lock import RuntimeClosed, manuscript_lock
from ..._utils._proposals import ProposalBook
from .._editing_now import (
    account_of,
    begin_hold,
    handle_hold,
    is_program,
    sent_holder,
)
from .._host_boundary import standalone, works_on_it
from .._saving import InvalidVersion, refused_save, sent_version
from ._text_length import length_of
from .history import last_change

_SKIP_DIRS = {
    ".git",
    "__pycache__",
    "node_modules",
    ".tox",
    "archive",
    "GITIGNORED",
    ".claude",
}
#: Caches and holds of the paper: written by the Writer, read by nobody else.
_OWN_STATE = "runtime"
_SKIP_EXTENSIONS = {".aux", ".log", ".out", ".fls", ".fdb_latexmk", ".synctex.gz"}


def _build_file_tree(
    root: Path, rel_base: Path | None = None, ancestors=frozenset()
) -> list:
    if rel_base is None:
        rel_base = root
    resolved = root.resolve()
    if not resolved.is_relative_to(rel_base.resolve()) or resolved in ancestors:
        return []
    ancestors = ancestors | {resolved}

    try:
        items = sorted(root.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    except PermissionError:
        return []

    entries = []
    for item in items:
        try:
            inside = item.resolve().is_relative_to(rel_base.resolve())
        except (OSError, RuntimeError):
            continue
        if not inside:
            continue
        if item.name.startswith(".") and item.name != ".gitignore":
            continue
        if item.name in _SKIP_DIRS:
            continue

        rel_path = str(item.relative_to(rel_base))
        if rel_path == _OWN_STATE:
            continue
        if item.is_dir():
            entries.append(
                {
                    "name": item.name,
                    "path": rel_path,
                    "type": "directory",
                    "children": _build_file_tree(item, rel_base, ancestors),
                }
            )
        else:
            if item.suffix in _SKIP_EXTENSIONS:
                continue
            entries.append(
                {
                    "name": item.name,
                    "path": rel_path,
                    "type": "file",
                    "extension": item.suffix,
                }
            )
    return entries


def handle_list_files(request, project):
    return JsonResponse({"tree": _build_file_tree(project.project_dir)})


def handle_file(request, project):
    """GET: a file with its version; POST: save it, based on that version.

    The save answers with the new version, 409 when the file has another one
    than the text is based on, 423 when somebody else is editing it, 503 when
    another save did not end in time. A POST with ``hold`` saves nothing: it
    is the sign of a page that has the file open (``_editing_now.handle_hold``).

    A page that shows another language than the original says so with the save
    (``"language": "ja"``). It is then a text of that language or refused: a
    translation never replaces the original.
    """
    if request.method == "POST":
        try:
            data = json.loads(request.body) if request.body else {}
        except json.JSONDecodeError:
            return JsonResponse({"error": "Invalid JSON"}, status=400)

        rel_path = data.get("path", "")
        content = data.get("content", "")
        if not rel_path and "hold" not in data:
            return JsonResponse({"error": "No path specified"}, status=400)

        files = project.files
        try:
            if "hold" in data:
                return handle_hold(request, files, data)
            expected, holder = sent_version(data), sent_holder(data)
            inside, unlinked = files.workspace, False
            if data.get("language"):
                original, others = paper_languages(files)
                language = data["language"]
                if language not in (original, *others):
                    return _no_such_language()
                if language in others:
                    # Asked again where it is written: a link made meanwhile.
                    unlinked = True
                    inside = files.workspace / in_language("", language)
                    inside_it = rel_path.startswith(in_language("", language))
                    if not (inside_it and is_own(files, rel_path)):
                        return _not_this_language()
            if _is_own_state(files, rel_path):
                raise AccessError(rel_path)
            if not is_program(request):
                refuse_a_person(files, rel_path)
            original_path, language = without_language(rel_path)
            begins = expected == NO_FILE and (language or "").endswith(AUTHORS)
            if begins and files.is_file(original_path):
                begin_from_original(files, language, original_path)
            begin_hold(request, files, rel_path, expected, holder)
            version = files.save(
                rel_path,
                content.encode("utf-8"),
                expected=expected,
                inside=inside,
                holder=holder,
                unlinked=unlinked,
                written=_step(request, files, rel_path),
            )
            return JsonResponse({"success": True, "path": rel_path, "version": version})
        except InvalidVersion as exc:
            return JsonResponse({"error": str(exc)}, status=400)
        except (
            FileChanged,
            FileBusy,
            InUse,
            OriginalIsKept,
            RuntimeClosed,
        ) as refusal:
            return refused_save(refusal, request)
        except AccessError:
            return JsonResponse({"error": "Access denied"}, status=403)
        except Exception as exc:
            return JsonResponse({"error": str(exc)}, status=500)

    rel_path = request.GET.get("path", "")
    if not rel_path:
        return JsonResponse({"error": "No path specified"}, status=400)

    files = project.files
    try:
        if _is_own_state(files, rel_path):
            raise AccessError(rel_path)
        folder, name = files.place(rel_path, files.workspace)
        if (folder / name).is_dir():
            return JsonResponse({"error": "Not a file"}, status=400)
        with_base = request.GET.get("proposal_base") == "1" and works_on_it(request)
        data = _read_editor_file(files, rel_path, with_base)
        return JsonResponse(
            {
                "path": rel_path,
                **data,
                "changed_at": (folder / name).stat().st_mtime,
                "name": Path(name).name,
                "extension": Path(name).suffix,
            },
            headers={"Cache-Control": "private, no-store"} if with_base else None,
        )
    except AccessError:
        return JsonResponse({"error": "Access denied"}, status=403)
    except FileNotFoundError:
        return JsonResponse({"error": "File not found"}, status=404)
    except UnicodeDecodeError:
        return JsonResponse({"error": "Binary file cannot be displayed"}, status=400)


def _read_editor_file(files, path, with_base):
    def read():
        content, version = files.read_versioned(path, inside=files.workspace)
        return {"content": content, "version": version}

    if (
        with_base
        and path.endswith(".tex")
        and path.partition("/")[0] in {"00_shared", "01_manuscript", "02_supplementary"}
    ):
        try:
            with manuscript_lock(files.workspace):
                data = read()
                data["proposal_base"] = ProposalBook(files).base_for(
                    path, data["version"]
                )
                return data
        except (
            AccessError,
            Unreadable,
            FileBusy,
            CapabilityUnavailable,
            OSError,
            ValueError,
        ):
            # An unavailable manuscript base must not stop opening the text; a text
            # that may not be read is refused by the reading below.
            pass
    return read()


def _step(request, files, rel_path):
    """What a section had and has is a step of its history."""
    if not rel_path.endswith(".tex"):
        return None
    return remember(files, rel_path, [(account_of(request), is_program(request))])


def _is_own_state(files, rel_path) -> bool:
    """Whether this leads to ``runtime/.<name>``: holds, and texts being shared."""
    folder, name = files.place(rel_path, files.workspace)
    parts = (folder / name).resolve().relative_to(files.workspace.resolve()).parts
    return any(
        above == _OWN_STATE and below.startswith(".")
        for above, below in zip(parts, parts[1:])
    )


def _no_such_language():
    return JsonResponse({"error": "The paper has no such language"}, status=400)


def _not_this_language():
    body = {"success": False, "code": "other_language"}
    body["error"] = "This is no text of the chosen language. Nothing was saved."
    return JsonResponse(body, status=403)


#: "introduction (2).tex": somebody's text kept beside "introduction.tex".
_COPY = re.compile(r"^(.+) \((\d+)\)$")


def _copy_of(stem: str, stems: set) -> tuple[str | None, int]:
    """``(original, number)`` when ``stem`` is a kept copy, else ``(None, 0)``."""
    match = _COPY.match(stem)
    if match and match[1] in stems:
        return match[1], int(match[2])
    return None, 0


#: What stands above the abstract. Shared by all documents of a paper; an
#: author looks for it in the manuscript, before the first section.
FRONT_MATTER = ("title.tex", "authors.tex")


def handle_sections(request, project):
    """GET api/sections?doc_type=...&language=ja: the texts of one document.

    In another language a section without a translation is listed with the
    original's file and ``"untranslated": true``. A translation that holds only
    comments so far is listed with its own file and ``"only_comments": true``.
    In the author's own version of the original it is listed with the file the
    first save makes and ``"begins": true``.
    """
    doc_type = request.GET.get("doc_type", "manuscript")
    language = request.GET.get("language", "")
    if not language:
        sections = _with_last(request, project, _sections(project, doc_type))
        return JsonResponse({"doc_type": doc_type, "sections": sections})
    original, others = paper_languages(project.files)
    if language not in (original, *others):
        return _no_such_language()
    sections = _sections(project, doc_type)
    if language in others:
        there = _sections(project, doc_type, language)
        sections = _translated(project, sections, there, language)
    sections = _with_last(request, project, sections)
    return JsonResponse({"doc_type": doc_type, "sections": sections})


def _with_last(request, project, sections: list) -> list:
    """With ``"last"`` for who may write: who changed a section last, and when."""
    access = getattr(request, "writer_project_access", None)
    if not (standalone() or getattr(access, "can_write", None) is True):
        return sections
    known = ((section, last_change(request, project, section)) for section in sections)
    return [section | ({"last": last} if last else {}) for section, last in known]


def _translated(project, originals, translations, language: str) -> list:
    """The original's order; then what only the translation has."""
    files = project.files
    there = {}
    for section in translations:
        if not is_own(files, section["path"]):
            continue
        try:
            text = files.read_text(section["path"], errors="replace")
        except UNREADABLE:
            continue
        mark = {} if has_text(text) else {"only_comments": True}
        there[section["filename"]] = section | mark
    listed = [
        there.pop(section["filename"], None) or _missing(section, language)
        for section in originals
    ]
    return listed + list(there.values())


def _missing(section: dict, language: str) -> dict:
    """The original; the author's own text begins with its words at the first letter."""
    if not language.endswith(AUTHORS):
        return section | {"untranslated": True}
    return section | {"path": in_language(section["path"], language), "begins": True}


def _sections(project, doc_type: str, language: str = "") -> list:
    dir_map = {
        "manuscript": "01_manuscript/contents",
        "supplementary": "02_supplementary/contents",
        "revision": "03_revision/contents",
        "shared": "00_shared",
    }
    folder = dir_map.get(doc_type, "01_manuscript/contents")
    shared = "00_shared"
    if language:
        folder, shared = in_language(folder, language), in_language(shared, language)
    names = project.files.names(folder, "*.tex")
    stems = {Path(name).stem for name in names}
    # By name, and a copy right after its original: the page opens the first.
    order = {name: (name, 0) for name in names}
    sections = []
    for name in names:
        stem = Path(name).stem
        section = {"name": stem, "path": f"{folder}/{name}", "filename": name}
        original, number = _copy_of(stem, stems)
        if original:
            section |= {"copy_of": original, "copy_number": number}
            order[name] = (f"{original}.tex", number)
        sections.append(section)
    sections.sort(key=lambda section: order[section["filename"]])
    if doc_type == "manuscript":
        sections = [
            {"name": Path(name).stem, "path": f"{shared}/{name}", "filename": name}
            for name in FRONT_MATTER
            if project.files.is_file(f"{shared}/{name}")
        ] + sections
    return [_with_length(project, section) for section in sections]


def _with_length(project, section: dict) -> dict:
    try:
        text = project.files.read_text(section["path"], errors="replace")
    except UNREADABLE:
        return section
    return section | {"length": length_of(text)}
