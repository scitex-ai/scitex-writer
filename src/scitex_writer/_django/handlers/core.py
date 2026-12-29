#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Core handlers: health check, project info."""

from __future__ import annotations

from django.http import JsonResponse
from scitex_logging import getLogger

from .compile import whole_pdfs

logger = getLogger(__name__)


def handle_ping(request, project):
    return JsonResponse({"status": "ok"})


def _missing_parts(project_dir) -> list:
    """What this paper needs and the server lacks, for the editor's banner."""
    from scitex_writer._compile._turned_off import engine_stays_out
    from scitex_writer._core._system_check import missing_for_paper

    if engine_stays_out():
        return []  # compiled elsewhere, or not at all: this machine's do not count
    try:
        return [part.to_dict() for part in missing_for_paper(project_dir)]
    except Exception:
        logger.exception("The check of the server's LaTeX parts failed")
        return []


def handle_project_info(request, project):
    from scitex_writer._compile._by_itself import made_by_itself_here
    from scitex_writer._compile._turned_off import compiling_is_off
    from scitex_writer._utils._paper_languages import (
        original_is_kept,
        paper_languages,
    )

    project_dir = project.project_dir
    doc_types = []
    for name, subdir in [
        ("manuscript", "01_manuscript"),
        ("supplementary", "02_supplementary"),
        ("revision", "03_revision"),
    ]:
        if (project_dir / subdir).exists():
            doc_types.append(name)

    original, others = paper_languages(project.files)
    languages = {"original": original, "others": others}
    if original_is_kept(project.files):
        languages["original_is_kept"] = True  # only shown, never written on
    return JsonResponse(
        {
            "project_dir": str(project_dir),
            "project_name": _project_name(request, project_dir),
            "doc_types": doc_types,
            "languages": languages,
            # Made before: the editor opens with the whole paper (compile.ts).
            "whole_pdfs": whole_pdfs(project),
            # True: the editor starts no compile and says so (compile.ts).
            "compile_off": compiling_is_off(),
            # Only where it is so: the page makes no request for it elsewhere.
            **({"whole_by_itself": True} if made_by_itself_here() else {}),
            "missing_parts": _missing_parts(project_dir),
            "has_shared": (project_dir / "00_shared").exists(),
        }
    )


def _project_name(request, project_dir) -> str:
    """The host's name for the project, else the project's folder.

    The workspace is often ``<project>/.scitex/writer``: its own folder name
    ("writer") says nothing.
    """
    from scitex_writer._ports.project_figures import project_root_of

    access = getattr(request, "writer_project_access", None)
    return getattr(access, "name", "") or project_root_of(project_dir).name
