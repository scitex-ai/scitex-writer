"""The PDF pane is readable on a phone and matches the editor in dark mode.

Seen on a 390x844 phone (DPR 2, 2026-12-06): after Compile the abstract filled
a third of the screen at an unreadable size with the sheet's margins around it,
and it was blurry (the page canvas was backed at CSS size and upscaled).

* A narrow pane fits the page's TEXT block (pdf-viewer.ts ``fitModeFor``,
  unit-tested in ``frontend/tests/pdf-fit.test.cjs``); the SDK viewer renders
  the page at the device pixel ratio. Both must be in the SHIPPED bundle.
* On a phone the wider-than-pane page is reachable by sideways scroll, and
  finger drags scroll/pinch instead of drawing.
* Dark mode: the PDF pane sits on the editor's own background token.
"""

import json
import re
from pathlib import Path

_DJANGO_DIR = Path(__file__).resolve().parents[3] / "src" / "scitex_writer" / "_django"
_STATIC = _DJANGO_DIR / "static" / "writer"
_CSS = _STATIC / "css"


def _shipped(*names):
    manifest = json.loads((_STATIC / ".vite" / "manifest.json").read_text("utf-8"))
    return " ".join(
        (_STATIC / entry["file"]).read_text(encoding="utf-8")
        for entry in manifest.values()
        if entry.get("name") in names
    )


def test_shipped_bundle_fits_the_text_block_on_a_narrow_pane():
    # Arrange
    shipped = _shipped("index", "pdf-menu")
    # Act
    observed = ("fitContentWidth" in shipped, "getTextContent" in shipped)
    # Assert
    assert observed == (True, True)


def test_shipped_bundle_renders_the_page_at_the_device_pixel_ratio():
    # Arrange
    shipped = _shipped("index", "pdf-menu")
    # Act
    observed = re.search(
        r"\b(?P<size>\w+)=\w+\([^;]*window\.devicePixelRatio\);"
        r"(?P<canvas>\w+)\.width=(?P=size)\.width,"
        r"(?P=canvas)\.height=(?P=size)\.height,"
        r'Object\.assign\((?P=canvas)\.style,\{[^}]*width:"100%",height:"100%"\}\)',
        shipped,
    )
    # Assert
    assert observed is not None


def test_a_phone_can_scroll_and_pinch_the_wider_page():
    # Arrange
    css = (_CSS / "editor-mobile.css").read_text(encoding="utf-8")
    # Act
    host = re.search(
        r'body\[data-writer-mobile-pane="preview"\] \.pdf-viewer-host\s*\{([^}]*)\}',
        css,
    ).group(1)
    canvas = re.search(
        r'body\[data-writer-mobile-pane="preview"\] \.pdf-viewer-host canvas\s*\{([^}]*)\}',
        css,
    ).group(1)
    # Assert
    assert (
        "align-items: stretch" in host,
        "overflow-x: auto" in host,
        "pinch-zoom" in canvas,
    ) == (True, True, True)


def test_dark_pdf_pane_uses_the_editor_background_token():
    # Arrange
    css = (_CSS / "editor.css").read_text(encoding="utf-8")
    # Act
    rule = re.search(
        r'\.writer-app\[data-theme="dark"\] \.pdf-viewer-host\s*\{([^}]*)\}', css
    ).group(1)
    # Assert
    assert rule.strip() == "background: var(--cm-bg);"
