#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/tools/wordcount.py

"""Word-count MCP tools."""

from fastmcp import FastMCP

from ..handlers._wordcount import count_words as _count_words


def register_tools(mcp: FastMCP) -> None:
    """Register word-count tools with the MCP server."""

    @mcp.tool()
    def writer_count_words(project_dir: str, doc_type: str = "manuscript") -> dict:
        """Count words (a Japanese text: characters) + figures/tables per section.

        doc_type: 'manuscript' (default), 'supplementary', or 'revision'.
        Writes one integer per key into the project's wordcount_dir (the files
        the manuscript's \\readwordcount reads). Returns
        {success, doc_type, unit, counts, total, output_files, error}; unit is
        'words' or 'characters' (every printed character incl. punctuation,
        without white space). limits.unit in the config overrides the choice.
        """
        return _count_words(project_dir, doc_type)


# EOF
