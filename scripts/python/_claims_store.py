#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — imported by writer's own pre-compile checks.
# File: scripts/python/_claims_store.py
"""Which claim store this engine run may use — set by the compile, per call.

scitex-writer's compile hands its engine subprocess the claim store of THAT
compile through the subprocess's own environment (``_claim_clew.
claims_store_engine_env``):

* a host's project store arrives as clew's own selectors (``SCITEX_STORE_DSN``
  and ``SCITEX_CLEW_PROJECT``), so every clew call here, including the
  ``clew`` CLI, opens it with no extra code;
* a host WITHOUT a store for the project removes those selectors and sets
  ``SCITEX_WRITER_CLAIMS_STORE=unavailable``. The compile rendered no claim
  values (each ``\vclaim`` prints ``[claim:<id>]``) and still builds the PDF,
  so a check that sees this state reports it instead of opening a store, which
  would mean the server's own store or nothing at all.
"""

from __future__ import annotations

import os

STATE_ENV = "SCITEX_WRITER_CLAIMS_STORE"

#: The no-store fact, for a check's report line.
NO_STORE_LINE = (
    "no claim store is configured for this project on this host: claim values are not "
    "shown (each \\vclaim prints [claim:<id>]) and there is nothing to verify"
)

#: What fixes it, for a check's detail line.
NO_STORE_FIX = (
    "fix: ask the server administrator to enable the claim store for this "
    "project before registering claims"
)


def claims_store_unavailable() -> bool:
    """True when the compile said this host has no store for the project."""
    return os.environ.get(STATE_ENV, "").strip().lower() == "unavailable"


# EOF
