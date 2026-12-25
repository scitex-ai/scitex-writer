"""Authorized section preview adapter over the package's snippet compiler."""

import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

from django.http import FileResponse, JsonResponse

from scitex_writer._utils._workspace_files import UNREADABLE, AccessError

_PREVIEW_ID = re.compile(r"[a-f0-9]{32}")


def _artifact(project, preview_id):
    """The workspace-relative PDF of a preview, ``None`` when it may not be used."""
    if not isinstance(preview_id, str) or not _PREVIEW_ID.fullmatch(preview_id):
        return None
    name = f".preview/section-{preview_id}.pdf"
    return name if _allowed(project, name) else None


def _allowed(project, name):
    """Whether ``name`` is a place inside the workspace."""
    try:
        project.files.place(name, project.files.workspace)
    except AccessError:
        return False
    return True


def _preamble_fingerprint(project, document="01_manuscript"):
    """Digest of the project files the section compile reads besides its text.

    The section preview compiles in its document's preamble (``base.tex`` and
    the shared styles and generated macros it inputs, such as the
    ``\\vclaim`` values), so those files are part of what the PDF shows. A
    preview cached on the section text alone kept showing ``[claim:<id>]``
    after the values were recorded, for as long as the text was unchanged.
    """
    from scitex_writer._compile.content import (
        PROJECT_PREAMBLE_FILES,
        preamble_source_files,
    )

    root = Path(project.project_dir)
    relatives = list(PROJECT_PREAMBLE_FILES) + [
        path.relative_to(root).as_posix()
        for path in preamble_source_files(str(root), document)
    ]
    digest = hashlib.sha256()
    for relative in relatives:
        digest.update(relative.encode() + b"\0")
        try:
            digest.update(
                project.files.read_bytes(relative, project.files.workspace)
            )
        except UNREADABLE:
            pass
        digest.update(b"\0")
    return digest.hexdigest()


def _picture_fingerprint(project, content):
    """The state of the pictures the section includes: they are in the PDF too."""
    from scitex_writer._compile.content import project_pictures

    root = str(project.project_dir)
    states = []
    for name, place in project_pictures(content, root).items():
        with project.files.open(place) as picture:
            state = os.fstat(picture.fileno())
        states.append([name, state.st_size, state.st_mtime_ns])
    return states


def _body_line_offset(result, name, content):
    """Lines the snippet wrapper puts before the section's first line."""
    if not result.temp_dir:
        return None
    try:
        wrapped = (Path(result.temp_dir) / f"{name}.tex").read_text(encoding="utf-8")
    except OSError:
        return None
    start = wrapped.find(content) if content else -1
    return wrapped.count("\n", 0, start) if start >= 0 else None


def _preview_failure(result, *, name, content, section_path):
    """Explain a failed section compile the way the full compile does.

    The preview's LaTeX log is analysed by the same rules as a full compile,
    and line numbers in the wrapper document are mapped back onto the section
    the user is editing, so the log offers "jump to line" into the editor.
    """
    from scitex_writer._compile._diagnostics import (
        analyse_latex_output,
        diagnostics_report,
        explain_failure,
    )
    from scitex_writer._compile._diagnostics._model import LatexDiagnostic

    timed_out = result.exit_code == 124
    log_text = ""
    if result.log_file:
        try:
            log_text = Path(result.log_file).read_text(
                encoding="utf-8", errors="replace"
            )
        except OSError:
            log_text = ""
    items = analyse_latex_output(
        compile_failed=True,
        log_text=log_text,
        console_text=(result.stdout or "") + "\n" + (result.stderr or ""),
        timed_out_after_seconds=60 if timed_out else None,
    )
    offset = _body_line_offset(result, name, content)
    items = [
        LatexDiagnostic(
            **{**item.to_dict(), "file": section_path, "line": item.line - offset}
        )
        if offset is not None and item.line and item.line > offset
        else LatexDiagnostic(**{**item.to_dict(), "file": None, "line": None})
        for item in items
    ]
    try:
        diagnostics = diagnostics_report(
            items,
            exit_code=result.exit_code,
            timed_out_after_seconds=60 if timed_out else None,
        )
    except ImportError:
        diagnostics = {"items": [item.to_dict() for item in items], "log_path": None}
    failure = explain_failure(
        {
            "success": False,
            "reason": "timeout" if timed_out else None,
            "diagnostics": diagnostics,
            "error": result.message,
            "stderr": result.stderr,
        }
    )
    return diagnostics, failure


