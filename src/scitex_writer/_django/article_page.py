#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_django/article_page.py

"""An application's article bundle on its own page: read it, change its texts.

``article/?source=<app>&bundle=<id>`` is the page, ``article/data/`` what it
shows and ``article/save/`` (POST) where changed texts go. ``project_boundary``
checks login, CSRF and access to the project before anything here runs; the
project and the user handed to the application are the host's, never values
from the page. The application is found by its registered name
(:mod:`scitex_writer.article._sources`); Writer knows no application.
"""

from __future__ import annotations

import json

from django.core.exceptions import RequestDataTooBig
from django.http import HttpResponse, JsonResponse
from django.template.loader import render_to_string
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from scitex_sdk import host

from ..article import _sources
from ..article._tex import claim_text
from ._host_boundary import project_boundary, standalone

#: Said for a bundle that is not there AND for one that is not this user's.
NOT_FOUND = "This article does not exist, or you may not open it"


def _answer(payload: dict, status: int = 200) -> JsonResponse:
    response = JsonResponse(payload, status=status)
    response["Cache-Control"] = "no-store"
    return response


def _asked(request) -> tuple[object, str]:
    """The application object and the bundle id the address names."""
    if standalone():
        # Without a host there is no signed-in user to ask the application for.
        raise host.AccessError(NOT_FOUND, 404)
    source = _sources.find_source(request.GET.get("source", ""))
    bundle_id = request.GET.get("bundle", "")
    if source is None or not bundle_id or len(bundle_id) > 512:
        raise host.AccessError(NOT_FOUND, 404)
    return source, bundle_id


def _opened(request) -> tuple[object, str, _sources.OpenBundle]:
    source, bundle_id = _asked(request)
    opened = _sources.open_bundle(
        source, request.writer_project_access, request.user, bundle_id
    )
    if opened is None:
        raise host.AccessError(NOT_FOUND, 404)
    return source, bundle_id, opened


def _shown(bundle: dict, opened, bundle_id: str, can_edit: bool) -> dict:
    """What the page shows. All of it is text; the page never reads it as HTML."""
    texts = [{"item": "lead", "heading": "", "text": bundle["lead"]}] * (
        "lead" in bundle
    )
    texts += [
        {
            "item": f"sections/{i}",
            "heading": section["heading"],
            "text": section["body"],
        }
        for i, section in enumerate(bundle["sections"])
    ]
    return {
        "bundle_id": bundle_id,
        "version": opened.version,
        "can_edit": can_edit,
        "pdf_url": opened.pdf_url,
        "title": bundle["title"],
        "issue": f"{bundle['issue']['publication']} {bundle['issue']['number']}",
        "texts": texts,
        "floats": {
            item["id"]: {"kind": kind, "caption": item["caption"]}
            for kind in ("table", "figure")
            for item in bundle.get(f"{kind}s", [])
        },
        "claims": {
            claim["id"]: {
                "shown": claim_text(claim),
                "label": claim.get("label", ""),
                "source": claim["source"].get("title")
                or claim["source"].get("file", ""),
            }
            for claim in bundle.get("claims", [])
        },
    }


@project_boundary(page=True)
@ensure_csrf_cookie
@require_GET
def article_page(request):
    """The page. It asks ``article/data/`` for the article itself."""
    from .views import _editor_context, _page_mount, _shell_context

    try:
        _opened(request)
    except _sources.SourceError:
        raise host.AccessError("The article cannot be opened right now", 502) from None
    context = {
        **_editor_context(request, None),
        **_shell_context("Writer"),
        **_page_mount(request, "article/", api_base="./"),
    }
    return HttpResponse(
        render_to_string("writer/article.html", context, request=request)
    )


@project_boundary()
@require_GET
def article_data(request):
    try:
        source, bundle_id, opened = _opened(request)
    except _sources.SourceError as error:
        return _answer({"error": error.code}, 502)
    can_edit = (
        _sources.may_save(source, opened)
        and request.writer_project_access.can_write is True
    )
    return _answer(_shown(opened.bundle, opened, bundle_id, can_edit))


@project_boundary()
@require_POST
def article_save(request):
    """``{"request": <save contract>, "confirmed_removed": [ids]}`` -> the outcome."""
    try:
        source, bundle_id = _asked(request)
        sent = json.loads(request.body)
        save, confirmed = sent["request"], sent.get("confirmed_removed", [])
        if save["bundle_id"] != bundle_id or not all(
            isinstance(claim_id, str) for claim_id in confirmed
        ):
            raise ValueError
        outcome = _sources.save_bundle(
            source, request.writer_project_access, request.user, save, confirmed
        )
    except RequestDataTooBig:
        return _answer({"error": "too_large"}, 413)
    except _sources.SourceError as error:
        return _answer({"error": error.code}, 502)
    except (ValueError, KeyError, TypeError, AttributeError):
        return _answer({"error": "invalid"}, 400)
    if outcome is None:
        raise host.AccessError(NOT_FOUND, 404)
    if isinstance(outcome, _sources.Confirm):
        return _answer({"kind": "confirm", "removed": outcome.removed})
    return _answer(
        {
            **outcome.answer,
            "expected_removed": outcome.expected_removed,
            "removed_differ": outcome.removed_differ,
            "by_writer": outcome.by_writer,
        }
    )


# EOF
