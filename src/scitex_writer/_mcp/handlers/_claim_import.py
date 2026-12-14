#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_claim_import.py

"""Which claims a fresh clew store may import from the derived ``claims.json``.

``_claim_store.sync`` imports claims recorded in ``00_shared/claims.json``
but absent from the store (a fresh clone, a new host, an emptied store). This
module decides which of them are safe to register:

* an id the clew scope already holds is HELD, never overwritten
  (:func:`importable`);
* a claim type the compile re-derives from the current sources every time
  (figure, table, citation, sentence) is NOT imported from a derived export
  (:func:`split_rederived`). The export holds the hashes of the LAST build;
  importing them recorded stale figure state that the figure registrar then
  saw as already present, so a changed figure stayed "suspect" even after it
  was re-registered.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from ._claim_locate import CLAIMS_FILE

#: writer claim types the compile re-registers from the current sources
#: (figure captions and images, table bodies, cited keys, ``\sclaim``).
REDERIVED_TYPES = frozenset({"figure", "table", "citation", "sentence"})


def importable(
    file_claims: Dict[str, Any],
    store: Dict[str, Dict[str, Any]],
    scope_rows: List[Any],
) -> Tuple[List[str], List[str]]:
    """Ids in ``claims.json`` safe to (re-)register, and notices for the rest.

    An import REGISTERS, and registering resets a claim to ``registered``. So
    only an id the clew SCOPE has never seen is imported. An id the scope
    holds but this manuscript does not list as active is HELD, never
    overwritten: it is retired (re-importing would revive it) or it belongs
    to another manuscript of the project (overwriting would steal it).
    """
    in_scope = {row.claim_id: row for row in scope_rows}
    missing: List[str] = []
    held: List[str] = []
    for cid in file_claims:
        if cid in store:
            continue
        row = in_scope.get(cid)
        if row is None:
            missing.append(cid)
        elif row.status == "superseded":
            held.append(
                f"claim {cid!r} is in {CLAIMS_FILE} but RETIRED in the clew "
                "store; not re-imported. Re-add it with writer_claim_add to "
                "revive it."
            )
        else:
            held.append(
                f"claim {cid!r} is in {CLAIMS_FILE} but the clew store holds it "
                f"for another location ({row.file_path}, status {row.status}); "
                "not imported, so that row keeps its status and path."
            )
    return missing, held


def split_rederived(
    missing: List[str], file_claims: Dict[str, Any], target: str
) -> Tuple[List[str], List[str]]:
    """Drop re-derived claim types from a derived-export import.

    Returns ``(still_missing, notices)``. Value and statistic claims are kept:
    the author's runs register them, and an import re-hashes their source now.
    """
    rederived = [
        cid
        for cid in missing
        if (file_claims[cid].get("type") or "value") in REDERIVED_TYPES
    ]
    if not rederived:
        return missing, []
    kept = [cid for cid in missing if cid not in rederived]
    notice = (
        f"NOT importing {len(rederived)} figure/table/citation/sentence "
        f"claim(s) from the derived {CLAIMS_FILE} into {target}: "
        f"{', '.join(rederived)}. The next compile re-registers them from the "
        "current sources, so stale hashes from the last build are never "
        "recorded."
    )
    return kept, [notice]


# EOF
