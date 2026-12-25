#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bring a finished paper (ZIP, Word, one .tex) into the open project.

``GET`` names the papers that lie in the project's main folder. ``POST`` asks
twice: the first request only reads the paper and answers what would be
replaced; the second one carries the ``version`` of that answer and does it.
Nothing of the first request is kept on the server.
"""

from __future__ import annotations

import io
import tempfile
from pathlib import Path, PurePosixPath

from django.http import JsonResponse
from scitex_logging import getLogger

from scitex_writer._ports.project_figures import project_root_of
from scitex_writer._utils._workspace_files import UNREADABLE
from scitex_writer.migration._into_project import (
    ARCHIVE,
    ProjectChanged,
    bring_in,
    plan_import,
)
from scitex_writer.migration._paper import NOTES
from scitex_writer.migration._paper_file import (
    looks_like_paper,
    paper_suffix,
    read_paper_file,
)
from scitex_writer.migration._zip_files import MAX_ZIP_BYTES, ZipRefused

logger = getLogger(__name__)

_CHANGED = "Your project changed in the meantime. Nothing was replaced. Try again."
_NOT_POSSIBLE = "The paper could not be brought in. Your project is unchanged."
_COMPILING = "The PDF is being made. Wait until it is finished."
_MB = 1024 * 1024
_MOST_OFFERED = 20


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


def _papers_there(files) -> JsonResponse:
    """The papers in the project's main folder, and whether one was brought in."""
    top = project_root_of(files.workspace)
    found = [
        path.name
        for path in sorted(top.iterdir())
        if not path.is_symlink() and looks_like_paper(path)
    ]
    archive = files.workspace / ARCHIVE
    return JsonResponse(
        {
            "files": found[:_MOST_OFFERED],
            "imported": any(archive.glob("before-import-*/imported.*")),
        }
    )


def _chosen(request, files) -> tuple:
    """``(open file, name)``: sent along, or named by ``path`` in the project."""
    upload = request.FILES.get("paper")
    if upload is not None:
        return upload, upload.name
    name = request.POST.get("path", "")
    paper_suffix(name)
    top = project_root_of(files.workspace)
    try:
        with files.open(top / name, top) as stream:
            data = stream.read(MAX_ZIP_BYTES + 1)
    except UNREADABLE as error:  # gone, a folder, or outside the project
        raise ZipRefused("not_there") from error
    if len(data) > MAX_ZIP_BYTES:
        raise ZipRefused("zip_too_large", limit=MAX_ZIP_BYTES // _MB)
    return io.BytesIO(data), PurePosixPath(name).name


def handle_import_paper(request, project):
    """GET the papers there; POST ``paper`` or ``path``, and the ``version``."""
    files = project.files
    if request.method == "GET":
        return _papers_there(files)
    if "paper" not in request.FILES and not request.POST.get("path"):
        return _refusal("no_file", "Choose a file.", 400)
    version = request.POST.get("version", "")
    if version and project._compiling:
        return _refusal("compiling", _COMPILING, 409)
    top = project_root_of(files.workspace)
    with tempfile.TemporaryDirectory(prefix="scitex_paper_import_") as folder:
        try:
            source, name = _chosen(request, files)
            paper = read_paper_file(source, name, Path(folder), beside=top)
        except ZipRefused as refused:
            status = 413 if refused.code == "zip_too_large" else 400
            return _refusal(refused.code, str(refused), status, refused.values)
        try:
            if not version:
                return JsonResponse(_described(paper, plan_import(files, paper)))
            source.seek(0)
            plan, kept = bring_in(
                files, paper, version, source.read(), ending=paper_suffix(name)
            )
        except ProjectChanged:
            return _refusal("project_changed", _CHANGED, 409)
        except UNREADABLE:  # a folder has the name of a file, no right to write
            logger.exception("[Writer] a paper could not be brought in")
            return _refusal("not_possible", _NOT_POSSIBLE, 409)
    kept_in = (files.workspace / kept).relative_to(top).as_posix()
    return JsonResponse({**_described(paper, plan), "done": True, "kept_in": kept_in})
