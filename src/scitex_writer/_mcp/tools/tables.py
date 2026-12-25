#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Timestamp: 2026-01-27
# File: src/scitex_writer/_mcp/tools/tables.py

"""Table MCP tools."""

from typing import Literal, Optional

from fastmcp import FastMCP

from ..handlers import csv_to_latex as _csv_to_latex
from ..handlers import latex_to_csv as _latex_to_csv
from ..handlers._tables_pipeline import process as _process


def register_tools(mcp: FastMCP) -> None:
    """Register table tools."""

    @mcp.tool()
    def writer_tables_render(
        project_dir: str,
        doc_type: Literal["manuscript", "supplementary", "revision"] = "manuscript",
        no_tables: bool = False,
    ) -> dict:
        """Run the table pipeline: CSV/XLSX -> LaTeX tables -> gathered FINAL.tex.

        Refreshes CSVs from newer Excel sources, writes a default caption for any
        table lacking one, renders every NN_*.csv through the single pandas
        backend (whole-cell verbatim passthrough for cells carrying $ or \\), and
        gathers the results. With no tables it emits a comment-only fallback
        header -- never a placeholder float. no_tables=True skips everything.
        Returns {success, tables_compiled, captions_created, xlsx_converted,
        tables, compiled_file, fallback_header, skipped, error}.
        """
        return _process(project_dir, doc_type, no_tables)

    @mcp.tool()
    def writer_tables_csv_to_latex(
        csv_path: str,
        output_path: Optional[str] = None,
        caption: Optional[str] = None,
        label: Optional[str] = None,
        longtable: bool = False,
    ) -> dict:
        """Convert CSV file to LaTeX table format."""
        return _csv_to_latex(csv_path, output_path, caption, label, longtable)

    @mcp.tool()
    def writer_tables_latex_to_csv(
        latex_path: str,
        output_path: Optional[str] = None,
        table_index: int = 0,
    ) -> dict:
        """Convert LaTeX table to CSV format."""
        return _latex_to_csv(latex_path, output_path, table_index)

    @mcp.tool()
    def writer_tables_list(
        project_dir: str,
        doc_type: Literal["manuscript", "supplementary", "revision"] = "manuscript",
    ) -> dict:
        """List all tables in a writer project."""
        from scitex_writer.tables import list as list_tables

        return list_tables(project_dir, doc_type)

    @mcp.tool()
    def writer_tables_add(
        project_dir: str,
        name: str,
        csv_content: str,
        caption: str,
        label: Optional[str] = None,
        doc_type: Literal["manuscript", "supplementary"] = "manuscript",
        version: Optional[str] = None,
        source: Optional[str] = None,
    ) -> dict:
        """Add a new table (CSV + caption) to the project.

        version: the table's version from writer_tables_list, when you replace
        one: refused if somebody changed it since. "none" refuses a taken name.
        Without it a table of this name is replaced ("replaced" in the answer).
        source: the file csv_content was read from; one in the project's
        scripts/ is linked instead of copied. Leave it out when you changed the
        content: a content that differs is written as a copy, with a warning.
        """
        from scitex_writer.tables import add

        return add(
            project_dir, name, csv_content, caption, label, doc_type, version, source
        )

    @mcp.tool()
    def writer_tables_remove(
        project_dir: str,
        name: str,
        doc_type: Literal["manuscript", "supplementary"] = "manuscript",
    ) -> dict:
        """Remove a table (CSV + caption) from the project."""
        from scitex_writer.tables import remove

        return remove(project_dir, name, doc_type)

    @mcp.tool()
    def writer_tables_archive(
        project_dir: str,
        name: str,
        doc_type: Literal["manuscript", "supplementary"] = "manuscript",
    ) -> dict:
        """Move a table to legacy/ instead of deleting.

        Moves CSV and caption files from caption_and_media/ to legacy/,
        preserving them for potential reuse or supplementary materials.
        """
        from scitex_writer.tables import archive

        return archive(project_dir, name, doc_type)


# EOF
