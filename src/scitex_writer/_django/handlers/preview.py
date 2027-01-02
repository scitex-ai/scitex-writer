"""Authorized section preview adapter over the package's snippet compiler."""

import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path

from django.http import FileResponse, JsonResponse
from scitex_logging import getLogger

from scitex_writer._utils._paper_languages import in_language, without_language
from scitex_writer._utils._workspace_files import UNREADABLE, AccessError

logger = getLogger(__name__)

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
            digest.update(project.files.read_bytes(relative, project.files.workspace))
        except UNREADABLE:
            pass
        digest.update(b"\0")
    return digest.hexdigest()


def _body_line_offset(result, name, content):
    """Lines the snippet wrapper puts before the section's first line."""
    if not result.temp_dir:
        return None
    try:
        wrapped = (Path(result.temp_dir) / f"{name}.tex").read_text(encoding="utf-8")
    except OSError:
        return None
    # The engine may end a line of Japanese with "%", so no space is printed.
    wrapped, content = (part.replace("%\n", "\n") for part in (wrapped, content))
    start = wrapped.find(content) if content else -1
    return wrapped.count("\n", 0, start) if start >= 0 else None


def _located_items(result, name, content, section_path, **analysis):
    """What the preview's log says, with the line of the section it is about."""
    from scitex_writer._compile._diagnostics import analyse_latex_output
    from scitex_writer._compile._diagnostics._model import (
        MISSING_CHARACTER,
        LatexDiagnostic,
    )
    from scitex_writer._compile._diagnostics._rules import MISSING_CHARACTER_PATTERN

    log_text = ""
    if result.log_file:
        try:
            log_text = Path(result.log_file).read_text(
                encoding="utf-8", errors="replace"
            )
        except OSError:
            pass
    items = analyse_latex_output(
        log_text=log_text,
        console_text=(result.stdout or "") + "\n" + (result.stderr or ""),
        **analysis,
    )
    offset = _body_line_offset(result, name, content)

    def located(item):
        line = None
        if offset is not None and item.line and item.line > offset:
            line = item.line - offset
        elif item.cause == MISSING_CHARACTER:
            letter = MISSING_CHARACTER_PATTERN.search(item.message)["char"]
            before = content.partition(letter)[0]
            line = before.count("\n") + 1 if letter in content else None
        file = section_path if line else None
        return LatexDiagnostic(**{**item.to_dict(), "file": file, "line": line})

    return [located(item) for item in items]


def _preview_failure(result, *, name, content, section_path):
    """Explain a failed section compile the way the full compile does.

    The preview's LaTeX log is analysed by the same rules as a full compile,
    and line numbers in the wrapper document are mapped back onto the section
    the user is editing, so the log offers "jump to line" into the editor.
    """
    from scitex_writer._compile._content_slots import place_reason
    from scitex_writer._compile._diagnostics import diagnostics_report, explain_failure

    timed_out = result.exit_code == 124
    place = place_reason(result)
    items = _located_items(
        result,
        name,
        content,
        section_path,
        compile_failed=True,
        timed_out_after_seconds=60 if timed_out else None,
    )
    if place:
        items = []  # no engine ran, so there is no error of the text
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
            "reason": place or ("timeout" if timed_out else None),
            "diagnostics": diagnostics,
            "error": result.message,
            "stderr": result.stderr,
        }
    )
    if failure["server_side"]:
        # The page tells the author that it is our fault, so we must see it.
        logger.error(
            "Section preview failed on the server: %s\n%s",
            failure["reason"],
            (result.stderr or result.message or "")[-4000:],
        )
    return diagnostics, failure


def _with_front_matter(project, path, content):
    """The title and the authors together: each alone prints no page.

    In another language, a part without a translation is the original's.
    """
    opened, language = without_language(path)
    parts = {}
    for name in ("00_shared/title.tex", "00_shared/authors.tex"):
        if name == opened:
            parts[name] = content
            continue
        for place in ([in_language(name, language)] if language else []) + [name]:
            if project.files.is_file(place):
                try:
                    parts[name] = project.files.read_text(place, errors="replace")
                except UNREADABLE:
                    continue
                break
    return "\n".join(parts.values()) if opened in parts else content


def _notes_name(artifact):
    """The file beside a preview PDF that says what the PDF lacks."""
    return artifact.removesuffix(".pdf") + ".notes.json"


