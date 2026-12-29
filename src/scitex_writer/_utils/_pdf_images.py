#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_utils/_pdf_images.py

"""
PDF to image rendering utilities.
"""

from __future__ import annotations

import tempfile
from contextlib import contextmanager
from functools import cache
from pathlib import Path
from threading import Lock
from typing import Any, Callable, Dict, List, Optional, Union

from scitex_logging import getLogger

logger = getLogger(__name__)

# PDFium calls must be serialized across threads, including across documents.
_PDFIUM_LOCK = Lock()


@contextmanager
def _open_pdfium(path):
    import pypdfium2

    with _PDFIUM_LOCK:
        document = pypdfium2.PdfDocument(path)
        page_count = len(document)
    try:
        yield document, page_count
    finally:
        with _PDFIUM_LOCK:
            document.close()


def pdf_to_images(
    pdf_path: Union[str, Path],
    output_dir: Optional[Union[str, Path]] = None,
    pages: Optional[Union[int, List[int]]] = None,
    dpi: int = 600,
    format: str = "png",
    prefix: str = "page",
    *,
    page_filename: Optional[Callable[[int], str]] = None,
    use_media_box: bool = False,
    quality: int = 95,
    respect_user_unit: bool = True,
) -> List[Dict[str, Any]]:
    """
    Render PDF pages as images.

    Parameters
    ----------
    pdf_path : str or Path
        Path to PDF file
    output_dir : str or Path, optional
        Directory to save images. If None, uses temp directory.
    pages : int or list of int, optional
        Page(s) to render (0-indexed). If None, renders all pages.
    dpi : int, default 600
        Resolution in DPI
    format : str, default 'png'
        Output format ('png', 'jpg', 'jpeg')
    prefix : str, default 'page'
        Filename prefix
    page_filename : callable, optional
        Return a filename for a zero-based page. By default, filenames use prefix
        and a one-based page number.
    use_media_box : bool, default False
        Render the full PDF page, including areas outside its CropBox.
    quality : int, default 95
        JPEG encoding quality.
    respect_user_unit : bool, default True
        Apply the PDF page's UserUnit to its pixel size. The figure handlers
        disable this to retain their previous Poppler dimensions.

    Returns
    -------
    list of dict
        List of dicts with image info:
        - page: Page number (0-indexed)
        - path: Path to saved image
        - width: Image width in pixels
        - height: Image height in pixels

    Examples
    --------
    >>> # Render first page as thumbnail
    >>> images = pdf_to_images("paper.pdf", pages=0, dpi=72)
    >>> print(images[0]['path'])

    >>> # Render all pages at high resolution
    >>> images = pdf_to_images("paper.pdf", "output/", dpi=300)
    """
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")

    # Setup output directory
    if output_dir is None:
        output_dir = Path(tempfile.mkdtemp(prefix="pdf_images_"))
    else:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

    # Normalize format
    format = format.lower()
    if format == "jpeg":
        format = "jpg"

    scale = dpi / 72.0
    results = []
    with pdf_path.open("rb") as source, _open_pdfium(pdf_path) as (document, count):

        @cache
        def read_pages():
            from pypdf import PdfReader

            return PdfReader(source).pages

        if pages is None:
            pages_to_render = range(count)
        elif isinstance(pages, int):
            pages_to_render = [pages]
        else:
            pages_to_render = pages

        for page_num in pages_to_render:
            if not 0 <= page_num < count:
                logger.warning(f"Page {page_num} out of range, skipping")
                continue

            filename = (
                page_filename(page_num)
                if page_filename is not None
                else f"{prefix}_{page_num + 1:03d}.{format}"
            )
            filepath = output_dir / filename
            # PDFium does not apply the page's UserUnit to render scale.
            unit = float(read_pages()[page_num].user_unit) if respect_user_unit else 1
            with _render_page(
                document, page_num, scale * unit, use_media_box, read_pages
            ) as image:
                options = (
                    {"quality": quality}
                    if filepath.suffix.lower() in {".jpg", ".jpeg"}
                    else {}
                )
                image.save(filepath, **options)
                width, height = image.size

            results.append(
                {
                    "page": page_num,
                    "path": str(filepath),
                    "width": width,
                    "height": height,
                    "dpi": dpi,
                    "format": filepath.suffix.removeprefix(".").lower(),
                }
            )
            logger.debug(f"Rendered page {page_num + 1} to {filepath}")

    logger.info(f"Rendered {len(results)} pages from {pdf_path}")
    return results


def _render_page(document, page_num, scale, use_media_box, read_pages):
    with _PDFIUM_LOCK:
        page = document[page_num]
        try:
            media_box = page.get_mediabox(fallback_ok=False)
            if media_box is None:
                # PDFium's box getter ignores inherited page-tree entries.
                inherited = read_pages()[page_num]
                media_box = tuple(float(value) for value in inherited.mediabox)
                page.set_mediabox(*media_box)
                if not use_media_box:
                    page.set_cropbox(*(float(value) for value in inherited.cropbox))
            if use_media_box:
                page.set_cropbox(*media_box)
            bitmap = page.render(scale=scale)
            try:
                return bitmap.to_pil().convert("RGB")
            finally:
                bitmap.close()
        finally:
            page.close()


def pdf_thumbnail(
    pdf_path: Union[str, Path],
    output_path: Optional[Union[str, Path]] = None,
    page: int = 0,
    width: int = 200,
    format: str = "png",
) -> Dict[str, Any]:
    """
    Generate a thumbnail from a PDF page.

    Parameters
    ----------
    pdf_path : str or Path
        Path to PDF file
    output_path : str or Path, optional
        Path to save thumbnail. If None, auto-generates.
    page : int, default 0
        Page to use for thumbnail (0-indexed)
    width : int, default 200
        Thumbnail width in pixels (height auto-calculated)
    format : str, default 'png'
        Output format ('png', 'jpg')

    Returns
    -------
    dict
        Thumbnail info with path, width, height

    Examples
    --------
    >>> thumb = pdf_thumbnail("paper.pdf")
    >>> print(thumb['path'])
    """
    try:
        import fitz
    except ImportError:
        raise ImportError(
            "PyMuPDF required for PDF thumbnails. Install with: pip install PyMuPDF"
        )

    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")

    doc = fitz.open(pdf_path)

    try:
        if page < 0 or page >= len(doc):
            raise IndexError(f"Page {page} out of range. PDF has {len(doc)} pages.")

        pdf_page = doc[page]

        # Calculate zoom to achieve desired width
        page_rect = pdf_page.rect
        zoom = width / page_rect.width
        matrix = fitz.Matrix(zoom, zoom)

        pix = pdf_page.get_pixmap(matrix=matrix)

        # Determine output path
        if output_path is None:
            output_dir = Path(tempfile.mkdtemp(prefix="pdf_thumb_"))
            output_path = output_dir / f"{pdf_path.stem}_thumb.{format}"
        else:
            output_path = Path(output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)

        # Save
        pix.save(str(output_path))

        return {
            "path": str(output_path),
            "width": pix.width,
            "height": pix.height,
            "source_page": page,
            "source_pdf": str(pdf_path),
            "format": format,
        }

    finally:
        doc.close()


__all__ = ["pdf_to_images", "pdf_thumbnail"]

# EOF
