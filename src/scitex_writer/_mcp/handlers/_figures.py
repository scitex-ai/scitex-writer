#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_figures.py

"""Figure handlers: pdf_to_images, list_figures, convert_figure."""

import tempfile
from pathlib import Path
from typing import List, Literal, Optional, Union

from ..._utils._figures import convert_figure as _convert_pdf_figure
from ..._utils._gone_links import ENDINGS, FIGURES, fault, gone_links, problem
from ..._utils._pdf_images import pdf_to_images as _render_pdf_pages
from ..._utils._saving import float_version
from ..utils import resolve_project_path


def pdf_to_images(
    pdf_path: str,
    output_dir: Optional[str] = None,
    pages: Optional[Union[int, List[int]]] = None,
    dpi: int = 600,
    format: Literal["png", "jpg"] = "png",
) -> dict:
    """Render PDF pages as images."""
    try:
        pdf_file = Path(pdf_path)
        if not pdf_file.exists():
            return {"success": False, "error": f"PDF not found: {pdf_path}"}
        if not format.isascii() or not format.isalnum():
            return {"success": False, "error": f"Invalid image format: {format}"}

        out_dir = (
            Path(output_dir)
            if output_dir
            else Path(tempfile.mkdtemp(prefix="pdf_images_"))
        )
        out_dir.mkdir(parents=True, exist_ok=True)

        images = _render_pdf_pages(
            pdf_file,
            out_dir,
            pages,
            dpi,
            format,
            page_filename=lambda page: f"{pdf_file.stem}_page_{page:03d}.{format}",
            use_media_box=True,
            respect_user_unit=False,
        )
        image_paths = [image["path"] for image in images]

        return {
            "success": True,
            "images": image_paths,
            "count": len(image_paths),
            "output_dir": str(out_dir),
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


def list_figures(project_dir: str, extensions: Optional[List[str]] = None) -> dict:
    """List figures in project."""
    try:
        project_path = resolve_project_path(project_dir)
        all_kinds = extensions is None
        if extensions is None:
            extensions = [
                ".png",
                ".pdf",
                ".jpg",
                ".jpeg",
                ".tif",
                ".tiff",
                ".eps",
                ".svg",
            ]
        extensions = [ext if ext.startswith(".") else f".{ext}" for ext in extensions]

        figure_dirs = [
            project_path / "01_manuscript" / "contents" / "figures",
            project_path / "02_supplementary" / "contents" / "figures",
            project_path / "00_shared" / "figures",
        ]

        figures = []
        for fig_dir in figure_dirs:
            if fig_dir.exists():
                for ext in extensions:
                    for fig_path in fig_dir.rglob(f"*{ext}"):
                        if fig_path.is_symlink() and fault(fig_path):
                            continue  # named below
                        figure = {
                            "path": str(fig_path),
                            "name": fig_path.name,
                            "extension": fig_path.suffix,
                            "size_bytes": fig_path.stat().st_size,
                        }
                        if fig_path.parent.name == "caption_and_media":
                            figure["version"] = float_version(
                                fig_path.parent, [f"{fig_path.stem}.tex", fig_path.name]
                            )
                        figures.append(figure)

            kinds = ENDINGS[FIGURES] if all_kinds else extensions
            for link in gone_links(fig_dir / "caption_and_media", kinds):
                figures.append(
                    {
                        "path": str(link),
                        "name": link.name,
                        "extension": link.suffix,
                        "size_bytes": None,
                        "problem": problem(link, FIGURES, project_path),
                    }
                )

        return {"success": True, "figures": figures, "count": len(figures)}
    except Exception as e:
        return {"success": False, "error": str(e)}


def convert_figure(
    input_path: str, output_path: str, dpi: int = 300, quality: int = 95
) -> dict:
    """Convert figure between formats."""
    try:
        from PIL import Image

        input_file, output_file = Path(input_path), Path(output_path)
        if not input_file.exists():
            return {"success": False, "error": f"Input not found: {input_path}"}

        output_file.parent.mkdir(parents=True, exist_ok=True)

        if input_file.suffix.lower() == ".pdf":
            try:
                _convert_pdf_figure(
                    input_file,
                    output_file,
                    dpi,
                    quality,
                    use_media_box=True,
                    respect_user_unit=False,
                )
            except ImportError as e:
                return {"success": False, "error": str(e)}
        else:
            with Image.open(input_file) as image:
                if output_file.suffix.lower() in {".jpg", ".jpeg"}:
                    if image.mode in {"RGBA", "P"}:
                        image = image.convert("RGB")
                    image.save(output_file, quality=quality)
                else:
                    image.save(output_file)

        return {
            "success": True,
            "input_path": str(input_file),
            "output_path": str(output_file),
        }
    except ImportError:
        return {"success": False, "error": "Pillow required: pip install Pillow"}
    except Exception as e:
        return {"success": False, "error": str(e)}


# EOF
