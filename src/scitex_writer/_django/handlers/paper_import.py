#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bring a finished LaTeX paper (an Overleaf ZIP) into the open project.

The page asks twice. The first request only reads the ZIP and answers what
would be replaced; the second one carries the ``version`` of that answer and
does it. Nothing of the first request is kept on the server.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from django.http import JsonResponse

from scitex_logging import getLogger

from scitex_writer._ports.project_figures import project_root_of
from scitex_writer._utils._workspace_files import UNREADABLE
from scitex_writer.migration._into_project import (
    ProjectChanged,
    bring_in,
    plan_import,
)
from scitex_writer.migration._overleaf_import import read_overleaf_zip
from scitex_writer.migration._paper import NOTES
from scitex_writer.migration._zip_files import MAX_ZIP_BYTES, ZipRefused

logger = getLogger(__name__)

_CHANGED = "Your project changed in the meantime. Nothing was replaced. Try again."
_NOT_POSSIBLE = "The paper could not be brought in. Your project is unchanged."
_COMPILING = "The PDF is being made. Wait until it is finished."


def _refusal(code: str, error: str, status: int, values=None) -> JsonResponse:
    return JsonResponse(
        {"success": False, "code": code, "error": error, "values": values or {}},
        status=status,
    )


def _described(paper, plan) -> dict:
    return {
        "success": True,
        "version": plan.version,
        "title": paper.title,
        "authors": paper.authors.names,
        "abstract": bool(paper.abstract),
        "sections": [
            heading for found in paper.sections.headings.values() for heading in found
        ],
        "references": list(paper.bibliographies),
        "files": list(paper.files),
        "replaced": plan.replaced,
        "taken_out": plan.taken_out,
        "added": plan.added,
        "notes": [
            {
                "code": note.code,
                "names": note.names,
                "place": note.place,
                "text": NOTES[note.code].format(names=note.names, place=note.place),
            }
            for note in paper.notes
        ],
    }


def handle_import_paper(request, project):
    """POST ``paper`` (the ZIP) and, to do it, the ``version`` agreed to."""
    upload = request.FILES.get("paper")
    if upload is None:
        return _refusal("no_file", "Choose a ZIP file.", 400)
    if upload.size > MAX_ZIP_BYTES:
        refused = ZipRefused("zip_too_large", limit=MAX_ZIP_BYTES // (1024 * 1024))
        return _refusal(refused.code, str(refused), 413, refused.values)
    version = request.POST.get("version", "")
    if version and project._compiling:
        return _refusal("compiling", _COMPILING, 409)
    files = project.files
    with tempfile.TemporaryDirectory(prefix="scitex_paper_import_") as folder:
        try:
            paper = read_overleaf_zip(upload, Path(folder))
        except ZipRefused as refused:
            return _refusal(refused.code, str(refused), 400, refused.values)
        try:
            if not version:
                return JsonResponse(_described(paper, plan_import(files, paper)))
            upload.seek(0)
            plan, kept = bring_in(files, paper, version, original=upload.read())
        except ProjectChanged:
            return _refusal("project_changed", _CHANGED, 409)
        except UNREADABLE:  # a folder has the name of a file, no right to write
            logger.exception("[Writer] a paper could not be brought in")
            return _refusal("not_possible", _NOT_POSSIBLE, 409)
    place = files.workspace / kept
    kept_in = place.relative_to(project_root_of(files.workspace)).as_posix()
    return JsonResponse({**_described(paper, plan), "done": True, "kept_in": kept_in})
