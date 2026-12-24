#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/article/conftest.py

"""Fixtures: the shipped JA sample article bundle, and a private user scope.

src/scitex_writer/article/examples/sample-ja is a small Japanese article:
two sections, one full-width table whose cells cite claims, one figure, four
claims on a source CSV.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from scitex_writer import article

SAMPLE_DIR = Path(article.__file__).parent / "examples" / "sample-ja"
_ENV = ("SCITEX_DIR", "SCITEX_WRITER_ARTICLE_PROFILE")


def set_env(name: str, value: str | None) -> None:
    if value is None:
        os.environ.pop(name, None)
    else:
        os.environ[name] = value


@pytest.fixture(autouse=True)
def user_scope(tmp_path) -> Path:
    """A private ``$SCITEX_DIR`` (real env, restored after), so no host
    ``~/.scitex/writer`` profile or config reaches a test; returns
    ``$SCITEX_DIR/writer`` with an empty ``profiles/``."""
    saved = {name: os.environ.get(name) for name in _ENV}
    root = tmp_path / "user-scitex"
    (root / "writer" / "profiles").mkdir(parents=True)
    set_env("SCITEX_DIR", str(root))
    set_env("SCITEX_WRITER_ARTICLE_PROFILE", None)
    yield root / "writer"
    for name, value in saved.items():
        set_env(name, value)


@pytest.fixture()
def sample_dir() -> Path:
    return SAMPLE_DIR


@pytest.fixture()
def bundle() -> dict:
    return article.load_bundle(SAMPLE_DIR / "article.json")


@pytest.fixture()
def sample_copy(tmp_path) -> Path:
    """A writable copy of the sample; returns its article.json."""
    target = tmp_path / "sample"
    shutil.copytree(SAMPLE_DIR, target)
    return target / "article.json"


# EOF
