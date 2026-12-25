#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_mcp/handlers/test__figures_show_their_sources.py

"""The printed figure shows the author's pictures, and leaves them as they are."""

import hashlib
import os
from pathlib import Path

import pytest
from PIL import Image

from scitex_writer._mcp.handlers._figures_pipeline import process

_CONTENTS = "01_manuscript/contents/figures"
_CONFIG = f"""figures:
  dir: ./{_CONTENTS}
  caption_media_dir: ./{_CONTENTS}/caption_and_media
  jpg_dir: ./{_CONTENTS}/caption_and_media/jpg_for_compilation
  compiled_dir: ./{_CONTENTS}/compiled
  compiled_file: ./{_CONTENTS}/compiled/FINAL.tex
"""


@pytest.fixture
def media(tmp_path) -> Path:
    (tmp_path / "config").mkdir()
    (tmp_path / "config/config_manuscript.yaml").write_text(_CONFIG, encoding="utf-8")
    folder = tmp_path / _CONTENTS / "caption_and_media"
    folder.mkdir(parents=True)
    return folder


def _picture(path: Path, colour: str, age: int = 0, size=(300, 200)) -> Path:
    """A coloured field with a white border, last changed ``age`` seconds ago."""
    image = Image.new("RGB", size, "white")
    image.paste(colour, (40, 40, size[0] - 40, size[1] - 40))
    image.save(path)
    when = path.stat().st_mtime - age
    os.utime(path, (when, when))
    return path


def _compile(media: Path, **options) -> dict:
    result = process(str(media.parents[3]), **options)
    assert result["success"], result
    return result


def _shown(media: Path, name: str = "01_mice.jpg"):
    with Image.open(media / "jpg_for_compilation" / name) as image:
        rgb = image.convert("RGB")
        return max("RGB", key=lambda c: rgb.getpixel((150, 100))["RGB".index(c)])


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize("kind", ["png", "tif"])
def test_a_corrected_picture_with_an_older_date_is_printed(media, kind):
    # Arrange
    _picture(media / f"01_mice.{kind}", "red")
    _compile(media)
    _picture(media / f"01_mice.{kind}", "blue", age=9999)
    # Act
    _compile(media)
    # Assert
    assert _shown(media) == "B"


def test_an_unchanged_picture_is_not_made_again(media):
    # Arrange
    _picture(media / "01_mice.png", "red")
    _compile(media)
    # Act
    again = _compile(media)
    # Assert
    assert (again["converted"], again["warnings"]) == (0, [])


def test_a_png_of_the_author_beside_another_tif_stays_and_is_named(media):
    # Arrange
    _picture(media / "01_mice.png", "blue", age=9999)
    before = _hash(media / "01_mice.png")
    _picture(media / "01_mice.tif", "red")
    # Act
    result = _compile(media)
    # Assert
    assert (
        _hash(media / "01_mice.png") == before
        and "01_mice.png does not show the same as 01_mice.tif" in result["warnings"][0]
    )


def test_a_jpg_that_differs_from_its_png_is_named(media):
    # Arrange: made by an earlier writer, the PNG corrected with its old date
    (media / "jpg_for_compilation").mkdir()
    _picture(media / "jpg_for_compilation/01_mice.jpg", "red")
    _picture(media / "01_mice.png", "blue", age=9999)
    # Act
    result = _compile(media)
    # Assert
    assert "01_mice.jpg does not show the same as 01_mice.png" in result["warnings"][0]


def test_a_deleted_panel_leaves_the_figure(media):
    # Arrange
    for panel in "abc":
        _picture(media / f"01{panel}_part.png", "red")
    (media / "01_parts.tex").write_text("\\caption{Three parts.}", encoding="utf-8")
    _compile(media)
    (media / "01c_part.png").unlink()
    # Act
    _compile(media)
    # Assert
    with Image.open(media / "jpg_for_compilation/01.jpg") as figure:
        assert figure.size == (620, 200)


def test_cropping_leaves_the_picture_of_the_author_alone(media):
    # Arrange
    original = _picture(media.parents[3] / "result.jpg", "red")
    (media / "01_mice.jpg").symlink_to(original)
    before = _hash(original)
    # Act
    _compile(media, crop=True)
    # Assert
    with Image.open(media / "jpg_for_compilation/01_mice.jpg") as printed:
        assert _hash(original) == before and printed.width < 240


def test_a_second_cropped_compile_prints_the_same(media):
    # Arrange
    _picture(media / "01_mice.png", "red")
    _compile(media, crop=True)
    first = _hash(media / "jpg_for_compilation/01_mice.jpg")
    # Act
    _compile(media, crop=True)
    # Assert
    assert _hash(media / "jpg_for_compilation/01_mice.jpg") == first


def test_the_border_is_back_without_cropping(media):
    # Arrange
    _picture(media / "01_mice.png", "red")
    _compile(media, crop=True)
    # Act
    _compile(media)
    # Assert
    with Image.open(media / "jpg_for_compilation/01_mice.jpg") as printed:
        assert printed.size == (300, 200)


def test_a_picture_put_into_the_folder_by_hand_is_not_cropped(media):
    # Arrange
    (media / "jpg_for_compilation").mkdir()
    (media / "01_mice.tex").write_text("\\caption{Mice.}", encoding="utf-8")
    placed = _picture(media / "jpg_for_compilation/01_mice.jpg", "red")
    before = _hash(placed)
    # Act
    result = _compile(media, crop=True)
    # Assert
    assert _hash(placed) == before and "is not cropped" in result["warnings"][-1]


# EOF
