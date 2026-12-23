#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/article/__init__.py

"""Articles: content bundles typeset in a configurable layout profile.

An application hands Writer an *article bundle* (``scitex-writer.
article-bundle/v1``): title, issue, authors, markdown sections, tables whose
cells cite claims, figures with hashes, and claims with value, unit, source
file, location and SHA-256. HOW it is typeset comes from a *layout profile*
(``scitex-writer.layout-profile/v1`` YAML): page, columns, fonts, heading
style, running header, full-width floats, caption / 出典 labels, citation
style. The default profile is ``paper`` (Writer's normal one-column format);
``magazine`` (Japanese A4 two columns) ships as a built-in example, and a
customer's own format is a small YAML in ``<project>/.scitex/writer/
profiles/`` selected by ``article_profile`` in that project's
``.scitex/writer/config.yaml`` -- see :mod:`._profile` for the precedence.
Spec: docs/06_SPEC_ARTICLE_BUNDLE.md.

Example:
    >>> import scitex_writer as sw
    >>> sw.article.validate_bundle(sw.article.load_bundle("article.json"))
    []
    >>> sw.article.render("article.json", profile="magazine")["pdf"]  # doctest: +SKIP
    '.../article.pdf'
"""

from ._bundle import (
    SCHEMA_ID,
    SCHEMA_PATH,
    BundleError,
    load_bundle,
    load_schema,
    validate_bundle,
)
from ._profile import (
    DEFAULT_PROFILE,
    PROFILE_SCHEMA_ID,
    ProfileError,
    list_profiles,
    resolve_profile,
)
from ._render import engine_status, render
from ._save import (
    SAVE_SCHEMA_ID,
    SAVE_SCHEMA_PATH,
    bundle_texts,
    load_save_schema,
    removed_claims,
    validate_save_answer,
    validate_save_request,
)
from ._sources import OpenBundle
from ._tex import CLASS_PATH, build_tex

__all__ = [
    "CLASS_PATH",
    "DEFAULT_PROFILE",
    "PROFILE_SCHEMA_ID",
    "SAVE_SCHEMA_ID",
    "SAVE_SCHEMA_PATH",
    "SCHEMA_ID",
    "SCHEMA_PATH",
    "BundleError",
    "OpenBundle",
    "ProfileError",
    "build_tex",
    "bundle_texts",
    "engine_status",
    "list_profiles",
    "load_bundle",
    "load_save_schema",
    "load_schema",
    "removed_claims",
    "render",
    "resolve_profile",
    "validate_bundle",
    "validate_save_answer",
    "validate_save_request",
]

# EOF
