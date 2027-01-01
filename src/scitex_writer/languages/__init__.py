#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/languages/__init__.py

"""A paper in several languages, whose original (SSOT) an agent keeps."""

from ._api import list_changes, list_waiting_papers, mark_in_step

__all__ = ["list_changes", "list_waiting_papers", "mark_in_step"]

# EOF
