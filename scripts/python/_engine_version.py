#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_engine_version.py
"""The version of the scitex-writer that runs this compile, or ``unknown``.

The same resolver that writes the PDF stamp (``_version_truth.stamp_version``),
so the ``.tex`` header, the footer and the PDF metadata name one version. A
``pyproject.toml`` or ``VERSION`` file that merely lies beside the scripts is
never read: in a workspace made from the template it is the template's, frozen
when the workspace was cloned, and in an installed package there is none.
"""

UNKNOWN = "unknown"


def engine_version() -> str:
    """The engine's own version; ``unknown`` when it cannot be established."""
    try:
        from scitex_writer._mcp.handlers._version_truth import stamp_version

        return stamp_version()
    except (ImportError, RuntimeError):  # not installed, or two installed copies
        return UNKNOWN


__all__ = ["UNKNOWN", "engine_version"]

# EOF
