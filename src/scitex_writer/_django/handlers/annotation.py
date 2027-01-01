#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Annotation handlers — thin Django wrappers over ``scitex_writer._annotations``.

Spike 0 of the PDF-annotation → agent-feedback loop
(``docs/04_DESIGN_PDF_ANNOTATION_FEEDBACK_LOOP.md`` §3, §6.1): POST + GET
only, ``kind=text_comment``, ``source_ref`` page-only. Mirrors the
``scholar.py`` POST idiom and the model-less thin-wrapper layering of
``claim.py``. All persist / resolve / emit logic lives in the
framework-agnostic ``_annotations`` module.
"""

from __future__ import annotations

import json

from django.http import JsonResponse
from scitex_logging import getLogger

from ..._annotations import (
    AnnotationStoreUnavailable,
    add_annotation,
    list_annotations,
)

from .._editing_now import name_of_sender
from .._host_boundary import for_who_works_on_it, standalone, works_on_it

logger = getLogger(__name__)

#: Machine reason in every "store unavailable" answer, for clients to branch on.
STORE_UNAVAILABLE = "annotation-store-unavailable"


def _scope_for(project) -> str:
    """The store scope for one manuscript: its project directory.

    The Django server serves arbitrary manuscript ``working_dir``s and the
    annotations store is one fleet-wide table, so the scope has to be the
    thing that distinguishes two manuscripts. That is the project ROOT PATH,
    not its basename — two checkouts named ``myproj`` are two manuscripts and
    must not share a feedback queue.
    """
    return str(project.project_dir)


def handle_add_annotation(request, project):
    """POST /api/annotations — persist one text-comment annotation and emit."""
    try:
        body = json.loads(request.body.decode() or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON"}, status=400)

    if isinstance(body, dict) and not standalone():
        # A shared paper: whose comment it is, the server says, not the request.
        body["author"] = name_of_sender(request)
    try:
        # The name of a card holds only the folder of the paper, and on a shared
        # server two people may call theirs the same.
        result = add_annotation(
            body, project=_scope_for(project), on_board=standalone()
        )
    except ValueError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    except AnnotationStoreUnavailable as exc:
        # A write must not pretend to succeed: a well-formed 503 the editor
        # can show ("comments are unavailable, try again"), never a bare 500.
        logger.warning("[Writer] annotation not saved: %s", exc)
        return JsonResponse(
            {
                "ok": False,
                "reason": STORE_UNAVAILABLE,
                "error": "Review comments are unavailable right now; try again later.",
            },
            status=503,
        )

    return JsonResponse(result)


def handle_list_annotations(request, project):
    """GET /api/annotations — list annotations (filter by doc_type/status/build_id).

    Every editor load asks for the current PDF's annotations, including before
    any PDF or annotation exists, so an unavailable store answers 200 with an
    empty list and ``available: false`` rather than failing the page load.
    Who only reads the paper is not shown them.
    """
    if not works_on_it(request):
        return for_who_works_on_it()
    try:
        annotations = list_annotations(
            project=_scope_for(project),
            doc_type=request.GET.get("doc_type") or None,
            status=request.GET.get("status") or None,
            build_id=request.GET.get("build_id") or None,
        )
    except AnnotationStoreUnavailable as exc:
        logger.warning("[Writer] annotations unavailable: %s", exc)
        return JsonResponse(
            {
                "annotations": [],
                "count": 0,
                "available": False,
                "reason": STORE_UNAVAILABLE,
            }
        )
    return JsonResponse(
        {"annotations": annotations, "count": len(annotations), "available": True}
    )
