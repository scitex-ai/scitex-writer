#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compilation and PDF serving handlers."""

from __future__ import annotations

import json
import threading

from django.http import FileResponse, JsonResponse
from scitex_logging import getLogger

from scitex_writer._utils._paper_languages import paper_languages
from scitex_writer._utils._workspace_files import UNREADABLE


logger = getLogger(__name__)


def _refuse(project, reason: str, doc_type, detail: str) -> None:
    """Record that the HTTP layer declined to start a compile.

    These are REFUSALS, not compile failures: the engine never ran, and a
    reader of the event log must be able to see that without the browser.
    That distinction is the whole reason the log exists -- see
    :mod:`scitex_writer._compile._event_log`.
    """
    from scitex_writer._compile._event_log import EVENT_REFUSAL, record_event

    record_event(
        project.project_dir,
        EVENT_REFUSAL,
        reason=reason,
        doc_type=doc_type,
        entry_point="django",
        detail=detail,
    )


MAX_FULL_LOG_CHARS = 400_000


def _full_log_text(project, result: dict) -> str:
    """The console output plus the LaTeX log, for the editor's "Show full log"."""
    parts = [result.get("stdout") or "", result.get("stderr") or ""]
    log_path = (result.get("diagnostics") or {}).get("log_path")
    if log_path:
        try:
            parts.append(project.files.read_text(log_path, errors="replace"))
        except UNREADABLE:
            pass
    if not any(parts):
        parts.append(result.get("error") or "")
    text = "\n".join(part for part in parts if part)
    return text[-MAX_FULL_LOG_CHARS:]


def _claims_store(request):
    """The host's claim store for this request's project, or None.

    Resolved HERE, while the request is in hand; the compile thread gets only
    the plain values. ``None`` means "no host" (standalone mode, or a host that
    authorized no project): the environment-resolved store, unchanged.
    ``ClaimsStore.none()`` means the host has no store for this project, and
    the compile refuses a manuscript with claims instead of guessing one.
    """
    access = getattr(request, "writer_project_access", None)
    if access is None:
        return None
    from scitex_writer.compile import ClaimsStore

    try:
        from scitex_sdk import host
    except ImportError:
        return ClaimsStore.none()
    try:
        store = host.store_access(request, str(access.id))
    except host.CapabilityUnavailable:
        return ClaimsStore.none()
    return ClaimsStore(dsn=store.dsn, project_scope=store.project_scope)


def _do_compile(
    project,
    doc_type: str,
    draft: bool,
    dark_mode: bool,
    claims_store=None,
    person=None,
    language=None,
) -> None:
    from scitex_writer.compile import compiling_for

    with compiling_for(person):  # a thread starts without the request's
        _compile_now(project, doc_type, draft, dark_mode, claims_store, language)


def _compile_now(project, doc_type, draft, dark_mode, claims_store, language) -> None:
    from scitex_writer import compile as sw_compile
    from scitex_writer._compile._diagnostics import (
        REFUSAL_REASON_ATTR,
        diagnose_exception,
        explain_failure,
        explain_reason,
    )
    from scitex_writer._compile._event_log import EVENT_FAILURE, record_event

    project_str = str(project.project_dir)
    # ``claims_store`` arrives as an argument: a thread starts with an EMPTY
    # context, so the compile functions enter the store's context in THIS
    # thread. The process environment is never touched.
    kwargs = {
        "draft": draft,
        "dark_mode": dark_mode,
        "quiet": True,
        "claims_store": claims_store,
    }
    try:
        if doc_type == "manuscript":
            result = sw_compile.manuscript(project_str, language=language, **kwargs)
        elif doc_type == "supplementary":
            result = sw_compile.supplementary(project_str, language=language, **kwargs)
        elif doc_type == "revision":
            result = sw_compile.revision(project_str, **kwargs)
        else:
            error = f"Unknown doc_type: {doc_type}"
            _refuse(project, "bad-request", doc_type, error)
            result = {
                "success": False,
                "reason": "bad-request",
                "error": error,
                "diagnostics": diagnose_exception(
                    error, hint=explain_reason("bad-request")[1]
                ),
            }

        project._compile_result = result
        if isinstance(result, dict):
            project._compile_log = result.get("log") or _full_log_text(project, result)
        else:
            project._compile_log = str(result)
        failure = explain_failure(result) if isinstance(result, dict) else None
        if failure and failure["server_side"]:
            detail = project._compile_log[-4000:]
            logger.error(
                "Full compile failed on the server: %s\n%s", failure["reason"], detail
            )
    except Exception as exc:
        # The compile layer records its own outcomes; this catches what
        # escaped it. Claims render / version stamp raise BEFORE the engine,
        # record their own refusal and tag the exception with its reason: that
        # is a refusal already written down, so it is NOT recorded again as a
        # failure. Anything else landing here is a failure no lower layer saw.
        reason = getattr(exc, REFUSAL_REASON_ATTR, None)
        if reason is None:
            reason = "exception"
            record_event(
                project.project_dir,
                EVENT_FAILURE,
                reason=reason,
                doc_type=doc_type,
                entry_point="django",
                detail=f"{type(exc).__name__}: {exc}",
            )
        logger.error("Full compile failed: %s", reason, exc_info=exc)
        cause = reason if reason != "exception" else "unknown"
        project._compile_result = {
            "success": False,
            "reason": reason,
            "error": str(exc),
            "diagnostics": diagnose_exception(
                exc, cause=cause, hint=explain_reason(reason)[1]
            ),
        }
        project._compile_log = f"{type(exc).__name__}: {exc}"
    finally:
        project._compiling = False


