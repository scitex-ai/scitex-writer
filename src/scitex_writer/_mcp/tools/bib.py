#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Timestamp: 2026-01-27
# File: src/scitex_writer/_mcp/tools/bib.py

"""Bibliography MCP tools."""

import re
from typing import Optional

from fastmcp import FastMCP

from ..utils import resolve_project_path


def register_tools(mcp: FastMCP) -> None:
    """Register bibliography tools."""

    @mcp.tool()
    def writer_bib_list_files(project_dir: str) -> dict:
        """List all bibliography files in the project."""
        try:
            project_path = resolve_project_path(project_dir)
            bib_dir = project_path / "00_shared" / "bib_files"

            if not bib_dir.exists():
                return {"success": True, "bibfiles": [], "count": 0}

            bibfiles = []
            for bib_file in sorted(bib_dir.glob("*.bib")):
                content = bib_file.read_text(encoding="utf-8")
                entry_count = content.count("@")
                bibfiles.append(
                    {
                        "name": bib_file.name,
                        "path": str(bib_file),
                        "entry_count": entry_count,
                        "is_merged": bib_file.name == "bibliography.bib",
                    }
                )

            return {"success": True, "bibfiles": bibfiles, "count": len(bibfiles)}
        except Exception as e:
            return {"success": False, "error": str(e)}

    @mcp.tool()
    def writer_bib_list_entries(
        project_dir: str, bibfile: Optional[str] = None
    ) -> dict:
        """List all BibTeX entries in the project or specific file."""
        try:
            project_path = resolve_project_path(project_dir)
            bib_dir = project_path / "00_shared" / "bib_files"

            if not bib_dir.exists():
                return {"success": True, "entries": [], "count": 0}

            entries = []
            files_to_scan = (
                [bib_dir / bibfile] if bibfile else list(bib_dir.glob("*.bib"))
            )

            for bib_file in files_to_scan:
                if not bib_file.exists():
                    continue
                content = bib_file.read_text(encoding="utf-8")
                # Extract citation keys and types
                pattern = r"@(\w+)\{([^,\s]+)"
                for match in re.finditer(pattern, content):
                    entry_type, citation_key = match.groups()
                    entries.append(
                        {
                            "citation_key": citation_key,
                            "entry_type": entry_type,
                            "bibfile": bib_file.name,
                        }
                    )

            return {"success": True, "entries": entries, "count": len(entries)}
        except Exception as e:
            return {"success": False, "error": str(e)}

    @mcp.tool()
    def writer_bib_get(project_dir: str, citation_key: str) -> dict:
        """Get a specific BibTeX entry by citation key."""
        from scitex_writer.bib import get

        return get(project_dir, citation_key)

    @mcp.tool()
    def writer_bib_add(
        project_dir: str,
        bibtex_entry: str,
        bibfile: str = "custom.bib",
        deduplicate: bool = True,
    ) -> dict:
        """Add a BibTeX entry to a bibliography file.

        Args:
            project_dir: Path to project
            bibtex_entry: The BibTeX entry to add
            bibfile: Target bib file name (default: custom.bib)
            deduplicate: Check for existing entry with same key (default: True)
        """
        from scitex_writer.bib import add

        return add(project_dir, bibtex_entry, bibfile, deduplicate)

    @mcp.tool()
    def writer_bib_remove(
        project_dir: str,
        citation_key: str,
    ) -> dict:
        """Remove a BibTeX entry by citation key."""
        from scitex_writer.bib import remove

        return remove(project_dir, citation_key)

    @mcp.tool()
    def writer_bib_merge(
        project_dir: str,
        output_file: str = "bibliography.bib",
        deduplicate: bool = True,
    ) -> dict:
        """Merge all .bib files into one, with optional deduplication.

        Deduplication is done by citation key (first occurrence wins). Entries
        that are only in the output file stay in it.
        """
        from scitex_writer.bib import merge

        return merge(project_dir, output_file, deduplicate)


# EOF