def _preview_notes(result, *, name, content, section_path):
    """Letters of the section that its preview PDF does not show, or ``None``."""
    from scitex_writer._compile._diagnostics import diagnostics_report
    from scitex_writer._compile._diagnostics._model import MISSING_CHARACTER

    items = [
        item
        for item in _located_items(
            result, name, content, section_path, compile_failed=False
        )
        if item.cause == MISSING_CHARACTER
    ]
    return diagnostics_report(items, exit_code=0) if items else None


def _read_notes(project, artifact):
    """The notes kept with a preview that was made earlier."""
    try:
        text = project.files.read_text(
            _notes_name(artifact), inside=project.files.workspace
        )
        return json.loads(text)
    except (*UNREADABLE, ValueError):
        return None


def handle_section_preview(request, project):
    """Compile the current buffer without saving or overwriting manuscript PDF."""
    from scitex_writer._compile.content import project_picture_digests, section_document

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
    body = _with_front_matter(project, path, content)
    color = "dark" if data.get("dark_mode") else "light"
    document = section_document(without_language(path)[0])
    try:
        pictures = project_picture_digests(body, str(project.project_dir))
    except UNREADABLE:
        return JsonResponse(
            {
                "success": False,
                "section_path": path,
                "error": "Could not read a figure. Preview the section again.",
            }
        )
    from scitex_writer._compile._confine import InputPathRefused
    from scitex_writer._compile._preview_snapshot import (
        fingerprint_preamble,
        snapshot_location,
    )
    from scitex_writer._compile._slot_files import SlotUnavailable
    from scitex_writer._compile._turned_off import compile_places

    in_slot = bool(compile_places())
    try:
        workspace = Path(project.project_dir)
        fingerprint = fingerprint_preamble(workspace, document, body, color, in_slot)
        preview_id = _preview_cache_id(
            path, body, color, in_slot, fingerprint, pictures
        )
        artifact, cached = _cached_preview(project, path, preview_id)
        if cached is not None:
            return cached
        if data.get("existing_only"):
            return JsonResponse({"success": False, "section_path": path})
        with tempfile.TemporaryDirectory(
            prefix="scitex_preview_preamble_"
        ) as directory:
            snapshot = Path(directory) / "workspace"
            frozen = fingerprint_preamble(
                workspace, document, body, color, in_slot, snapshot
            )
            if frozen != fingerprint:
                preview_id = _preview_cache_id(
                    path, body, color, in_slot, frozen, pictures
                )
                artifact, cached = _cached_preview(project, path, preview_id)
                if cached is not None:
                    return cached
            return _compile_preview(
                project,
                path,
                content,
                body,
                color,
                document,
                pictures,
                snapshot / snapshot_location(workspace, in_slot),
                preview_id,
                artifact,
            )
    except (InputPathRefused, SlotUnavailable, OSError, ValueError):
        return JsonResponse(
            {
                "success": False,
                "section_path": path,
                "error": "Could not prepare the project settings for preview.",
            }
        )


def _preview_cache_id(path, body, color, in_slot, fingerprint, pictures):
    from scitex_writer import __version__

    key = [
        path,
        body,
        color,
        __version__,
        in_slot,
        fingerprint,
        sorted(pictures.items()),
    ]
    return hashlib.sha256(json.dumps(key, ensure_ascii=False).encode()).hexdigest()[:32]


def _cached_preview(project, path, preview_id):
    artifact = _artifact(project, preview_id)
    if artifact is None:
        return None, JsonResponse({"error": "Access denied"}, status=403)
    if project.files.is_file(artifact):
        return artifact, JsonResponse(
            {
                "success": True,
                "preview_id": preview_id,
                "section_path": path,
                "cached": True,
                "diagnostics": _read_notes(project, artifact),
            }
        )
    return artifact, None


def _compile_preview(
    project,
    path,
    content,
    body,
    color,
    document,
    pictures,
    snapshot,
    preview_id,
    artifact,
):
    from scitex_writer import compile as writer_compile

    result = writer_compile.content(
        body,
        project_dir=str(project.project_dir),
        color_mode=color,
        name=f"section-{preview_id}",
        timeout=60,
        document=document,
        keep_aux=True,
        expected_project_pictures=pictures,
        _preamble_dir=str(snapshot),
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
        notes = _preview_notes(
            result,
            name=f"section-{preview_id}",
            content=content,
            section_path=path,
        )
        if notes:
            project.files.write_bytes(
                _notes_name(artifact),
                json.dumps(notes, ensure_ascii=False).encode(),
                project.files.workspace,
            )
        return JsonResponse(
            {
                "success": True,
                "preview_id": preview_id,
                "section_path": path,
                "cached": False,
                "diagnostics": notes,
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
        filename="section-preview.pdf",
    )
