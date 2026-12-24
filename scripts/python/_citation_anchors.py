#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — imported by emit_claim_anchors.py.
# File: scripts/python/_citation_anchors.py
r"""Where each citation mark is printed in the PDF.

hyperref turns every ``\cite`` mark into a link annotation whose destination
is named ``cite.<key>`` (natbib, biblatex and plain ``\cite`` alike). This
module reads those annotations back from the compiled PDF, so the anchors file
can say, for every citation claim (Clew's ``claim_type: "citation"``, keyed by
the bib key), on which page and in which box its marks are::

    citations[<key>] = {"kind": "citation", "page": 1, "bbox": [x0, y0, x1, y1],
                        "occurrences": [{"page": 1, "bbox": [...]}, ...]}

``page`` is 1-based and ``bbox`` is in PDF points from the bottom-left page
corner, like every other anchor. The first occurrence in page order is the
anchor. A PDF without hyperref links (or a missing ``pypdf``) yields ``{}``.
"""

from __future__ import annotations

import sys
from pathlib import Path

PREFIX = "cite."


def _destination(annotation) -> str | None:
    """The named destination of a link annotation (``/Dest`` or ``/A /D``)."""
    dest = annotation.get("/Dest")
    if dest is None:
        action = annotation.get("/A")
        if action is not None:
            action = action.get_object()
            if action.get("/S") == "/GoTo":
                dest = action.get("/D")
    if dest is None:
        return None
    dest = dest.get_object() if hasattr(dest, "get_object") else dest
    if isinstance(dest, (str, bytes)):
        text = dest.decode("latin-1") if isinstance(dest, bytes) else str(dest)
        return text.lstrip("/")
    return None


def _box(rect) -> list[float] | None:
    try:
        x0, y0, x1, y1 = (float(v) for v in rect)
    except (TypeError, ValueError):
        return None
    box = [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]
    if box[2] <= box[0] or box[3] <= box[1]:
        return None
    return [round(v, 2) for v in box]


def build_citations(pdf: Path) -> dict:
    """``{key: {"kind", "page", "bbox", "occurrences"}}`` for every citation mark."""
    try:
        from pypdf import PdfReader
    except ImportError:
        print(
            "WARN:     citation anchors: not written, pypdf is not installed",
            file=sys.stderr,
        )
        return {}
    try:
        reader = PdfReader(str(pdf))
    except Exception as exc:  # noqa: BLE001 - reported; the PDF itself is fine
        print(
            f"WARN:     citation anchors: {pdf} cannot be read: {exc}", file=sys.stderr
        )
        return {}
    found: dict[str, list] = {}
    for number, page in enumerate(reader.pages, 1):
        annotations = page.get("/Annots")
        if annotations is None:
            continue
        for ref in annotations.get_object():
            try:
                annotation = ref.get_object()
            except Exception:  # noqa: BLE001 - a broken reference is skipped
                continue
            if annotation.get("/Subtype") != "/Link":
                continue
            name = _destination(annotation)
            if not name or not name.startswith(PREFIX) or len(name) == len(PREFIX):
                continue
            box = _box(annotation.get("/Rect"))
            if box is None:
                continue
            found.setdefault(name[len(PREFIX) :], []).append(
                {"page": number, "bbox": box}
            )
    return {
        key: {
            "kind": "citation",
            "page": occurrences[0]["page"],
            "bbox": occurrences[0]["bbox"],
            "occurrences": occurrences,
        }
        for key, occurrences in sorted(found.items())
    }


# EOF
