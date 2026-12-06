#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/render_claims.py
# Purpose: Pre-compile generation step -- regenerate 00_shared/claims_rendered.tex
#          from the scitex-clew claim store (the \vclaim value SSoT; 00_shared/
#          claims.json is its derived export and the "claims in use" signal) before the
#          manuscript is flattened. The shell compile path (compile_*.sh) did
#          NOT regenerate this file, so a stale/hand-edited claims_rendered.tex
#          could ship outdated \vclaim values (or a legacy prototype block)
#          into the PDF. render_claims() fully overwrites the file, so running
#          it here guarantees freshness.
#
#          FAIL LOUD: if claims.json exists but rendering fails, exit non-zero
#          so the compile aborts instead of shipping a stale file. No severity
#          knob -- a render failure when claims.json is present is always a
#          defect (malformed JSON / broken claim), unlike the style/policy
#          checks which a team may legitimately set to warn/off.
#
#          No-op (exit 0) when claims.json is absent: claims are optional.
#          No claim store on this host: exit 0 with a notice; the file holds
#          no values, so every \vclaim prints [claim:<id>] (never stale).

import hashlib
import os
import sys
from pathlib import Path

#: Set by scitex_writer's compile (``_mcp/handlers/_compile.py``) in THIS
#: subprocess's environment when it has just rendered claims_rendered.tex from
#: a host-provided claim store, which this process cannot reach.
PRERENDERED_ENV = "SCITEX_WRITER_CLAIMS_PRERENDERED_SHA256"


def _prerendered_by_caller(project_path: Path) -> bool:
    """True only while the file still has exactly the hash the caller rendered."""
    expected = os.environ.get(PRERENDERED_ENV, "").strip()
    rendered = project_path / "00_shared" / "claims_rendered.tex"
    if not expected or not rendered.is_file():
        return False
    return hashlib.sha256(rendered.read_bytes()).hexdigest() == expected


def main(argv) -> int:
    project_dir = argv[1] if len(argv) > 1 else "."
    project_path = Path(project_dir).resolve()
    claims_json = project_path / "00_shared" / "claims.json"

    if not claims_json.exists():
        return 0

    if _prerendered_by_caller(project_path):
        print(
            "INFO:     claims_rendered.tex was rendered by the caller from the "
            "project's claim store (hash unchanged); not re-rendering"
        )
        return 0

    try:
        from scitex_writer._mcp.handlers._claim import render_claims
    except Exception as exc:  # ImportError or a broken install -- surface it
        print(
            f"ERRO:     Cannot import render_claims to regenerate "
            f"claims_rendered.tex: {exc}",
            file=sys.stderr,
        )
        return 1

    # No claim store on this host (the compile said so, or none exists):
    # render_claims writes no values -- each \vclaim prints [claim:<id>] --
    # and says so in a notice. That is information, not a failure.
    result = render_claims(str(project_path))
    no_store = result.get("store_state") == "none"
    for notice in result.get("notices") or ():
        if no_store:
            print(f"INFO:     {notice}")
        else:
            print(f"WARN:     {notice}", file=sys.stderr)
    if not result.get("success"):
        print(
            f"ERRO:     Failed to render claims_rendered.tex from {claims_json}: "
            f"{result.get('error', 'unknown error')}. Claims are read from the "
            f"scitex-clew store (claims.json is only its export); fix the store "
            f"connection or the claim definitions -- compiling now would ship a stale "
            f"claims_rendered.tex.",
            file=sys.stderr,
        )
        return 1

    if no_store:
        print(
            "INFO:     Rendered claims_rendered.tex without claim values (no claim store)"
        )
        return 0
    print(
        f"INFO:     Rendered claims_rendered.tex "
        f"({result.get('claims_count', 0)} claims) from the scitex-clew store"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

# EOF
