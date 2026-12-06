#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: scripts/shell/modules/process_figures_modules/02_format_conversion.src
#
# Real bash, real files: the module is sourced and its functions run against a
# tmp_path workspace. No mocks.
#
# Dog-food 2026-12-06: the asset step wrote caption_and_media/<name>.jpg
# (a loose copy the media-provenance gate rejects on the next compile) and
# linked jpg_for_compilation/<name>.jpg by ABSOLUTE host path, which does not
# resolve inside the TeX container ("File not found: using draft setting",
# zero embedded images).

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
_MODULE = (
    ROOT_DIR
    / "scripts"
    / "shell"
    / "modules"
    / "process_figures_modules"
    / "02_format_conversion.src"
)


def _media(tmp_path):
    media = tmp_path / "01_manuscript" / "contents" / "figures" / "caption_and_media"
    (media / "jpg_for_compilation").mkdir(parents=True)
    return media


def _run(tmp_path, media, function):
    script = (
        "set -e\n"
        "echo_info() { :; }; echo_success() { :; }; echo_warning() { :; }\n"
        'echo_error() { echo "$1" >&2; }\n'
        f"source '{_MODULE}'\n"
        f"{function}\n"
    )
    env = {
        **os.environ,
        "SCITEX_WRITER_ENGINE_ROOT": str(ROOT_DIR),
        "SCITEX_WRITER_FIGURE_CAPTION_MEDIA_DIR": str(media),
        "SCITEX_WRITER_FIGURE_JPG_DIR": str(media / "jpg_for_compilation"),
    }
    return subprocess.run(
        ["bash", "-c", script],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


class TestAuthoredJpgLink:
    def test_link_into_jpg_for_compilation_is_relative(self, tmp_path):
        # Arrange
        media = _media(tmp_path)
        (media / "01_fig.jpg").write_bytes(b"\xff\xd8\xff")
        # Act
        _run(tmp_path, media, "copy_composed_jpg_files")
        # Assert
        assert os.readlink(media / "jpg_for_compilation" / "01_fig.jpg") == (
            "../01_fig.jpg"
        )

    def test_link_still_resolves_after_the_workspace_moves(self, tmp_path):
        # Arrange: an absolute link breaks exactly here (another mount point).
        media = _media(tmp_path / "a")
        (media / "01_fig.jpg").write_bytes(b"\xff\xd8\xff")
        _run(tmp_path / "a", media, "copy_composed_jpg_files")
        shutil.move(str(tmp_path / "a"), str(tmp_path / "b"))
        moved = Path(str(media).replace(str(tmp_path / "a"), str(tmp_path / "b")))
        # Act
        content = (moved / "jpg_for_compilation" / "01_fig.jpg").read_bytes()
        # Assert
        assert content == b"\xff\xd8\xff"


class TestPngDerivative:
    @pytest.fixture
    def png_media(self, tmp_path):
        pil = pytest.importorskip("PIL.Image")
        if not (
            shutil.which("magick")
            or shutil.which("convert")
            or (ROOT_DIR / "scripts" / "python" / "png_to_jpg.py").is_file()
        ):
            pytest.skip("no PNG->JPG converter available")
        media = _media(tmp_path)
        pil.new("RGB", (4, 4), "white").save(media / "02_plot.png")
        return media

    def test_jpeg_derivative_is_not_written_beside_its_source(
        self, tmp_path, png_media
    ):
        # Arrange
        # Act
        _run(tmp_path, png_media, "png2jpg")
        # Assert
        assert not (png_media / "02_plot.jpg").exists()

    def test_jpeg_derivative_lands_in_jpg_for_compilation(self, tmp_path, png_media):
        # Arrange
        # Act
        _run(tmp_path, png_media, "png2jpg")
        # Assert
        assert (png_media / "jpg_for_compilation" / "02_plot.jpg").is_file()


# EOF
