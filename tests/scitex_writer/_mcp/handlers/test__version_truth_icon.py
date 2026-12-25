#!/usr/bin/env python3
"""Writer's mark leads the "Compiled with SciTeX Writer" footer.

The mark is the official SciTeX Writer icon, shipped as a vector PDF converted
once from its SVG (no conversion at compile time). The stamp names it only
with the footer on, and draws it only when the file is there.
"""

import hashlib
import json
import sys
import xml.etree.ElementTree as ET

from scitex_writer._mcp.handlers._version_truth import (
    WRITER_ICON_PDF,
    WRITER_ICON_RELPATH,
    place_writer_icon,
    project_stamp_tex,
    version_stamp_tex,
)

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

ASSETS = WRITER_ICON_PDF.parent


def test_stamp_with_footer_names_the_icon():
    # Arrange
    icon = "00_shared/scitex-writer-icon.pdf"
    # Act
    tex = version_stamp_tex("2.49.0", footer=True, icon=icon)
    # Assert
    assert "\\def\\ScitexWriterIcon{00_shared/scitex-writer-icon.pdf}" in tex


def test_stamp_without_footer_names_no_icon():
    # Arrange
    icon = "00_shared/scitex-writer-icon.pdf"
    # Act
    tex = version_stamp_tex("2.49.0", footer=False, icon=icon)
    # Assert
    assert "ScitexWriterIcon" not in tex


def test_stamp_refuses_an_icon_path_with_tex_specials():
    # Arrange
    hostile = "x}\\input{/etc/passwd}.pdf"
    # Act
    tex = version_stamp_tex("2.49.0", footer=True, icon=hostile)
    # Assert
    assert "\\def\\ScitexWriterIcon" not in tex


def test_footer_draws_the_icon_only_when_its_file_exists():
    # Arrange
    # Act
    tex = version_stamp_tex("2.49.0", footer=True)
    # Assert
    assert "\\IfFileExists\\expandafter{\\ScitexWriterIcon}" in tex


def test_place_writer_icon_copies_the_shipped_pdf(tmp_path):
    # Arrange
    # Act
    place_writer_icon(tmp_path)
    # Assert
    assert (tmp_path / WRITER_ICON_RELPATH).read_bytes() == WRITER_ICON_PDF.read_bytes()


def test_place_writer_icon_returns_the_compile_relative_path(tmp_path):
    # Arrange
    # Act
    rel = place_writer_icon(tmp_path)
    # Assert
    assert rel == "00_shared/scitex-writer-icon.pdf"


def test_project_stamp_places_and_names_the_icon(tmp_path):
    # Arrange
    # Act
    tex = project_stamp_tex(tmp_path, "2.49.0", footer=True)
    # Assert
    assert "\\def\\ScitexWriterIcon{00_shared/scitex-writer-icon.pdf}" in tex


def test_icon_pdf_was_converted_from_the_shipped_svg():
    # Arrange
    sidecar = json.loads(
        WRITER_ICON_PDF.with_name(WRITER_ICON_PDF.name + ".source.json").read_text()
    )
    svg = ASSETS / "icon.svg"
    # Act
    current = hashlib.sha256(svg.read_bytes()).hexdigest()
    # Assert -- reconvert the PDF when the mark changes
    assert sidecar["source_sha256"] == current


# The icon file and what icon.toml says about it.


def _meta() -> dict:
    with open(ASSETS / "icon.toml", "rb") as fh:
        return tomllib.load(fh)["icon"]


def test_icon_metadata_declares_licence_and_source():
    # Arrange
    meta = _meta()
    # Act
    declared = (bool(meta.get("licence")), meta.get("source"))
    # Assert
    assert declared == (True, "font-awesome-free")


def test_icon_file_is_an_svg_document():
    # Arrange
    icon = ASSETS / _meta().get("file", "icon.svg")
    # Act
    root = ET.parse(icon).getroot()
    # Assert
    assert root.tag == "{http://www.w3.org/2000/svg}svg"


def test_icon_file_has_no_embedded_raster():
    # Arrange
    icon = ASSETS / _meta().get("file", "icon.svg")
    # Act
    tags = {el.tag.rsplit("}", 1)[-1] for el in ET.parse(icon).getroot().iter()}
    # Assert
    assert not tags & {"image", "foreignObject", "script"}
