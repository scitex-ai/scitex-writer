#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""File tree and file read/write handlers."""

from __future__ import annotations

import json
import re
from pathlib import Path

from django.http import JsonResponse
from scitex_sdk.file_versions import FileBusy, FileChanged

from scitex_writer._utils._paper_languages import in_language, paper_languages
from scitex_writer._utils._workspace_files import AccessError

from .._saving import InvalidVersion, refused_save, sent_version

_SKIP_DIRS = {
    ".git",
    "__pycache__",
    "node_modules",
    ".tox",
    "archive",
    "GITIGNORED",
    ".claude",
}
_SKIP_EXTENSIONS = {".aux", ".log", ".out", ".fls", ".fdb_latexmk", ".synctex.gz"}


def _build_file_tree(root: Path, rel_base: Path | None = None, ancestors=frozenset()) -> list:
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
    than the text is based on, 503 when another save did not end in time.
    """
    if request.method == "POST":
        try:
            data = json.loads(request.body) if request.body else {}
        except json.JSONDecodeError:
            return JsonResponse({"error": "Invalid JSON"}, status=400)

        rel_path = data.get("path", "")
        content = data.get("content", "")
        if not rel_path:
            return JsonResponse({"error": "No path specified"}, status=400)

        files = project.files
        try:
            version = files.save(
                rel_path,
                content.encode("utf-8"),
                expected=sent_version(data),
                inside=files.workspace,
            )
            return JsonResponse(
                {"success": True, "path": rel_path, "version": version}
            )
        except InvalidVersion as exc:
            return JsonResponse({"error": str(exc)}, status=400)
        except (FileChanged, FileBusy) as refusal:
            return refused_save(refusal)
        except AccessError:
            return JsonResponse({"error": "Access denied"}, status=403)
        except Exception as exc:
            return JsonResponse({"error": str(exc)}, status=500)

    rel_path = request.GET.get("path", "")
    if not rel_path:
        return JsonResponse({"error": "No path specified"}, status=400)

    files = project.files
    try:
        folder, name = files.place(rel_path, files.workspace)
        if (folder / name).is_dir():
            return JsonResponse({"error": "Not a file"}, status=400)
        content, version = files.read_versioned(rel_path, inside=files.workspace)
        return JsonResponse(
            {
                "path": rel_path,
                "content": content,
                "version": version,
                "name": Path(name).name,
                "extension": Path(name).suffix,
            }
        )
    except AccessError:
        return JsonResponse({"error": "Access denied"}, status=403)
    except FileNotFoundError:
        return JsonResponse({"error": "File not found"}, status=404)
    except UnicodeDecodeError:
        return JsonResponse({"error": "Binary file cannot be displayed"}, status=400)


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
    original's file and ``"untranslated": true``.
    """
    doc_type = request.GET.get("doc_type", "manuscript")
    language = request.GET.get("language", "")
    original, others = paper_languages(project.files)
    if language and language not in (original, *others):
        return JsonResponse({"error": "The paper has no such language"}, status=400)
    sections = _sections(project, doc_type)
    if language in others:
        sections = _translated(project, sections, _sections(project, doc_type, language))
    return JsonResponse({"doc_type": doc_type, "sections": sections})


def _translated(project, originals: list, translations: list) -> list:
    """The original's order; then what only the translation has."""
    there = {section["filename"]: section for section in translations}
    listed = [
        there.pop(section["filename"], None) or section | {"untranslated": True}
        for section in originals
    ]
    return listed + list(there.values())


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
    return sections
