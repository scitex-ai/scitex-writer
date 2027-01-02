#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compilation and PDF serving handlers."""

from __future__ import annotations

import json
import threading
import time

from django.http import FileResponse, JsonResponse
from scitex_logging import getLogger

from scitex_writer._compile._by_itself import Job, made_by_itself_here
from scitex_writer._compile._slot_queue import current_person
from scitex_writer._utils._paper_languages import paper_languages
from scitex_writer._utils._pdf_places import places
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
#: How long the button waits until a PDF made by itself has ended.
MAKES_WAY_SECONDS = 5.0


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
    from scitex_writer._compile._by_itself import (
        CalledOff,
        made_by_itself_here,
        made_from,
        state_of,
        working_on,
    )
    from scitex_writer.compile import compiling_for

    job, wanted = project._job, (doc_type, language, dark_mode)
    folder = WHOLE_PDFS.get(doc_type, "").partition("/")[0]
    remembers = made_by_itself_here() and bool(folder)
    try:
        before = state_of(project.files, folder, language) if remembers else {}
        # A thread starts without the request's person.
        with compiling_for(person), working_on(job):
            _compile_now(project, doc_type, draft, dark_mode, claims_store, language)
        if remembers and _was_answered(project._compile_result):
            after = state_of(project.files, folder, language)
            project._made_from[wanted] = made_from(before, after, job.made)
    except CalledOff:
        project._compile_result = {"success": False, "called_off": True}
    finally:
        project._job, project._compiling = None, False


def _was_answered(result) -> bool:
    """The engine said yes or no to this text; asking again changes nothing."""
    from scitex_writer._compile._diagnostics import explain_failure

    if not isinstance(result, dict):
        return False
    failure = explain_failure(result)
    return failure is None or not failure["server_side"]


def _is_the_one_of_now(project, doc_type: str, language, dark_mode: bool) -> bool:
    """Whether the paper is still what its last PDF was made from."""
    from scitex_writer._compile._by_itself import state_of

    made = project._made_from.get((doc_type, language, dark_mode))
    folder = WHOLE_PDFS[doc_type].partition("/")[0]
    return made is not None and made == state_of(project.files, folder, language)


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


def _makes_way(project) -> bool:
    """A PDF nobody asked for makes way for the button, which wants the text of now."""
    job = project._job
    if job is None or not job.by_itself:
        return False
    job.call_off()
    until = time.monotonic() + MAKES_WAY_SECONDS
    while project._compiling and time.monotonic() < until:
        time.sleep(0.05)
    return not project._compiling


def handle_compile(request, project):
    if request.method != "POST":
        _refuse(project, "method-not-allowed", None, f"{request.method} to compile")
        return JsonResponse({"error": "POST required"}, status=405)
    try:
        data = json.loads(request.body) if request.body else {}
    except json.JSONDecodeError:
        data = {}

    by_itself = data.get("by_itself") is True
    if by_itself and not made_by_itself_here():
        return JsonResponse({"status": "off"})
    if by_itself and project._compiling:
        return JsonResponse({"status": "running"})
    if project._compiling and not _makes_way(project):
        _refuse(project, "busy", None, "Compilation already in progress")
        busy = {"error": "Compilation already in progress"}
        job = project._job
        if job is not None and job.by_itself:
            # Called off, and not at a place yet where it can stop: ask again.
            busy["code"] = "making_way"
        return JsonResponse(busy, status=409)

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
    if by_itself and doc_type not in WHOLE_PDFS:
        return JsonResponse({"error": f"Unknown doc_type: {doc_type}"}, status=400)
    if by_itself and _is_the_one_of_now(project, doc_type, language, dark_mode):
        return JsonResponse({"status": "kept"})
    project.dark_mode = dark_mode

    claims_store = _claims_store(request)

    with project._lock:
        if project._compiling:  # another request was faster
            if by_itself:
                return JsonResponse({"status": "running"})
            error = "Compilation already in progress"
            return JsonResponse({"error": error}, status=409)
        project._compiling = True
        project._job = Job(by_itself)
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

    result, job = project._compile_result, project._job
    if job is not None:
        job.wanted()
    called_off = bool(isinstance(result, dict) and result.get("called_off"))
    told = project._compiling or result is None or called_off
    failure = None if told else explain_failure(result)
    return JsonResponse(
        {
            "compiling": project._compiling,
            "called_off": called_off,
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


def _section_texts(project, doc_type: str, language: str):
    """``(path, text)`` of each section that can be read, as the page lists them."""
    from .files import _sections

    for section in _sections(project, doc_type, language):
        try:
            yield section["path"], project.files.read_text(section["path"])
        except UNREADABLE:
            continue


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

    if request.GET.get("places") == "1":
        with pdf:
            found = places(pdf, _section_texts(project, doc_type, language))
        return JsonResponse({"places": found})

    as_attachment = request.GET.get("download") in ("1", "true")
    return FileResponse(
        pdf,
        content_type="application/pdf",
        filename=rel_path.rsplit("/", 1)[-1],
        as_attachment=as_attachment,
    )
