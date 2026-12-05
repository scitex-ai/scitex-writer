#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_confine_rule.py
# Purpose: Hand the engine's Python scripts the package's one statement of what
#          a compile may read (scitex_writer/_compile/_confine.py).

"""The confinement rule, loaded from its file beside the engine.

The engine's scripts run under whatever ``python3`` the caller's PATH holds,
which need not be the interpreter scitex-writer is installed in. The rule is a
standard-library-only module, so it is loaded from its file rather than
imported as ``scitex_writer._compile._confine``:

    <engine>/_compile/_confine.py                    the installed package
    <engine>/src/scitex_writer/_compile/_confine.py  a repository checkout
"""

import importlib.util
import sys
from pathlib import Path

_NAME = "_stxw_confine_rule"


def rule_file() -> Path:
    """Path of ``_confine.py`` for this engine; FileNotFoundError when absent."""
    engine = Path(__file__).resolve().parent.parent.parent
    candidates = (
        engine / "_compile" / "_confine.py",
        engine / "src" / "scitex_writer" / "_compile" / "_confine.py",
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        "scitex-writer's compile confinement rule was not found beside the "
        f"engine at {engine} (looked for {candidates[0]} and {candidates[1]})."
    )


def load():
    """The ``_confine`` module (loaded once per process)."""
    if _NAME in sys.modules:
        return sys.modules[_NAME]
    spec = importlib.util.spec_from_file_location(_NAME, rule_file())
    module = importlib.util.module_from_spec(spec)
    sys.modules[_NAME] = module
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    # ``python3 _confine_rule.py <workspace>``: 0, or 77 and the reason.
    raise SystemExit(load().main(sys.argv[1:]))

# EOF
