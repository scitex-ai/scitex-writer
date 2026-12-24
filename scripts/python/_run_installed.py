#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_run_installed.py

"""Run or look for an INSTALLED module, whatever the working directory holds.

``python -m NAME`` and ``python -c "import NAME"`` look in the working
directory first, and the engine works in the project's folder. This file is run
by its path instead, and takes its own folder off the list too:

    _run_installed.py scitex_writer figures render -p DIR   like python -m
    _run_installed.py scitex_writer.x:check                 call one function
    _run_installed.py --has pandas cv2                      0 when all import
"""

import sys

# The folder of this file; the working directory is not on the list.
del sys.path[0]

import importlib  # noqa: E402
import runpy  # noqa: E402


def main(argv):
    if len(argv) >= 2 and argv[0] == "--has":
        for name in argv[1:]:
            importlib.import_module(name)
        return 0
    if not argv or argv[0].startswith("-"):
        print(__doc__, file=sys.stderr)
        return 2
    module, _colon, function = argv[0].partition(":")
    if function:
        getattr(importlib.import_module(module), function)()
        return 0
    sys.argv = argv
    runpy.run_module(module, run_name="__main__", alter_sys=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

# EOF
