#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/__init__.py

"""
LaTeX compilation module for writer.

Provides organized compilation functionality:
- manuscript: Manuscript compilation with figure/conversion options
- supplementary: Supplementary materials compilation
- revision: Revision response compilation with change tracking
- _runner: Script execution engine
- _parser: Output parsing utilities
- _validator: Pre-compile validation
"""

from __future__ import annotations

from importlib import import_module

# The preview reader imports the slot file rules in a short-lived process.
# Loading those rules does not require the compilation API or its dependencies.
_EXPORTS = {
    "CompilationResult": ".._dataclasses",
    "compile": "._compile_unified",
    "run_compile": "._runner",
    "compile_content": ".content",
    "compile_manuscript": ".manuscript",
    "compile_revision": ".revision",
    "compile_supplementary": ".supplementary",
}


def __getattr__(name):
    if name not in _EXPORTS:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(_EXPORTS[name], __name__), name)
    globals()[name] = value
    return value


def __dir__():
    return sorted(globals().keys() | _EXPORTS.keys())


__all__ = [
    "compile",
    "run_compile",
    "compile_content",
    "compile_manuscript",
    "compile_supplementary",
    "compile_revision",
    "CompilationResult",
]

# EOF
