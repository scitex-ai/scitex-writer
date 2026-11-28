"""Django bootstrap and a served writer API over a fresh spool per test."""

from __future__ import annotations

import os

import django
import pytest
from django.conf import settings

if not settings.configured:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "scitex_writer._django.settings")
    django.setup()


@pytest.fixture
def spool(tmp_path):
    """A spool directory, with the writer API served against it."""
    from django.core.cache import caches
    from django.test import override_settings

    from ._support import hooks

    path = tmp_path / "spool"
    path.mkdir()
    with override_settings(**hooks(path)):
        caches["default"].clear()
        yield path