def handle_section_preview(request, project):
    """Compile the current buffer without saving or overwriting manuscript PDF."""
    from scitex_writer import __version__
    from scitex_writer import compile as writer_compile
    from scitex_writer._compile.content import section_document

    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON"}, status=400)
    if not isinstance(data, dict):
        return JsonResponse({"error": "Expected a JSON object"}, status=400)
    path = data.get("section_path")
    content = data.get("content")
    if not isinstance(path, str) or not isinstance(content, str):
        return JsonResponse(
            {"error": "Section path and content are required"}, status=400
        )
    if not _allowed(project, path) or not _allowed(project, ".preview"):
        return JsonResponse({"error": "Access denied"}, status=403)
    if not project.files.is_file(path) or Path(path).suffix != ".tex":
        return JsonResponse({"error": "Section is not a TeX file"}, status=400)
    if len(content.encode("utf-8")) > 1_000_000:
        return JsonResponse({"error": "Section preview is too large"}, status=413)
    color = "dark" if data.get("dark_mode") else "light"
    document = section_document(path)
    preview_id = hashlib.sha256(
        json.dumps(
            [
                path,
                content,
                color,
                __version__,
                _preamble_fingerprint(project, document),
                _picture_fingerprint(project, content),
            ],
            ensure_ascii=False,
        ).encode()
    ).hexdigest()[:32]
    artifact = _artifact(project, preview_id)
    if artifact is None:
        return JsonResponse({"error": "Access denied"}, status=403)
    if project.files.is_file(artifact):
        return JsonResponse(
            {
                "success": True,
                "preview_id": preview_id,
                "section_path": path,
                "cached": True,
            }
        )
    if data.get("existing_only"):
        # Asked by the editor while compiling is turned off: never compile.
        return JsonResponse({"success": False, "section_path": path})
    result = writer_compile.content(
        content,
        project_dir=str(project.project_dir),
        color_mode=color,
        name=f"section-{preview_id}",
        timeout=60,
        document=document,
    )
    try:
        if not result.success or not project.files.is_file(artifact):
            diagnostics, failure = _preview_failure(
                result,
                name=f"section-{preview_id}",
                content=content,
                section_path=path,
            )
            return JsonResponse(
                {
                    "success": False,
                    "section_path": path,
                    "error": result.message or "Section preview failed",
                    "log": (result.stdout + "\n" + result.stderr)[-400_000:],
                    "diagnostics": diagnostics,
                    "failure": failure,
                }
            )
        return JsonResponse(
            {
                "success": True,
                "preview_id": preview_id,
                "section_path": path,
                "cached": False,
            }
        )
    finally:
        # The existing compiler creates a private scratch directory per call.
        # Keep only its atomically published project preview PDF.
        if result.temp_dir:
            scratch = Path(result.temp_dir)
            if scratch.parent.resolve() == Path(
                tempfile.gettempdir()
            ).resolve() and scratch.name.startswith(
                f"scitex_content_section-{preview_id}_"
            ):
                shutil.rmtree(scratch)


def handle_section_pdf(request, project):
    preview_id = request.GET.get("preview_id", "")
    artifact = _artifact(project, preview_id)
    if artifact is None:
        return JsonResponse({"error": "Access denied"}, status=403)
    try:
        pdf = project.files.open(artifact, project.files.workspace)
    except FileNotFoundError:
        return JsonResponse({"error": "Section preview not found"}, status=404)
    return FileResponse(
        pdf,
        content_type="application/pdf",
        as_attachment=request.GET.get("download") == "1",
        filename="section.pdf",
    )
