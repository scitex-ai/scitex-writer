#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/magazine/__init__.py

"""Magazine articles: a shared bundle format + the scitex-magazine template.

An application (SERI 調査月報, the SERI Magazine app, ...) hands Writer an
*article bundle* -- title, issue, authors, markdown sections, tables whose
cells cite claims, figures with hashes, and claims with value, unit, source
file, location and SHA-256 -- and Writer typesets it with
``templates/scitex-magazine.cls`` (Japanese, A4, two columns, full-width
``table*``/``figure*``, 出典 lines, running header, per-number claim
markers recorded for Live Paper). Spec: docs/06_SPEC_ARTICLE_BUNDLE.md.

Example:
    >>> import scitex_writer as sw
    >>> sw.magazine.validate_bundle(sw.magazine.load_bundle("article.json"))
    []
    >>> sw.magazine.render_article("article.json")["pdf"]  # doctest: +SKIP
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
from ._render import engine_status, render_article
from ._tex import CLASS_PATH, build_tex

__all__ = [
    "CLASS_PATH",
    "SCHEMA_ID",
    "SCHEMA_PATH",
    "BundleError",
    "build_tex",
    "engine_status",
    "load_bundle",
    "load_schema",
    "render_article",
    "validate_bundle",
]

# EOF
