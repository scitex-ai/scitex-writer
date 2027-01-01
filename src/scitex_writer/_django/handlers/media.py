#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Figures + tables handlers — list scitex-writer's caption_and_media files.

A figure/table "entry" in a scitex-writer project is a `.tex` file under
`{doc}/contents/figures/caption_and_media/` or the parallel `tables/`
directory. The compile script auto-discovers them; the writer UI needs the
same list to populate the insert-figure / insert-table panels.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from urllib.parse import urlencode

from django.http import FileResponse, Http404, JsonResponse
from scitex_sdk.file_versions import FileBusy
from scitex_sdk.host import CapabilityUnavailable

from scitex_writer._compile._unwritten import example_tables
from scitex_writer._mcp.handlers._figures_media import untouched_examples
from scitex_writer._ports.project_figures import (
    ProjectFigureError,
    add_project_figure,
    list_project_figures,
    project_root_of,
)
from scitex_writer._ports.thumbnails import (
    ensure_thumbnail,
    find_media_for_stem,
)
from scitex_writer._utils._bib_fields import plain, value_at
from scitex_writer._utils._workspace_files import UNREADABLE, WorkspaceFiles

# App-relative, like every endpoint the client calls: the browser resolves it
# against its own API base and adds the project selector (``resourceUrl``).
# Never prefix the mount here; the client would stack it a second time.
THUMBNAIL_ENDPOINT = "api/thumbnail"


def _thumbnail_url(query: dict[str, str]) -> str:
    return THUMBNAIL_ENDPOINT + "?" + urlencode(query)


def _list_media(
    files: WorkspaceFiles,
    doc_type: str,
    kind: str,
) -> list[dict]:
    """kind: 'figures' | 'tables'."""
    project_dir = files.workspace
    doc_map = {
        "manuscript": "01_manuscript",
        "supplementary": "02_supplementary",
        "revision": "03_revision",
    }
    doc_root = project_dir / doc_map.get(doc_type, "01_manuscript")
    media_dir = doc_root / "contents" / kind / "caption_and_media"

    # The template's own figures and tables: shown here, not in the PDF.
    examples = (
        untouched_examples(media_dir, media_dir / "jpg_for_compilation")
        if kind == "figures"
        else example_tables(media_dir)
    )
    entries = []
    for name in files.names(media_dir, "*.tex"):
        tex = media_dir / name
        text = _text_of(files, tex.relative_to(project_dir))
        label = _extract_label(text)
        media = find_media_for_stem(media_dir, tex.stem)
        thumb_url: str | None = None
        if media is not None:
            try:
                # The workspace-relative name, not its link target: media
                # linked from the project root (project figures) resolve
                # outside the workspace, and the thumbnail handler checks the
                # resolved file against the project root itself.
                media_rel = media.relative_to(project_dir)
                thumb_url = _thumbnail_url({"kind": kind, "path": str(media_rel)})
            except ValueError:
                thumb_url = None
        entries.append(
            {
                "name": tex.stem,
                "path": str(tex.relative_to(project_dir)),
                "label": label,
                "caption": _extract_caption(text),
                "insert": f"\\ref{{{label}}}" if label else f"\\ref{{{tex.stem}}}",
                "media_path": str(media.relative_to(project_dir)) if media else None,
                "media_ext": media.suffix.lower() if media else None,
                "thumbnail_url": thumb_url,
                "example": tex.stem in examples,
            }
        )
    return entries


def _text_of(files: WorkspaceFiles, tex: Path) -> str:
    try:
        return files.read_text(tex, errors="ignore")
    except UNREADABLE:
        return ""


def _extract_label(text: str) -> str | None:
    r"""What stands in ``\label{...}``."""
    match = re.search(r"\\label\{([^}]+)\}", text)
    return match.group(1) if match else None


def _extract_caption(text: str) -> str:
    r"""What stands in ``\caption{...}``, in words."""
    match = re.search(r"\\caption\*?\s*(?=\{)", re.sub(r"(?<!\\)%.*", "", text))
    return plain(value_at(match.string, match.end())[0]) if match else ""


def handle_figures(request, project):
    doc_type = request.GET.get("doc_type", "manuscript")
    return JsonResponse(
        {
            "doc_type": doc_type,
            "figures": _list_media(project.files, doc_type, "figures"),
        }
    )


def handle_tables(request, project):
    doc_type = request.GET.get("doc_type", "manuscript")
    return JsonResponse(
        {
            "doc_type": doc_type,
            "tables": _list_media(project.files, doc_type, "tables"),
        }
    )


def _project_root(request, project) -> Path:
    """The project root: the host-authorized root, else the workspace's parent."""
    access = getattr(request, "writer_project_access", None)
    if access is not None:
        return Path(access.root)
    return project_root_of(project.project_dir)


def handle_project_figures(request, project):
    """List images made elsewhere in the project (FigRecipe, scripts, figures/)."""
    doc_type = request.GET.get("doc_type", "manuscript")
    try:
        rows = list_project_figures(
            project.project_dir, _project_root(request, project), doc_type
        )
    except ProjectFigureError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    for row in rows:
        row["thumbnail_url"] = _thumbnail_url(
            {"kind": "figures", "scope": "project", "path": row["path"]}
        )
    return JsonResponse({"doc_type": doc_type, "figures": rows})


def handle_add_project_figure(request, project):
    """Copy one project image into the document and return its reference."""
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        return JsonResponse({"error": "invalid JSON body"}, status=400)
    source = data.get("path") if isinstance(data, dict) else None
    doc_type = (data.get("doc_type") if isinstance(data, dict) else None) or (
        "manuscript"
    )
    if not isinstance(source, str) or not source:
        return JsonResponse({"error": "path is required"}, status=400)
    caption = data.get("caption") or ""
    if not isinstance(caption, str):
        return JsonResponse({"error": "caption must be text"}, status=400)
    try:
        result = add_project_figure(
            project.project_dir,
            source,
            _project_root(request, project),
            doc_type,
            caption,
        )
    except ProjectFigureError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    except (FileBusy, CapabilityUnavailable):
        return JsonResponse(
            {"error": "Could not lock the manuscript. Try adding the figure again."},
            status=503,
        )
    return JsonResponse({"success": True, "doc_type": doc_type, **result})


def handle_thumbnail(request, project):
    """Serve a cached thumbnail PNG for a project-relative media path.

    ``scope=project`` names ``path`` from the project root (a project figure);
    otherwise from the writer workspace (caption_and_media). Either way the
    name must stay below its base, and the file it resolves to (through a
    media symlink, say) must stay inside the project root.
    """
    kind = request.GET.get("kind", "figures")
    rel = request.GET.get("path", "")
    if kind not in ("figures", "tables") or not rel:
        raise Http404("bad thumbnail request")
    root = _project_root(request, project)
    base = root if request.GET.get("scope") == "project" else project.project_dir
    name = os.path.normpath(rel)
    if os.path.isabs(name) or name == ".." or name.startswith(".." + os.sep):
        raise Http404("path escapes project")
    source = (base / name).resolve()
    try:
        source.relative_to(root.resolve())
    except ValueError:
        raise Http404("path escapes project")
    if not source.is_file():
        raise Http404("source missing")
    thumb = ensure_thumbnail(project.project_dir, kind, source)
    if thumb is None:
        raise Http404("thumbnail unavailable")
    try:
        picture = project.files.open(thumb.relative_to(project.project_dir))
    except UNREADABLE:
        raise Http404("thumbnail unavailable") from None
    return FileResponse(picture, content_type="image/png")
