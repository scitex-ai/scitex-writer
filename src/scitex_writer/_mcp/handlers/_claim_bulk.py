#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_claim_bulk.py

"""Register many claims at once: one store sync, one manuscript scan, one export.

``add_claim`` per claim syncs the store before and after the write, scans the
manuscript for the claim's call site and makes clew refresh its export, so a
manuscript's claims registered one by one repeat that work per claim.
:func:`add_claims` does each of those once for the whole list, registers the
claims inside ``scitex_clew.claims_batch()`` (one clew export at the end) and
logs its progress.
"""

from __future__ import annotations

import time
from typing import Any, Dict, Iterable, List, Optional

from scitex_logging import getLogger

from ..utils import resolve_project_path
from ._claim_clew import _clew_store
from ._claim_format import CLAIM_TYPES, _render_claim
from ._claim_store import ClewUnavailableError, index_call_sites, register, sync
from ._claim_supports import normalize_supports

logger = getLogger(__name__)

#: Fields of one claim spec (the keyword arguments of ``add_claim``).
_SPEC_FIELDS = (
    "claim_id",
    "claim_type",
    "value",
    "context",
    "session_id",
    "output_file",
    "output_hash",
    "test",
    "source_keys",
    "tolerance",
    "tex_file",
    "line_number",
    "supports",
    # Internal: what registered the claim (``sclaim`` for a claim registered
    # from the manuscript), so its registrar can withdraw it when it is gone.
    "origin",
)


def _display(entry: Dict[str, Any]) -> str:
    return _render_claim(entry, "nature")


def _entry(spec: Dict[str, Any]) -> Dict[str, Any]:
    entry: Dict[str, Any] = {
        "type": spec["claim_type"],
        "value": spec["value"],
        "context": spec.get("context"),
        "session_id": spec.get("session_id"),
        "output_file": spec.get("output_file"),
        "output_hash": spec.get("output_hash"),
        "source_keys": spec.get("source_keys"),
        "tolerance": spec.get("tolerance"),
        "supports": normalize_supports(spec.get("supports")),
    }
    for key in ("test", "origin"):
        if spec.get(key):
            entry[key] = spec[key]
    return entry


def _spec_problem(spec: Any) -> Optional[str]:
    if not isinstance(spec, dict):
        return "each claim must be a dict of add_claim arguments"
    unknown = sorted(set(spec) - set(_SPEC_FIELDS))
    if unknown:
        return f"unknown field(s): {', '.join(unknown)}"
    missing = [k for k in ("claim_id", "claim_type", "value") if k not in spec]
    if missing:
        return f"missing field(s): {', '.join(missing)}"
    if spec["claim_type"] not in CLAIM_TYPES:
        return (
            f"Invalid claim_type '{spec['claim_type']}'. Must be one of: {CLAIM_TYPES}"
        )
    return None


class _Progress:
    """INFO line every ``every`` claims: count, rate and ETA."""

    def __init__(self, total: int, every: int):
        self.total, self.every = total, max(1, every)
        self.started = time.perf_counter()

    def step(self, done: int) -> None:
        if done % self.every and done != self.total:
            return
        if done < self.every:
            return
        elapsed = time.perf_counter() - self.started
        rate = done / elapsed if elapsed > 0 else 0.0
        eta = (self.total - done) / rate if rate > 0 else 0.0
        logger.info(
            "scitex-writer claims: registered %d/%d (%.1f/s, ETA %.0f s)",
            done,
            self.total,
            rate,
            eta,
        )


def add_claims(
    project_dir: str,
    claims: Iterable[Dict[str, Any]],
    progress_every: int = 100,
) -> Dict:
    """Register (or update) many claims in the scitex-clew store at once.

    Parameters
    ----------
    project_dir : str
        Path to the scitex-writer project directory.
    claims : iterable of dict
        One dict per claim with the arguments of ``add_claim``: ``claim_id``,
        ``claim_type`` and ``value`` (required), and optionally ``context``,
        ``session_id``, ``output_file``, ``output_hash``, ``test``,
        ``source_keys``, ``tolerance``, ``tex_file``, ``line_number``,
        ``supports``.
    progress_every : int
        Log an INFO progress line (count, rate, ETA) every this many claims.

    Returns
    -------
    dict
        ``success`` (every claim registered), ``registered`` (ids, in input
        order), ``failed`` (``[{claim_id, error}]``: refused claims, e.g. a
        value that disagrees with its source; the others are still
        registered), ``count`` and ``notices``.
    """
    try:
        specs = list(claims)
        failed: List[Dict[str, Any]] = []
        valid = []
        for spec in specs:
            problem = _spec_problem(spec)
            if problem:
                cid = spec.get("claim_id") if isinstance(spec, dict) else None
                failed.append({"claim_id": cid, "error": problem})
            else:
                valid.append(spec)

        project_path = resolve_project_path(project_dir).resolve()
        # Migrate any legacy claims.json BEFORE writing (as add_claim does).
        _, notices = sync(project_path, _display)
        sites = index_call_sites(project_path)
        registered: List[str] = []
        progress = _Progress(len(valid), progress_every)
        with _clew_store() as clew, clew.claims_batch():
            for done, spec in enumerate(valid, start=1):
                try:
                    entry = _entry(spec)
                    notices += register(
                        project_path,
                        spec["claim_id"],
                        entry,
                        _display(entry),
                        tex_file=spec.get("tex_file"),
                        line_number=spec.get("line_number"),
                        call_sites=sites,
                    )
                except (ValueError, TypeError) as exc:
                    failed.append({"claim_id": spec["claim_id"], "error": str(exc)})
                else:
                    registered.append(spec["claim_id"])
                progress.step(done)
        stored, more = sync(project_path, _display)
        unreadable = [cid for cid in registered if cid not in stored]
        if unreadable:
            raise ClewUnavailableError(
                f"clew accepted {len(unreadable)} claim(s) that are not readable "
                f"back from the store ({', '.join(unreadable[:5])}); refusing "
                "to report success."
            )
        return {
            "success": not failed,
            "store": "scitex-clew",
            "registered": registered,
            "failed": failed,
            "count": len(registered),
            "notices": notices + more,
        }
    except Exception as exc:  # incl. ClewUnavailableError -> success False, loud
        out = {"success": False, "error": str(exc)}
        if isinstance(exc, ClewUnavailableError):
            out["error_kind"] = "clew_unavailable"
        return out


__all__ = ["add_claims"]

# EOF
