#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""File tree and file read/write handlers."""

from __future__ import annotations

import json
from pathlib import Path

from django.http import JsonResponse

from scitex_writer._utils._workspace_files import AccessError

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
    """GET: read file; POST: save file."""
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
            files.write_text(rel_path, content, inside=files.workspace)
            return JsonResponse({"success": True, "path": rel_path})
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
        content = files.read_text(rel_path, inside=files.workspace)
        return JsonResponse(
            {
                "path": rel_path,
                "content": content,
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


def handle_sections(request, project):
    doc_type = request.GET.get("doc_type", "manuscript")
    dir_map = {
        "manuscript": "01_manuscript/contents",
        "supplementary": "02_supplementary/contents",
        "revision": "03_revision/contents",
        "shared": "00_shared",
    }
    content_dir = project.project_dir / dir_map.get(doc_type, "01_manuscript/contents")
    sections = []
    if content_dir.exists():
        for f in sorted(content_dir.glob("*.tex")):
            sections.append(
                {
                    "name": f.stem,
                    "path": str(f.relative_to(project.project_dir)),
                    "filename": f.name,
                }
            )
    return JsonResponse({"doc_type": doc_type, "sections": sections})
