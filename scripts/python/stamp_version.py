#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/stamp_version.py
# Purpose: Refresh 00_shared/scitex_writer_version.tex before a shell compile.
#
#          The Python/CLI/MCP compile rewrote the stamp; the shell engine
#          (compile_*.sh, what `make compile` runs) did not, so a PDF built by
#          one version kept the version of whatever last ran update-project.
#          The logic lives in scitex_writer._mcp.handlers._version_truth.
#          write_version_stamp (the ONE writer of the stamp); this is its
#          command-line face for the shell engine.
#
#          Fails loud (exit 1): a stamp naming a version that did not build
#          the PDF is the provenance error this file exists to prevent.
#
# Usage: python stamp_version.py PROJECT_ROOT

import sys
from pathlib import Path


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: stamp_version.py PROJECT_ROOT", file=sys.stderr)
        return 2
    try:
        from scitex_writer._mcp.handlers._version_truth import write_version_stamp

        version = write_version_stamp(Path(args[0]))
    except Exception as exc:  # noqa: BLE001 - reported, the compile stops
        print(f"ERROR: version stamp not written: {exc}", file=sys.stderr)
        return 1
    print(f"INFO:     Version stamp: SciTeX Writer v{version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# EOF
