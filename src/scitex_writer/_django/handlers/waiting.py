"""Waiting handler: what the original (SSOT) of the paper has not got yet."""

from __future__ import annotations

from django.http import JsonResponse

from ..._utils._in_step import waiting


def handle_waiting(request, project):
    """GET the texts that are not in step with the original, without the words."""
    return JsonResponse(
        {
            "waiting": [
                {
                    "language": one.language,
                    "path": one.path,
                    "side": one.side,
                    "changes": len(one.in_language),
                }
                for one in waiting(project.files)
            ]
        }
    )


# EOF
