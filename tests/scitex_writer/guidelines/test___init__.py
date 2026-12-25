#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/guidelines/test___init__.py

"""Every section the package lists has a bundled guideline.

``methods`` was shipped under a file name the loader does not look for, so
``scitex-writer guidelines show-methods`` always failed.
"""

import pytest

from scitex_writer import guidelines


@pytest.mark.parametrize("section", guidelines.list_sections())
def test_bundled_guideline_loads(section):
    # Arrange
    name = section
    # Act
    text = guidelines.get(name)
    # Assert
    assert text.strip()


# EOF
