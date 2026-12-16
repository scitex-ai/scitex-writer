#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/tools/article.py

"""Article MCP tools (article bundle + layout profile -> PDF)."""

from fastmcp import FastMCP


def register_tools(mcp: FastMCP) -> None:
    """Register article tools."""

    @mcp.tool()
    def writer_article_render(
        bundle_path: str,
        output_pdf: str | None = None,
        profile: str | None = None,
        project_root: str | None = None,
        source_root: str | None = None,
        tex_only: bool = False,
        timeout: int = 180,
    ) -> dict:
        """Typeset an article bundle (scitex-writer.article-bundle/v1) to PDF.

        ``profile`` names the layout profile (or a YAML path); default: the
        bundle's ``profile``, else ``article_profile`` in the project's then
        the user's .scitex/writer/config.yaml, else ``paper``. Writes
        <stem>.pdf, .tex, .pdf-anchors.json and .claims.json.
        ``source_root`` re-hashes every claim source and refuses stale ones.
        """
        from ...article import render

        return render(
            bundle_path,
            output_pdf,
            profile=profile,
            project_root=project_root,
            source_root=source_root,
            tex_only=tex_only,
            timeout=timeout,
        )

    @mcp.tool()
    def writer_article_validate_bundle(bundle_path: str) -> dict:
        """Validate an article bundle against its schema and cross references."""
        from pathlib import Path

        from ...article import load_bundle, validate_bundle

        problems = validate_bundle(load_bundle(bundle_path), Path(bundle_path).parent)
        return {"success": True, "valid": not problems, "problems": problems}

    @mcp.tool()
    def writer_article_list_profiles(project_root: str | None = None) -> dict:
        """Layout profiles visible from ``project_root`` (project > user > built-in).

        ``default`` is the profile a render without ``profile`` would use
        (project/user ``article_profile``, ``SCITEX_WRITER_ARTICLE_PROFILE``,
        else ``paper``), as ``list-article-profiles`` marks it.
        """
        from ...article import list_profiles
        from ...article._profile import selected_profile_name

        return {
            "success": True,
            "default": selected_profile_name(project_root=project_root),
            "profiles": list_profiles(project_root),
        }


# EOF
