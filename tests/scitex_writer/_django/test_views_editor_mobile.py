#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_django/test_views_editor_mobile.py

"""Writer's phone layout: one pane at a time, 44px targets.

The scitex-ui shell stacks every pane vertically below 768px. That is right for
a workspace and wrong for writer — the section list, the editor and the PDF
became three full-height blocks in one column, so compiling from a phone meant
scrolling the editor off screen to reach the controls. Writer now swaps panes
itself, inside `.writer-app`, and keeps the desktop split untouched.

NO bottom action bar (operator 2026-10-22): Log/Compile live in the toolbar
row on every viewport and Save is autosave, so no second fixed bar duplicates
them.

These are source-level assertions on purpose: what can be checked without a
browser is the structure (which pane each state selects, where the compile
button forwards to, whether a rule leaked out of the media query). The
measurement at 390x844 is the hub's site audit, not this file.
"""

import json
import re
import tempfile
from pathlib import Path

import pytest
from django.test import RequestFactory

from scitex_writer._django import views

_DJANGO_DIR = Path(__file__).resolve().parents[3] / "src" / "scitex_writer" / "_django"
_MOBILE_CSS = _DJANGO_DIR / "static" / "writer" / "css" / "editor-mobile.css"
_NARROW_CSS = _DJANGO_DIR / "static" / "writer" / "css" / "editor-narrow-and-dock.css"
_MOBILE_TS = _DJANGO_DIR / "frontend" / "src" / "mobile.ts"
_SECTIONS_TS = _DJANGO_DIR / "frontend" / "src" / "sections.ts"
_INDEX_TS = _DJANGO_DIR / "frontend" / "src" / "index.ts"
_SRC = _DJANGO_DIR / "frontend" / "src"
_INDEX_JS = _DJANGO_DIR / "static" / "writer" / "assets" / "index.js"
_MANIFEST = _DJANGO_DIR / "manifest.json"

_MOBILE_QUERY = "@media (max-width: 768px)"


def _media_block(css: str, query: str) -> str:
    """The body of `query`'s block, braces balanced (nested blocks included)."""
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
            "\\begin{abstract}x\\end{abstract}\n", encoding="utf-8"
        )
        (root / "00_shared").mkdir()
        yield root


def _editor_html(project_dir) -> str:
    request = RequestFactory().get(f"/?working_dir={project_dir}")
    return views.editor_page(request).content.decode()


# --- the page ships the layout ------------------------------------------------


def test_editor_page_loads_the_mobile_stylesheet(project_dir):
    # Arrange
    stylesheet = "writer/css/editor-mobile.css"
    # Act
    body = _editor_html(project_dir)
    # Assert
    assert f'href="/static/{stylesheet}"' in body


def test_editor_page_renders_the_pane_switcher(project_dir):
    # Arrange
    panes = {"files", "editor", "preview", "details"}
    # Act
    body = _editor_html(project_dir)
    # Assert
    assert {m for m in re.findall(r'data-mobile-pane="(\w+)"', body)} == panes


def test_editor_page_has_no_bottom_action_bar(project_dir):
    # Arrange: operator 2026-10-22 — Log/Compile live in the toolbar row on
    # every viewport and Save is autosave, so no second fixed bar duplicates
    # them. These are the retired second-row markers.
    retired = (
        "writer-mobile-actions",
        "btn-mobile-save",
        "btn-mobile-log",
        "btn-mobile-compile",
        "data-stx-action-bar",
        "data-stx-action-bar-item",
    )
    # Act
    body = _editor_html(project_dir)
    # Assert
    assert [m for m in retired if m in body] == []


def test_no_action_bar_stylesheet_is_linked(project_dir):
    # Arrange: the shared action-bar primitive left with the bar.
    # Act
    body = _editor_html(project_dir)
    # Assert
    assert "scitex_sdk/ui/css/app/action-bar.css" not in body


def test_toolbar_overflow_uses_hamburger_icon(project_dir):
    # Arrange: operator 2026-10-23 — the overflow disclosure is a hamburger
    # again, matching the PDF pane menu (no three-dots anywhere).
    # Act
    body = _editor_html(project_dir)
    # Assert
    assert "fa-ellipsis-h" not in body and "fa-bars" in body


