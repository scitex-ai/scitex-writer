#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_django/test_views_editor_narrow_and_dock.py

"""Editor-v2 at phone width, under the hub dock, and on file open.

Site audit D5: at 390px the toolbar ran off-screen (Compile unreachable) and
the shell's floating "Back to Store" link covered the document picker.
Site audit D6: opening a section re-saved it, because Monaco reports the
programmatic setValue as a content change and the autosave took it as an edit.
"""

import json
import re
import tempfile
from pathlib import Path

import pytest
from django.test import RequestFactory

from scitex_writer._django import views

_DJANGO_DIR = Path(__file__).resolve().parents[3] / "src" / "scitex_writer" / "_django"
_NARROW_CSS = _DJANGO_DIR / "static" / "writer" / "css" / "editor-narrow-and-dock.css"
_FILE_SAVING_TS = _DJANGO_DIR / "frontend" / "src" / "file-saving.ts"
_INDEX_JS = _DJANGO_DIR / "static" / "writer" / "assets" / "index.js"


def _media_block(css: str, query: str) -> str:
    start = css.index(query)
    depth = 0
    for position in range(css.index("{", start), len(css)):
        depth += {"{": 1, "}": -1}.get(css[position], 0)
        if depth == 0:
            return css[start : position + 1]
    raise ValueError(f"unterminated block for {query}")


@pytest.fixture
def project_dir():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "01_manuscript" / "contents").mkdir(parents=True)
        (root / "01_manuscript" / "contents" / "abstract.tex").write_text(
            "\\begin{abstract}「x」\\end{abstract}\n", encoding="utf-8"
        )
        (root / "00_shared").mkdir()
        yield root


def test_toolbar_wraps_whenever_its_actions_do_not_fit():
    # Arrange: a host panel can narrow writer on a wide window, so wrapping
    # must not wait for a narrow viewport.
    css = _NARROW_CSS.read_text(encoding="utf-8")
    # Act
    rule = re.search(r"(?m)^\.writer-toolbar\s*\{([^}]*)\}", css)
    # Assert
    assert rule and re.search(r"flex-wrap:\s*wrap", rule.group(1))


def test_narrow_rules_follow_the_writers_width_not_the_windows():
    # Arrange
    css = _NARROW_CSS.read_text(encoding="utf-8")
    # Act
    container = re.search(
        r"\.writer-app\s*\{[^}]*container:\s*writer\s*/\s*inline-size", css
    )
    narrow = _media_block(css, "@container writer (max-width: 768px)")
    # Assert
    assert container and "@media" not in css and ".writer-toolbar-overflow" in narrow


def test_compile_never_shrinks_while_the_status_line_gives_way():
    # Arrange
    css = _NARROW_CSS.read_text(encoding="utf-8")
    # Act
    buttons = re.search(r"\.writer-toolbar-right > \*\s*\{([^}]*)\}", css).group(1)
    status = re.search(
        r"\.writer-toolbar-right > \.compile-status-text\s*\{([^}]*)\}", css
    ).group(1)
    # Assert
    assert "flex-shrink: 0" in buttons and "min-width: 0" in status


def test_pdf_refits_when_its_pane_narrows_without_a_window_resize():
    # Arrange: a host side panel narrows writer while the window keeps its size.
    source = (_DJANGO_DIR / "frontend" / "src" / "pdf-viewer.ts").read_text(
        encoding="utf-8"
    )
    # Act
    observer = source[source.index("private refitOnResize(") :]
    # Assert
    assert "new ResizeObserver(" in observer[:900] and "this.fit()" in observer[:900]


def test_a_chosen_zoom_is_not_overridden_by_a_refit():
    # Arrange
    source = (_DJANGO_DIR / "frontend" / "src" / "pdf-viewer.ts").read_text(
        encoding="utf-8"
    )
    # Act
    zoom = source[source.index("  setZoom(delta: number)") :]
    # Assert
    assert "this.followsWidth = false;" in zoom[:300]