def handle_compile(request, project):
    if request.method != "POST":
        _refuse(project, "method-not-allowed", None, f"{request.method} to compile")
        return JsonResponse({"error": "POST required"}, status=405)
    if project._compiling:
        _refuse(project, "busy", None, "Compilation already in progress")
        return JsonResponse({"error": "Compilation already in progress"}, status=409)

    try:
        data = json.loads(request.body) if request.body else {}
    except json.JSONDecodeError:
        data = {}

    doc_type = data.get("doc_type", "manuscript")
    draft = bool(data.get("draft", False))
    # A translation has its own PDF; "" and None are the original.
    language = data.get("language") or None
    if language and not translated_pdf(project, doc_type, language):
        error = f"{doc_type} is not there in this language: {language!r}"
        _refuse(project, "bad-request", doc_type, error)
        return JsonResponse({"error": error}, status=400)
    # Dark mode from request body (current UI theme) falls back to
    # ProjectState.dark_mode which is persisted per-project.
    dark_mode = bool(data.get("dark_mode", project.dark_mode))
    project.dark_mode = dark_mode

    from scitex_writer._compile._slot_queue import current_person

    claims_store = _claims_store(request)

    project._compiling = True
    project._compile_log = ""
    project._compile_result = None

    thread = threading.Thread(
        target=_do_compile,
        args=(
            project,
            doc_type,
            draft,
            dark_mode,
            claims_store,
            current_person(),
            language,
        ),
        daemon=True,
    )
    thread.start()

    return JsonResponse(
        {
            "status": "started",
            "doc_type": doc_type,
            "dark_mode": dark_mode,
            "language": language,
        }
    )


def handle_compile_status(request, project):
    """Compile progress and outcome.

    ``failure`` is ``None`` while compiling or after a success; after a refusal
    or failure it says why in words (``reason``, ``title``, ``next_step``,
    ``detail``) so the editor can show more than a red lamp.

    ``queue`` and ``preview_queue`` are ``{"place", "waiting", "behind_own"}`` while the paper
    or a section preview waits for a free compile place of the server.
    """
    from scitex_writer._compile._diagnostics import explain_failure
    from scitex_writer._compile._slots import queue_place

    result = project._compile_result
    failure = None if project._compiling or result is None else explain_failure(result)
    return JsonResponse(
        {
            "compiling": project._compiling,
            "result": result,
            "failure": failure,
            "log": project._compile_log,
            "queue": queue_place(project.project_dir),
            "preview_queue": queue_place(project.project_dir, "content"),
        }
    )


#: The PDF of each whole document, in the workspace.
WHOLE_PDFS = {
    "manuscript": "01_manuscript/manuscript.pdf",
    "supplementary": "02_supplementary/supplementary.pdf",
    "revision": "03_revision/revision.pdf",
}


def translated_pdf(project, doc_type, language) -> str | None:
    """The PDF of a document in another language of the paper, else ``None``.

    The answer to the reviewers has no translation of its own.
    """
    if doc_type not in ("manuscript", "supplementary"):
        return None
    if language not in paper_languages(project.files)[1]:
        return None
    return WHOLE_PDFS[doc_type].replace(".pdf", f".{language}.pdf")


def pdfs_made(project) -> dict[str, str]:
    """What was made before, and where: ``manuscript``, ``manuscript.ja``, ..."""
    made = dict(WHOLE_PDFS)
    for language in paper_languages(project.files)[1]:
        for doc_type in WHOLE_PDFS:
            if pdf := translated_pdf(project, doc_type, language):
                made[f"{doc_type}.{language}"] = pdf
    return {name: pdf for name, pdf in made.items() if project.files.is_file(pdf)}


def whole_pdfs(project) -> list[str]:
    return list(pdfs_made(project))


def handle_pdf(request, project):
    doc_type = request.GET.get("doc_type", "manuscript")
    language = request.GET.get("language", "")
    rel_path = WHOLE_PDFS.get(doc_type)
    if rel_path and language:
        rel_path = translated_pdf(project, doc_type, language)
    if not rel_path:
        return JsonResponse({"error": f"Unknown doc_type: {doc_type}"}, status=400)

    try:
        pdf = project.files.open(rel_path)
    except FileNotFoundError:
        return JsonResponse({"error": "PDF not found. Compile first."}, status=404)

    as_attachment = request.GET.get("download") in ("1", "true")
    return FileResponse(
        pdf,
        content_type="application/pdf",
        filename=rel_path.rsplit("/", 1)[-1],
        as_attachment=as_attachment,
    )