def test_desktop_toolbar_controls_share_one_height():
    # Arrange: operator 2026-10-23 — same-row selects and buttons align at
    # 32px on desktop (44px touch floor stays for phones, next test).
    css = (_DJANGO_DIR / "static" / "writer" / "css" / "editor.css").read_text(
        encoding="utf-8"
    )
    # Act
    aligned = re.search(
        r"\.writer-toolbar \.writer-select,\s*\.writer-toolbar \.btn\s*"
        r"\{\s*height:\s*32px;\s*min-height:\s*32px;",
        css,
    )
    # Assert
    assert aligned is not None


def test_phone_selects_keep_the_44px_floor():
    # Arrange: the desktop 32px alignment must not leak onto phones — the
    # global select floor stays 44px for touch targets.
    css = (_DJANGO_DIR / "static" / "writer" / "css" / "editor.css").read_text(
        encoding="utf-8"
    )
    # Act
    floor = re.search(r"\.writer-select\s*\{[^}]*min-height:\s*44px", css)
    # Assert
    assert floor is not None


def test_mobile_wires_no_action_bar_forwarding():
    # Arrange: with the bar gone, nothing forwards to it — the retired
    # mount call, button id, and save/log hooks must be absent from both
    # TypeScript entry points.
    mobile = _MOBILE_TS.read_text(encoding="utf-8")
    index = _INDEX_TS.read_text(encoding="utf-8")
    retired = ("mountActionBar", "btn-mobile-compile", "onSave", "onToggleLog")
    sources = (mobile, index)
    # Act
    leaked = [(n, i) for i, s in enumerate(sources) for n in retired if n in s]
    # Assert
    assert leaked == []


def test_ctrl_wheel_steps_editor_font_through_the_select():
    # Arrange: operator 2026-10-23 — ctrl+wheel is desktop IDE behavior;
    # it reuses the toolbar select so control and editor stay in sync.
    source = (_SRC / "editor-font-zoom.ts").read_text(encoding="utf-8")
    # Act
    # Assert
    assert (
        ("ctrlKey" in source)
        and ('new Event("change")' in source)
        and ("font-size-select" in source)
    )


def test_monaco_uses_writer_scoped_chrome_matching_themes():
    # Arrange: operator 2026-10-23 — writer-dark/writer-light extend the
    # shared scitex-* themes with shell-matching surfaces only. The dark
    # surface is the app's bluish-gray (--bg-secondary/--toolbar-bg),
    # not neutral-black, so the editor sits flat against the chrome.
    source = (_SRC / "editor-theme.ts").read_text(encoding="utf-8")
    # Act
    # Assert
    assert (
        ('"writer-dark"' in source)
        and ('"writer-light"' in source)
        and ('"editor.background": "#161b22"' in source)
        and ("new MutationObserver(applyWriterTheme)" in source)
    )


def test_editor_pane_is_the_one_marked_active_in_the_markup(project_dir):
    # Arrange
    editor_button = r'data-mobile-pane="editor"[^>]*aria-current="true"'
    # Act
    body = _editor_html(project_dir)
    # Assert
    assert re.search(editor_button, body, re.S)


def test_pane_state_is_set_before_the_deferred_bundle_runs(project_dir):
    # Arrange
    body = _editor_html(project_dir)
    # Act
    inline = body.index('document.body.dataset.writerMobilePane = "editor"')
    bundle = body.index("writer/assets/index.js")
    # Assert
    assert inline < bundle


def test_mobile_layout_is_declared_in_the_manifest():
    # Arrange
    manifest = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    # Act
    declared = manifest.get("mobile_layout")
    # Assert
    assert declared is True


def test_files_pane_mounts_the_shared_section_list(project_dir):
    # Arrange
    mount = 'id="writer-mobile-section-list"'
    # Act
    body = _editor_html(project_dir)
    # Assert
    assert mount in body


# --- one pane at a time -------------------------------------------------------


def test_phone_layout_starts_from_every_pane_hidden():
    # Arrange
    css = _MOBILE_CSS.read_text(encoding="utf-8")
    # Act
    hidden = _media_block(css, _MOBILE_QUERY)
    # Assert
    assert re.search(
        r"body\[data-writer-mobile-pane\]\s+\.writer-mobile-files,\s*"
        r"body\[data-writer-mobile-pane\]\s+\.writer-editor-pane,\s*"
        r"body\[data-writer-mobile-pane\]\s+\.writer-preview-pane,\s*"
        r"body\[data-writer-mobile-pane\]\s+\.details-pane\s*\{\s*"
        r"display:\s*none",
        hidden,
    )