def test_shipped_bundle_was_rebuilt_with_the_pdf_refit():
    # Arrange
    static = _DJANGO_DIR / "static" / "writer"
    manifest = json.loads(
        (static / ".vite" / "manifest.json").read_text(encoding="utf-8")
    )
    shipped = " ".join(
        (static / entry["file"]).read_text(encoding="utf-8")
        for entry in manifest.values()
        if entry.get("name") in ("index", "pdf-menu")
    )
    # Act
    observed = "new ResizeObserver(" in shipped and "followsWidth" in shipped
    # Assert
    assert observed


def test_log_panel_is_anchored_to_the_writer_not_the_viewport():
    # Arrange
    css = _NARROW_CSS.read_text(encoding="utf-8")
    # Act
    app = re.search(r"\.writer-app\s*\{([^}]*)\}", css).group(1)
    panel = re.search(r"\.writer-app \.log-panel\s*\{([^}]*)\}", css).group(1)
    # Assert
    assert "position: relative" in app and "position: absolute" in panel


def test_editor_page_loads_the_narrow_and_dock_stylesheet(project_dir):
    # Arrange
    request = RequestFactory().get(f"/?working_dir={project_dir}")
    # Act
    body = views.editor_page(request).content.decode()
    # Assert
    assert "writer/css/editor-narrow-and-dock.css" in body


def test_launcher_link_yields_to_the_hub_site_dock():
    # Arrange
    css = _NARROW_CSS.read_text(encoding="utf-8")
    # Act
    rule = re.search(
        r"body:has\(> \.site-dock\) > \.stx-shell-launcher-link\s*\{([^}]*)\}", css
    )
    # Assert
    assert "display: none" in rule.group(1)


def test_log_panel_clears_the_hub_site_dock():
    # Arrange
    css = _NARROW_CSS.read_text(encoding="utf-8")
    # Act
    rule = re.search(r"\.log-panel\s*\{([^}]*)\}", css).group(1)
    # Assert
    assert "var(\n    --site-dock-clearance," in rule


def test_reading_a_file_does_not_rewrite_it(project_dir):
    # Arrange
    tex = project_dir / "01_manuscript" / "contents" / "abstract.tex"
    before = tex.stat().st_mtime_ns
    request = RequestFactory().get(
        f"/api/file?path=01_manuscript/contents/abstract.tex&working_dir={project_dir}"
    )
    # Act
    views.api_dispatch(request, "api/file")
    # Assert
    assert tex.stat().st_mtime_ns == before


def test_reading_a_file_returns_cjk_content_intact(project_dir):
    # Arrange
    request = RequestFactory().get(
        f"/api/file?path=01_manuscript/contents/abstract.tex&working_dir={project_dir}"
    )
    # Act
    response = views.api_dispatch(request, "api/file")
    # Assert
    assert "「x」" in json.loads(response.content)["content"]


def test_autosave_ignores_the_change_event_of_loading_a_file():
    # Arrange
    source = _FILE_SAVING_TS.read_text(encoding="utf-8")
    # Act
    handler = source[source.index("private typed(): void {") :]
    # Assert
    assert handler.index("if (this.showing) return;") < handler.index("queue.typed(")


def test_loading_a_file_raises_the_loading_flag_around_set_value():
    # Arrange
    source = _FILE_SAVING_TS.read_text(encoding="utf-8")
    # Act
    guarded = re.search(
        r"this\.showing = true;\s*try \{\s*this\.editor\.setValue\(content\);"
        r"\s*\} finally \{\s*this\.showing = false;",
        source,
    )
    # Assert
    assert guarded is not None


def test_shipped_bundle_was_rebuilt_with_the_autosave_guard():
    # Arrange
    bundle = _INDEX_JS.read_text(encoding="utf-8")
    # Act
    guarded = re.search(
        r"try\{this\.editor\.setValue\([\w$]+\)\}finally\{this\.showing=!1\}", bundle
    )
    # Assert
    assert guarded is not None


# EOF
