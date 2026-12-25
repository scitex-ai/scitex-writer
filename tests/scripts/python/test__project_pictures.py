#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test__project_pictures.py

"""A full compile names a picture of the project's main folder by a link."""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

from _project_pictures import link_project_pictures  # noqa: E402

_TEXT = r"\includegraphics{figures/leaf.pdf}"


def _base(tmp_path):
    (tmp_path / "figures").mkdir()
    (tmp_path / "figures" / "leaf.pdf").write_bytes(b"%PDF")
    base = tmp_path / ".scitex" / "writer" / "01_manuscript" / "base.tex"
    base.parent.mkdir(parents=True)
    base.write_text("")
    return base


def test_the_flattened_text_names_the_link(tmp_path):
    # Arrange
    base = _base(tmp_path)
    # Act
    linked = link_project_pictures(_TEXT, base)
    # Assert
    assert linked == (
        r"\includegraphics{01_manuscript/contents/figures/compiled/from_project"
        "/figures/leaf.pdf}"
    )


# EOF