def test_each_pane_value_restores_exactly_its_own_pane():
    # Arrange
    pairs = {
        "files": ".writer-mobile-files",
        "editor": ".writer-editor-pane",
        "preview": ".writer-preview-pane",
        "details": ".details-pane",
    }
    css = _MOBILE_CSS.read_text(encoding="utf-8")
    # Act
    shown = _media_block(css, _MOBILE_QUERY)
    # Assert
    assert all(
        re.search(
            rf'body\[data-writer-mobile-pane="{pane}"\]\s+{re.escape(selector)}',
            shown,
        )
        for pane, selector in pairs.items()
    )


def test_the_desktop_chrome_is_absent_by_default():
    # Arrange
    css = _MOBILE_CSS.read_text(encoding="utf-8")
    # Act
    outside = css[: css.index(_MOBILE_QUERY)]
    # Assert
    assert re.search(
        r"\.writer-mobile-panes,\s*"
        r"\.writer-mobile-files\s*\{\s*display:\s*none",
        outside,
    )


def test_the_switcher_switches_that_state_on_click():
    # Arrange
    source = _MOBILE_TS.read_text(encoding="utf-8")
    # Act
    handler = source[
        source.index('querySelectorAll<HTMLButtonElement>("[data-mobile-pane]")') :
    ]
    # Assert
    assert 'addEventListener("click", () => this.setPane(pane))' in handler


def test_the_switcher_does_not_hijack_touch_gestures():
    # Arrange: the ONLY touch listeners are the edge-zone swipe (edge starts
    # only, vertical-drift cancelled) — nothing claims gestures over the
    # editor or PDF surfaces where Monaco/PDF own the drag.
    source = _MOBILE_TS.read_text(encoding="utf-8")
    # Act
    starts = source.count('"touchstart"')
    # Assert
    assert starts == 1 and "EDGE_PX" in source


def test_edge_swipe_ignores_mid_screen_starts():
    # Arrange: the swipe only arms when the touch starts at a screen edge.
    source = _MOBILE_TS.read_text(encoding="utf-8")
    # Act
    # Assert
    assert "t.clientX > EDGE_PX" in source


def test_edge_swipe_cancels_on_vertical_drift_or_multitouch():
    # Arrange: scrolls and pinch/zoom must never become pane switches.
    source = _MOBILE_TS.read_text(encoding="utf-8")
    # Act
    # Assert
    assert "SLOP_PX" in source and "e.touches.length !== 1" in source


def test_opening_a_section_returns_to_the_editor_pane():
    # Arrange
    source = _INDEX_TS.read_text(encoding="utf-8")
    # Act
    handler = source[source.index("void loadSection(section);") :]
    # Assert
    assert 'mobile.setPane("editor")' in handler[:400]


def test_section_click_and_selection_use_one_data_source():
    # Arrange
    source = _SECTIONS_TS.read_text(encoding="utf-8")
    # Act
    listed = source[source.index("private renderList()") :]
    # Assert
    assert "this.sections.forEach" in listed


# --- the toolbar row owns Save/Log/Compile (no bar) ---------------------------


def test_touch_targets_meet_the_44px_minimum():
    # Arrange
    css = _MOBILE_CSS.read_text(encoding="utf-8")
    # Act
    phone = _media_block(css, _MOBILE_QUERY)
    # Assert
    assert "--writer-touch-target-min: 44px" in phone


def test_pane_buttons_use_the_local_touch_target():
    # Arrange: with no bar, the only finger targets left are the pane
    # switcher buttons, which name the local token.
    css = _MOBILE_CSS.read_text(encoding="utf-8")
    phone = _media_block(css, _MOBILE_QUERY)
    # Act
    found = re.search(
        r"\.writer-mobile-pane-btn\s*\{[^}]*min-height:\s*var\(--writer-touch-target-min\)",
        phone,
    )
    # Assert
    assert found


def test_toolbar_owns_log_compile_on_every_viewport(project_dir):
    # Arrange: operator 2026-10-22 — the toolbar row carries Log and Compile
    # + the Draft/Full select on desktop AND phone; Save is autosave with a
    # status indicator. Nothing forwards, nothing mirrors.
    present = (
        'id="btn-compile"',
        'id="btn-toggle-log"',
        'id="compile-mode-select"',
        'id="save-status"',
    )
    # Act
    body = _editor_html(project_dir)
    # Assert
    assert [m for m in present if m not in body] == []


