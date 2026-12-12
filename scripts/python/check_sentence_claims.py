#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/check_sentence_claims.py
r"""Pre-compile lint: every ``\sclaim`` rests on something.

``\sclaim{<id>}{<supports>}{<sentence>}`` registers a sentence as a claim
verified through what it rests on. Its supports are the listed entries plus
every ``\vclaim``/``\clewval`` and ``\cite`` written in the sentence. When
that list is still empty, the sentence rests on nothing Clew can check: it is
either missing its evidence or it is plain prose (a definition, a hypothesis,
speculation) that should not be a claim. Also flagged: an empty id, and one
id used for two different sentences.

Deterministic: reads the project's ``.tex`` sources only (no store, no
network). Level ``sentence_claims`` (``--level``, env
``SCITEX_WRITER_SENTENCE_CLAIMS``, ``config.yaml`` ``sentence_claims.level``),
default ``error``:

  off   -- skip
  warn  -- report, exit 0
  error -- report, exit 1 (blocks the compile)

Usage:
  python check_sentence_claims.py [project_dir] [--level off|warn|error]
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _severity import resolve_level  # noqa: E402

GREEN = "\033[0;32m"
YELLOW = "\033[1;33m"
RED = "\033[0;31m"
BOLD = "\033[1m"
NC = "\033[0m"

_ENV = "SCITEX_WRITER_SENTENCE_CLAIMS"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("project_dir", nargs="?", default=".")
    parser.add_argument("--level", choices=("off", "warn", "error"), default=None)
    args = parser.parse_args(argv)
    project_dir = Path(args.project_dir).resolve()

    level = resolve_level(
        "sentence_claims", args.level, project_dir, default="error", env_var=_ENV
    )
    print(f"\n{BOLD}=== Sentence Claim Check (level={level}) ==={NC}\n")
    if level == "off":
        print(f"  {YELLOW}[WARN]{NC} sentence claim check disabled (level=off)")
        return 0
    blocking = 1 if level == "error" else 0
    tag, color = ("FAIL", RED) if level == "error" else ("WARN", YELLOW)
    try:
        from scitex_writer._mcp.handlers._sentence_claims import problems, scan_project
    except Exception as exc:  # broken install -- surface it, never skip silently
        print(f"  {color}[{tag}]{NC} cannot import scitex_writer: {exc}")
        return blocking

    claims = scan_project(project_dir)
    if not claims:
        print(f"  {GREEN}[PASS]{NC} no \\sclaim in the manuscript")
        return 0
    found = problems(claims)
    for line in found:
        print(f"  {color}[{tag}]{NC} {line}")
    if found:
        print(
            "  fix: give each \\sclaim the claims it rests on "
            "(\\sclaim{id}{auc,cite:Smith2020}{...}), or write it as plain prose"
        )
        return blocking
    print(
        f"  {GREEN}[PASS]{NC} {len(claims)} \\sclaim sentence(s), each resting "
        "on at least one claim, citation or file"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

# EOF
