#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Left-out handler: the sections that are not in the PDF yet."""

from __future__ import annotations

from django.http import JsonResponse


def handle_left_out(request, project):
    """GET the sections nobody wrote yet, with the file each one is in."""
    from ..._compile._left_out import left_out_sections

    doc_type = request.GET.get("doc_type", "manuscript")
    sections = left_out_sections(project.project_dir, doc_type)
    return JsonResponse(
        {
            "doc_type": doc_type,
            "sections": [section._asdict() for section in sections],
        }
    )