# --- the PDF pane fits the width ---------------------------------------------


def test_entering_the_pdf_pane_fits_the_page_to_the_width():
    # Arrange
    source = _INDEX_TS.read_text(encoding="utf-8")
    # Act
    change = source[source.index("onPaneChange:") :]
    # Assert
    assert 'pane === "preview") pdf?.setFitWidth();' in change[:400]


def test_the_pdf_pane_cannot_overflow_its_container():
    # Arrange
    css = _MOBILE_CSS.read_text(encoding="utf-8")
    # Act
    phone = _media_block(css, _MOBILE_QUERY)
    # Assert
    assert re.search(
        r'body\[data-writer-mobile-pane="preview"\]\s+\.writer-preview-pane,[^}]*'
        r"overflow-x:\s*hidden",
        phone,
    )


# --- the editor keeps its code width ----------------------------------------


def test_the_phone_editor_drops_the_glyph_margin_and_minimap():
    # Arrange
    source = (_SRC / "mobile.ts").read_text(encoding="utf-8")
    # Act
    compact = source[source.index("function compactPhoneEditor(") :]
    # Assert
    assert "minimap: { enabled: false }" in compact and "glyphMargin: false" in compact


def test_the_editor_is_relaid_out_when_its_pane_comes_back():
    # Arrange
    source = _INDEX_TS.read_text(encoding="utf-8")
    # Act
    change = source[source.index("onPaneChange:") :]
    # Assert
    assert "editor.getEditor()?.layout()" in change[:400]


# --- one breakpoint, and a rebuilt bundle ------------------------------------


def test_the_typescript_and_the_stylesheet_share_one_breakpoint():
    # Arrange
    source = _MOBILE_TS.read_text(encoding="utf-8")
    css = _MOBILE_CSS.read_text(encoding="utf-8")
    # Act
    declared = re.search(r'MOBILE_BREAKPOINT = "\((max-width: \d+px)\)"', source)
    # Assert
    assert declared and f"@media ({declared.group(1)})" in css


def test_the_phone_toolbar_keeps_compile_log_and_mode():
    # Arrange: the bottom action bar is gone, so the toolbar is the only
    # place these live; hiding them left a phone with no way to compile.
    kept = ["#btn-compile", "#btn-toggle-log", "#compile-mode-select"]
    css = _MOBILE_CSS.read_text(encoding="utf-8")
    # Act
    phone = _media_block(css, _MOBILE_QUERY)
    hidden = " ".join(
        match.group(1) for match in re.finditer(r"([^{}]*)\{\s*display:\s*none", phone)
    )
    # Assert
    assert [control for control in kept if control in hidden] == []


def test_pressing_compile_on_a_phone_shows_the_pdf_pane():
    # Arrange
    source = _INDEX_TS.read_text(encoding="utf-8")
    # Act
    wired = re.search(
        r'"#btn-compile"\)\?\.addEventListener\("click", \(\) => \{\s*'
        r'if \(isMobileViewport\(\)\) mobile\.setPane\("preview"\);',
        source,
    )
    # Assert
    assert wired is not None


def test_the_narrow_toolbar_rule_still_hides_secondary_controls_at_768():
    # Arrange
    css = _NARROW_CSS.read_text(encoding="utf-8")
    # Act
    narrow = _media_block(css, "@container writer (max-width: 768px)")
    # Assert
    assert ".writer-toolbar-overflow" in narrow


def test_shipped_bundle_was_rebuilt_with_the_mobile_layout():
    # Arrange
    # The entry and the chunk it shares with the viewer (mobile.ts lands in
    # whichever the bundler picks; pdf-viewer.ts imports it too).
    static = _INDEX_JS.parent.parent
    manifest = json.loads((static / ".vite" / "manifest.json").read_text("utf-8"))
    bundle = " ".join(
        (static / entry["file"]).read_text(encoding="utf-8")
        for entry in manifest.values()
        if entry.get("name") in ("index", "pdf-menu")
    )
    # Act
    mounted = re.findall(r"writer-mobile-panes|writerMobilePane", bundle)
    # Assert
    assert len(mounted) >= 2


# EOF
