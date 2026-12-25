#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_claim_derived.py

"""What is derived from the claim store: the value check and the LaTeX macros.

Split out of ``_claim.py`` (which keeps the CRUD handlers and re-exports
these two).
"""

from typing import Dict

from ..._utils._workspace_files import WorkspaceFiles
from ..utils import resolve_project_path
from ._claim_common import _failure, _load_claims
from ._claim_format import (
    describe_sanitize_collisions,
    find_sanitize_collisions,
    unprinted,
)
from ._claim_no_store import (
    load_unless_no_store,
    no_store_check_result,
    render_without_store,
)
from ._claim_paths import OutsideProjectError, resolve_output_file
from ._claim_render import claims_rendered_tex
from ._claim_source import check_claim_against_source
from ._claim_store import CLAIMS_FILE

CLAIMS_RENDERED = "00_shared/claims_rendered.tex"


def check_claim_values(project_dir: str) -> Dict:
    """Re-read every located claim value from its source and compare.

    For each claim registered with ``source_keys``, the value at each locator
    is read from the claim's ``output_file`` NOW and compared with the claim's
    value field within the declared (or precision-implied) tolerance. This is
    the value-level complement of clew's hash check: a hash proves the file is
    unchanged, not that the manuscript number is the number in the file.

    Returns
    -------
    dict
        ``success`` (False only when the check could not run), ``ok`` (no
        mismatches), ``mismatches`` / ``checked`` / ``unlocated`` lists.
    """
    try:
        project_path = resolve_project_path(project_dir).resolve()
        data = load_unless_no_store(project_path, _load_claims)
        if data is None:
            return no_store_check_result(project_path)
        claims = data["claims"]
        checked, mismatches, unlocated = [], [], []
        for claim_id, claim in claims.items():
            keys = claim.get("source_keys") or {}
            if not keys:
                unlocated.append(claim_id)
                continue
            try:
                source = resolve_output_file(project_path, claim.get("output_file"))
            except OutsideProjectError as exc:
                mismatches.append(
                    {"claim_id": claim_id, "ok": False, "detail": str(exc)}
                )
                continue
            for result in check_claim_against_source(
                claim.get("value"),
                str(source) if source else None,
                keys,
                claim.get("tolerance") or {},
            ):
                row = {"claim_id": claim_id, **result}
                (checked if result["ok"] else mismatches).append(row)
        return {
            "success": True,
            "ok": not mismatches,
            "checked": checked,
            "mismatches": mismatches,
            "unlocated": unlocated,
        }
    except Exception as e:
        return _failure(e)


def render_claims(project_dir: str) -> Dict:
    """Render all claims to 00_shared/claims_rendered.tex.

    This is called automatically before compilation when claims.json exists.
    Values are read from the scitex-clew store, never from the JSON file.
    The generated file defines the \\vclaim{id} LaTeX macro and all claim
    renderings for all styles.

    Parameters
    ----------
    project_dir : str
        Path to the scitex-writer project directory.

    Returns
    -------
    dict
        Success status and path to generated file.
    """
    try:
        project_path = resolve_project_path(project_dir)
        data = load_unless_no_store(project_path, _load_claims)
        if data is None:
            return render_without_store(project_path, CLAIMS_RENDERED)
        claims = data.get("claims", {})

        # Two claim IDs differing only in punctuation sanitise to the SAME macro
        # name, and \@namedef is \def -- the second definition silently replaces
        # the first, so both \vclaim calls render the LAST claim's value. That is
        # a wrong number in the manuscript, emitted by a renderer reporting
        # success. Refuse before writing rather than ship it.
        collisions = find_sanitize_collisions(claims.keys())
        if collisions:
            return {
                "success": False,
                "error": describe_sanitize_collisions(collisions),
            }

        lost = [note for i, claim in claims.items() for note in unprinted(i, claim)]
        output_path = project_path / CLAIMS_RENDERED
        WorkspaceFiles(project_path).write_text(
            CLAIMS_RENDERED,
            claims_rendered_tex(
                claims, f"scitex-clew claim store (export: {CLAIMS_FILE})"
            ),
        )

        return {
            "success": True,
            "rendered_path": str(output_path),
            "claims_count": len(claims),
            "store": "scitex-clew",
            "notices": [*data["notices"], *lost],
            "unprinted": lost,
        }
    except Exception as e:
        return _failure(e)


__all__ = ["CLAIMS_RENDERED", "check_claim_values", "render_claims"]

# EOF
