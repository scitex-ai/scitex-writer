#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/migration/__init__.py

"""Migration tools for importing/exporting scitex-writer projects.

Usage::

    import scitex_writer as sw

    # Import from Overleaf
    result = sw.migration.from_overleaf("project.zip", output_dir="./my-paper")
    result = sw.migration.from_overleaf("project.zip", dry_run=True)

    # Files that can be brought into the editor as a paper
    sw.migration.PAPER_SUFFIXES  # (".zip", ".docx")

    # Export to Overleaf
    result = sw.migration.to_overleaf("./my-paper", output_path="paper.zip")
"""

from ._overleaf_export import to_overleaf
from ._overleaf_import import from_overleaf
from ._paper_file import PAPER_SUFFIXES

__all__ = ["PAPER_SUFFIXES", "from_overleaf", "to_overleaf"]

# EOF
