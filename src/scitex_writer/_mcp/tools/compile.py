#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Timestamp: 2026-01-27
# File: src/scitex_writer/_mcp/tools/compile.py

"""Compilation MCP tools."""

from fastmcp import FastMCP

from ..handlers import (
    compile_manuscript as _compile_manuscript,
)
from ..handlers import (
    compile_revision as _compile_revision,
)
from ..handlers import (
    compile_supplementary as _compile_supplementary,
)


def register_tools(mcp: FastMCP) -> None:
    """Register compilation tools."""

    @mcp.tool()
    def writer_compile_manuscript(
        project_dir: str,
        timeout: int | None = None,
        no_figs: bool = False,
        no_tables: bool = False,
        no_diff: bool = False,
        draft: bool = False,
        dark_mode: bool = False,
        quiet: bool = False,
        verbose: bool = False,
        engine: str | None = None,
        language: str | None = None,
    ) -> dict:
        """Compile manuscript to PDF; ``language`` ("ja") builds languages/ja/."""
        return _compile_manuscript(
            project_dir,
            timeout=timeout,
            no_figs=no_figs,
            no_tables=no_tables,
            no_diff=no_diff,
            draft=draft,
            dark_mode=dark_mode,
            quiet=quiet,
            verbose=verbose,
            engine=engine,
            language=language,
        )

    @mcp.tool()
    def writer_compile_supplementary(
        project_dir: str,
        timeout: int | None = None,
        no_figs: bool = False,
        no_tables: bool = False,
        no_diff: bool = False,
        draft: bool = False,
        dark_mode: bool = False,
        quiet: bool = False,
        engine: str | None = None,
        language: str | None = None,
    ) -> dict:
        """Compile the supplement to PDF; ``language`` ("ja") builds languages/ja/."""
        return _compile_supplementary(
            project_dir,
            timeout=timeout,
            no_figs=no_figs,
            no_tables=no_tables,
            no_diff=no_diff,
            draft=draft,
            dark_mode=dark_mode,
            quiet=quiet,
            engine=engine,
            language=language,
        )

    @mcp.tool()
    def writer_compile_revision(
        project_dir: str,
        track_changes: bool = False,
        timeout: int | None = None,
        no_diff: bool = True,
        draft: bool = False,
        dark_mode: bool = False,
        quiet: bool = False,
        engine: str | None = None,
    ) -> dict:
        """Compile the letter to the reviewers to PDF.

        ``track_changes`` has no effect: the letter marks its own changes.
        """
        return _compile_revision(
            project_dir,
            track_changes=track_changes,
            timeout=timeout,
            no_diff=no_diff,
            draft=draft,
            dark_mode=dark_mode,
            quiet=quiet,
            engine=engine,
        )

    @mcp.tool()
    def writer_compile_content(
        latex_content: str,
        project_dir: str | None = None,
        color_mode: str = "light",
        name: str = "content",
        timeout: int = 60,
        keep_aux: bool = False,
        latex_program: str = "pdflatex",
    ) -> dict:
        """Compile raw LaTeX content to PDF with color mode support.

        Compiles provided LaTeX content to PDF. Supports color modes:
        'light' (default) or 'dark' (Monaco #1E1E1E bg, #D4D4D4 text).
        """
        from ..content import compile_content as _compile_content

        return _compile_content(
            latex_content,
            project_dir=project_dir,
            color_mode=color_mode,
            name=name,
            timeout=timeout,
            keep_aux=keep_aux,
            latex_program=latex_program,
        )


# EOF
