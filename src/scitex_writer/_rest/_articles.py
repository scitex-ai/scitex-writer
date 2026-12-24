#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_rest/_articles.py

"""``writer.articles.create``: an article bundle + layout profile -> compile Job.

The bundle and its figures are validated here, the XeLaTeX source is built
in-process (pure Python, no TeX), and the result is queued on the same
sandboxed compile pool as ``writer.compiles.create`` with ``program:
xelatex``; the caller polls ``writer.jobs.get`` and reads the PDF from
``writer.compiles.get`` exactly as for a LaTeX compile.

Profiles over the web: ``profile`` names a BUILT-IN profile (``paper``,
``magazine``) and ``profile_spec`` is an inline profile object (it may
``extends`` a built-in). A web caller has no project or user scope on the
server, so neither is searched.
"""

from __future__ import annotations

import base64
import binascii
import hashlib

from scitex_sdk.app.api_exec import ApiProblem

from ..article import _bundle as article_bundle
from ..article._profile import ProfileError, resolve_profile
from ..article._tex import build_tex, figure_file_names
from ._bundle import validate_bundle as validate_files
from ._handlers import enqueue

MAIN = "article.tex"


def _invalid(detail: str, field: str, problems: list | None = None) -> ApiProblem:
    return ApiProblem(
        400,
        "writer.invalid_bundle",
        detail,
        errors=[
            {"field": field, "code": "invalid", "message": message}
            for message in (problems or [detail])
        ],
    )


def _figure_bytes(bundle: dict, files) -> dict:
    """figure file path -> bytes, each matching the bundle's recorded SHA-256."""
    uploaded = {}
    for entry in files or []:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            raise _invalid("every file needs a path and content_base64", "files")
        try:
            uploaded[entry["path"]] = base64.b64decode(
                entry.get("content_base64") or "", validate=True
            )
        except (binascii.Error, ValueError) as error:
            raise _invalid(
                f"{entry['path']}: content_base64 is not base64", "files"
            ) from error
    figures = {}
    for figure in bundle.get("figures", []):
        data = uploaded.get(figure["file"])
        if data is None:
            raise _invalid(
                f"figure {figure['id']}: {figure['file']} was not uploaded", "files"
            )
        if hashlib.sha256(data).hexdigest() != figure["sha256"]:
            raise _invalid(
                f"figure {figure['id']}: {figure['file']} does not match its sha256",
                "files",
            )
        figures[figure["id"]] = data
    return figures


def create_article(call):
    """Validate the bundle, build the source in the chosen profile, queue it."""
    bundle = call.params["bundle"]
    problems = article_bundle.validate_bundle(bundle)
    if problems:
        raise _invalid("the article bundle is invalid", "bundle", problems)
    spec = call.params.get("profile_spec")
    name = call.params.get("profile") or (
        bundle.get("profile") if spec is None else None
    )
    try:
        layout = resolve_profile(spec if spec is not None else name, builtin_only=True)
    except ProfileError as error:
        raise _invalid(
            str(error), "profile_spec" if spec is not None else "profile"
        ) from error
    figures = _figure_bytes(bundle, call.params.get("files"))
    staged = figure_file_names(bundle)
    entries = [
        {
            "path": MAIN,
            "content_base64": base64.b64encode(
                build_tex(bundle, layout).encode()
            ).decode(),
        }
    ]
    entries += [
        {
            "path": f"figures/{staged[figure_id]}",
            "content_base64": base64.b64encode(data).decode(),
        }
        for figure_id, data in figures.items()
    ]
    files = validate_files(entries, MAIN, call.limits)
    return enqueue(call, files, MAIN, program="xelatex")


__all__ = ["create_article"]

# EOF
