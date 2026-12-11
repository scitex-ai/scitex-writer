"""The package ships its icon per the SciTeX icon convention (no mocks)."""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import scitex_writer

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

ASSETS = Path(scitex_writer.__file__).resolve().parent / "_assets"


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
