#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/tools/cleanup.py

"""Cleanup MCP tools."""

from fastmcp import FastMCP

from ..handlers._cleanup import clean as _clean


def register_tools(mcp: FastMCP) -> None:
    """Register cleanup tools with the MCP server."""

    @mcp.tool()
    def writer_clean_artifacts(
        project_dir: str, doc_type: str = "manuscript", dry_run: bool = False
    ) -> dict:
        """Sweep LaTeX build artefacts for a document type.

        Moves the files LaTeX wrote beside the PDF (<doc_type>.aux, .log, ...)
        into the project's doc_log_dir. Deletes nothing: files that look like old
        copies (*bak*, #*#, *_v*.tex) stay and are named in left_in_place.
        doc_type: 'manuscript' (default), 'supplementary', or 'revision'.
        dry_run=True previews (nothing mutated). Returns {success, aux_moved,
        left_in_place, log_dir, dry_run, error}.
        """
        return _clean(project_dir, doc_type, dry_run)


# EOF
