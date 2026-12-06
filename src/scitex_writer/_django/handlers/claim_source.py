#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Where a number in the manuscript may come from: the editor's "Link to source".

Two jobs, both about the project boundary of a claim's source file:

* :func:`handle_claim_sources` lists the project's data files a number can be
  linked to. In a hub project the writer workspace is ``<project>/.scitex/
  writer`` while the analysis outputs live at the project root, so the
  workspace file tree (``api/files``) never shows them. The list is anchored
  at the same root claims resolve relative paths against
  (:func:`~scitex_writer._mcp.handlers._claim_paths._claim_path_roots`).
* :func:`outside_project` refuses a source path that leaves the project (an
  absolute path, ``..``), so a web request can never bind a claim to a file of
  another tenant or of the server.
"""

from __future__ import annotations

from pathlib import Path

from django.http import JsonResponse

#: File types that hold analysis outputs a manuscript number is read from.
SOURCE_EXTENSIONS = frozenset(
    {
        ".csv",
        ".tsv",
        ".json",
        ".yaml",
        ".yml",
        ".txt",
        ".xlsx",
        ".parquet",
        ".npy",
        ".npz",
        ".pkl",
        ".h5",
        ".mat",
    }
)

#: Never descended into: VCS, caches, environments, private scratch.
_SKIP_DIRS = frozenset(
    {
        ".git",
        "__pycache__",
        "node_modules",
        ".tox",
        ".venv",
        "venv",
        "GITIGNORED",
        ".claude",
    }
)

#: Upper bound on listed files, so a huge project cannot stall the dialog.
MAX_SOURCES = 2000


def source_root(project_dir: Path) -> Path:
    """The directory claim source paths are relative to (the project root)."""
    from ..._mcp.handlers._claim_paths import _claim_path_roots

    return _claim_path_roots(Path(project_dir).resolve())[-1]


def list_sources(project_dir: Path) -> list[str]:
    """Project-relative paths of data files, sorted, at most :data:`MAX_SOURCES`."""
    root = source_root(project_dir)
    found: list[str] = []
    stack = [root]
    while stack and len(found) < MAX_SOURCES:
        current = stack.pop()
        try:
            entries = sorted(current.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        for entry in entries:
            if entry.name.startswith(".") or entry.name in _SKIP_DIRS:
                continue
            if entry.is_symlink():
                continue
            if entry.is_dir():
                stack.append(entry)
            elif entry.suffix.lower() in SOURCE_EXTENSIONS:
                found.append(entry.relative_to(root).as_posix())
                if len(found) >= MAX_SOURCES:
                    break
    return sorted(found)


def outside_project(project_dir: Path, relative: str | None) -> bool:
    """True when ``relative`` is absolute or resolves outside the project root."""
    if not relative:
        return False
    if Path(relative).is_absolute():
        return True
    root = source_root(project_dir)
    try:
        return not (root / relative).resolve().is_relative_to(root)
    except (OSError, RuntimeError):
        return True


def handle_claim_sources(request, project):
    """GET: ``{"success": true, "files": [<project-relative path>, ...]}``."""
    return JsonResponse(
        {"success": True, "files": list_sources(Path(project.project_dir))}
    )


__all__ = [
    "MAX_SOURCES",
    "SOURCE_EXTENSIONS",
    "handle_claim_sources",
    "list_sources",
    "outside_project",
    "source_root",
]

# EOF
