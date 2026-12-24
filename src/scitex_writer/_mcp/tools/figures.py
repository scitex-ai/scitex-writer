#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Timestamp: 2026-01-27
# File: src/scitex_writer/_mcp/tools/figures.py

"""Figure MCP tools."""

from typing import List, Literal, Optional, Union

from fastmcp import FastMCP

from ..handlers import (
    convert_figure as _convert_figure,
)
from ..handlers import (
    list_figures as _list_figures,
)
from ..handlers import (
    pdf_to_images as _pdf_to_images,
)
from ..handlers._figures_pipeline import process as _process


def register_tools(mcp: FastMCP) -> None:
    """Register figure tools."""

    @mcp.tool()
    def writer_figures_render(
        project_dir: str,
        doc_type: Literal["manuscript", "supplementary", "revision"] = "manuscript",
        no_figs: bool = False,
        pptx: bool = False,
        crop: bool = False,
    ) -> dict:
        """Run the figure pipeline: image sources -> JPG -> gathered FINAL.tex.

        Tidies panel ids and captions, converts every source through the single
        Pillow backend (TIF/MMD/PNG -> JPG), tiles multi-panel figures into one
        composite, links the JPGs into jpg_for_compilation, fills a
        declared-but-missing figure with a placeholder, and assembles the compiled
        FINAL.tex (each float also written to _placeable/<number>.tex for inline
        \\scitexfig{<number>} placement). With no figures it emits a comment-only
        fallback header -- never a placeholder float. no_figs=True skips all image
        work; pptx=True also renders .pptx slides via LibreOffice; crop=True trims
        each JPG's uniform border. Returns {success, figures_compiled,
        captions_created, panel_captions_removed, renamed_panels, converted,
        composed, placeholders_created, cropped, figures, compiled_file,
        figures_enabled, fallback_header, skipped, warnings, error}.
        """
        return _process(project_dir, doc_type, no_figs, pptx, crop)

    @mcp.tool()
    def writer_figures_list(
        project_dir: str,
        extensions: Optional[List[str]] = None,
    ) -> dict:
        """List all figures in a writer project directory."""
        return _list_figures(project_dir, extensions)

    @mcp.tool()
    def writer_figures_convert(
        input_path: str,
        output_path: str,
        dpi: int = 300,
        quality: int = 95,
    ) -> dict:
        """Convert figure between formats (e.g., PDF to PNG)."""
        return _convert_figure(input_path, output_path, dpi, quality)

    @mcp.tool()
    def writer_figures_pdf_to_images(
        pdf_path: str,
        output_dir: Optional[str] = None,
        pages: Optional[Union[int, List[int]]] = None,
        dpi: int = 600,
        format: Literal["png", "jpg"] = "png",
    ) -> dict:
        """Render PDF pages as images."""
        return _pdf_to_images(pdf_path, output_dir, pages, dpi, format)

    @mcp.tool()
    def writer_figures_add(
        project_dir: str,
        name: str,
        image_path: str,
        caption: str,
        label: Optional[str] = None,
        doc_type: Literal["manuscript", "supplementary"] = "manuscript",
        version: Optional[str] = None,
    ) -> dict:
        """Add a figure (copy image + create caption) to the project.

        version: what the last writer_figures_add of this figure returned:
        refused if somebody changed its caption or image since. "none" refuses
        a taken name. Without it a figure of this name is replaced ("replaced"
        in the answer).
        """
        from scitex_writer.figures import add

        return add(
            project_dir, name, image_path, caption, label, doc_type, version
        )

    @mcp.tool()
    def writer_figures_remove(
        project_dir: str,
        name: str,
        doc_type: Literal["manuscript", "supplementary"] = "manuscript",
    ) -> dict:
        """Remove a figure (image + caption) from the project.

        Removes all associated files including those in subdirectories
        (jpg_for_compilation/, mermaid_originals/).
        """
        from scitex_writer.figures import remove

        return remove(project_dir, name, doc_type)

    @mcp.tool()
    def writer_figures_archive(
        project_dir: str,
        name: str,
        doc_type: Literal["manuscript", "supplementary"] = "manuscript",
    ) -> dict:
        """Move a figure to legacy/ instead of deleting.

        Moves all associated files (tex, images, mermaid sources) from
        caption_and_media/ to legacy/, preserving them for potential reuse.
        """
        from scitex_writer.figures import archive

        return archive(project_dir, name, doc_type)


# EOF
