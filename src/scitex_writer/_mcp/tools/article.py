#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/tools/article.py

"""Magazine article MCP tools (article bundle -> PDF)."""

from fastmcp import FastMCP


def register_tools(mcp: FastMCP) -> None:
    """Register article tools."""

    @mcp.tool()
    def writer_magazine_render_article(
        bundle_path: str,
        output_pdf: str | None = None,
        source_root: str | None = None,
        tex_only: bool = False,
        timeout: int = 180,
    ) -> dict:
        """Typeset a magazine article bundle (scitex-writer.article-bundle/v1) to PDF.

        Japanese A4 two-column template; writes <stem>.pdf, .tex,
        .pdf-anchors.json and .claims.json. ``source_root`` re-hashes every
        claim's source file and refuses stale ones. Returns ``success``,
        paths, and on failure ``error_kind`` + ``problems``.
        """
        from ...magazine import render_article

        return render_article(
            bundle_path,
            output_pdf,
            source_root=source_root,
            tex_only=tex_only,
            timeout=timeout,
        )

    @mcp.tool()
    def writer_magazine_validate_bundle(bundle_path: str) -> dict:
        """Validate a magazine article bundle against its schema and cross references."""
        from pathlib import Path

        from ...magazine import load_bundle, validate_bundle

        problems = validate_bundle(load_bundle(bundle_path), Path(bundle_path).parent)
        return {"success": True, "valid": not problems, "problems": problems}


# EOF
