#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/magazine/conftest.py

"""Fixtures: the shipped JA sample article bundle.

src/scitex_writer/magazine/examples/sample-ja is a small Japanese article:
two sections, one full-width table whose cells cite claims, one figure, four
claims on a source CSV.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from scitex_writer import magazine

SAMPLE_DIR = Path(magazine.__file__).parent / "examples" / "sample-ja"


@pytest.fixture()
def sample_dir() -> Path:
    return SAMPLE_DIR


@pytest.fixture()
def bundle() -> dict:
    return magazine.load_bundle(SAMPLE_DIR / "article.json")


@pytest.fixture()
def sample_copy(tmp_path) -> Path:
    """A writable copy of the sample; returns its article.json."""
    target = tmp_path / "sample"
    shutil.copytree(SAMPLE_DIR, target)
    return target / "article.json"


# EOF
