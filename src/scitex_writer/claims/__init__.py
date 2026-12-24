#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/claims/__init__.py

"""The claims of a workspace as a whole: read, add and render them.

The port a host program (the SciTeX Hub) uses, so that it imports no private
module. To work with one claim at a time see :mod:`scitex_writer.claim`.

Usage::

    from scitex_writer.claims import add_claims, load_claims, render_claims

    add_claims("./my-paper", [
        {"claim_id": "n", "claim_type": "value", "value": {"value": 36}},
    ])
    load_claims("./my-paper")["n"]["value"]   # {"value": 36}
    render_claims("./my-paper")               # writes 00_shared/claims_rendered.tex
"""

from __future__ import annotations

from pathlib import Path as _Path
from typing import Any as _Any
from typing import Union as _Union

from .._mcp.handlers._claim import render_claims as _render_claims
from .._mcp.handlers._claim_bulk import add_claims as _add_claims
from .._mcp.handlers._claim_store import load_store_claims as _load_store_claims

_PathLike = _Union[str, _Path]


def load_claims(workspace: _PathLike) -> dict[str, dict[str, _Any]]:
    """Every active claim of ``workspace``, by claim id, from the claim store.

    Raises what the store raises when it cannot be reached: no claims and no
    store are two different answers.
    """
    return _load_store_claims(_Path(workspace))


def add_claims(workspace: _PathLike, claims: list[dict]) -> dict:
    """Add ``claims`` to ``workspace``, or update them; one store sync for all.

    Each is a dict with the arguments of :func:`scitex_writer.claim.add`
    (``claim_id``, ``claim_type``, ``value``, ...). The answer says
    ``success`` and what became of each claim, as
    :func:`scitex_writer.claim.add_many` does.
    """
    return _add_claims(str(workspace), claims)


def render_claims(workspace: _PathLike) -> dict:
    """Write ``00_shared/claims_rendered.tex`` of ``workspace`` from the store."""
    return _render_claims(str(workspace))


__all__ = ["add_claims", "load_claims", "render_claims"]

# EOF
