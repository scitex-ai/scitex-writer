#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/tools/languages.py

"""MCP tools for a paper in several languages whose original an agent keeps."""

from fastmcp import FastMCP

from ..handlers._languages import (
    list_language_changes as _list_language_changes,
)
from ..handlers._languages import (
    mark_language_in_step as _mark_language_in_step,
)


def register_tools(mcp: FastMCP) -> None:
    """Register the language tools with the MCP server."""

    @mcp.tool()
    def writer_languages_list_changes(
        project_dir: str, quiet_for: float = 0
    ) -> dict:
        """List what people changed in a language and the original (SSOT) lacks.

        Each entry of ``waiting`` names language, path (of the original) and
        side: "language" (carry the change of meaning into the original),
        "original" (bring the language up to it), "both" (look at both, nobody
        wins silently), "unknown" (never compared). The changed paragraphs are
        in ``in_language`` and ``in_original``, before and after. Keep numbers,
        citations and formulas as they are. Then mark each one in step.
        ``quiet_for`` leaves out texts saved in the last so many seconds.
        """
        return _list_language_changes(project_dir, quiet_for)

    @mcp.tool()
    def writer_languages_mark_in_step(
        project_dir: str,
        language: str,
        path: str,
        version: str,
        original_version: str,
    ) -> dict:
        """Say that a text of a language and the original mean the same now.

        ``path`` is the original's. The versions are those of the texts as you
        read them last. It is refused (``code: file_changed``) when somebody
        wrote after that: list the changes again.
        """
        return _mark_language_in_step(
            project_dir, language, path, version, original_version
        )


# EOF
