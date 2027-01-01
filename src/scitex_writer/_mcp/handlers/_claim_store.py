#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_claim_store.py

"""The ONE claim store: scitex-clew. Writer keeps no independent copy.

Before this module, ``writer_claim_add`` wrote ``00_shared/claims.json`` by
itself and never told clew; clew's claims were a SEPARATE ledger that writer
only read back for colouring. A manuscript therefore had two claim stores that
could disagree, and a ``\\vclaim`` value could not be traced back through the
clew DAG at all. Now:

* every writer claim is registered with ``scitex_clew.add_claim`` — the clew
  store is the source of truth (value, provenance pointers, location);
* ``00_shared/claims.json`` is a DERIVED EXPORT regenerated from the store
  after every mutation (marked ``"_derived_from": "scitex-clew"``) so the
  compile scripts and fresh clones can still read it;
* ``scitex-writer claims migrate`` imports a writer-authored legacy
  ``claims.json`` into the store and keeps the original as
  ``claims.json.pre-clew``. Where a HOST hands over the project's store, the
  import happens on first read: a person in the browser cannot run a command,
  and one on their own computer would not reach that store;
* clew not importable / store unreachable -> :class:`ClewUnavailableError`.
  There is NO fallback to the local JSON: a fallback is exactly the second
  store this module exists to remove.

Writer's fields use clew's NATIVE claim columns (scitex-clew >= 0.34):
``claim_value`` is only the LaTeX-ready display string; the structured value,
``source_keys`` and ``tolerance`` go to clew's ``value`` / ``source_keys`` /
``tolerance`` (so ``clew verify`` itself re-reads each located value and
reports ``VALUE_MISMATCH``); the writer-only rest (writer type, context, test)
rides in clew's ``metadata`` under the schema ``scitex-writer-claim/2``.
Rows registered before that, with every field packed into ``claim_value`` as a
``scitex-writer-claim/1`` JSON envelope, are still READ. They are not rewritten
automatically: re-registering would re-hash the source NOW and so hide a
source that drifted since the claim was made.

Every clew call names the project explicitly (``project_root=``); nothing
depends on, or changes, the process working directory.
"""

from __future__ import annotations

import json
import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from scitex_logging import getLogger
from scitex_sdk.file_versions import NO_FILE, FileChanged, file_version

from ..._utils._workspace_files import WorkspaceFiles
from ._claim_clew import (  # noqa: F401  (ClewUnavailableError re-exported)
    ClewUnavailableError,
    _clew_root,
    _clew_store,
    claims_store_description,
    host_gave_store,
)
from ._claim_fields import (
    ENVELOPE_SCHEMA,
    METADATA_SCHEMA,
    clew_fields,
    decode_envelope,
    writer_payload,
)
from ._claim_import import importable, split_rederived
from ._claim_locate import CLAIMS_FILE, hash_mismatch, index_call_sites, locate_in_tex
from ._claim_paths import (
    portable_output_file,
    resolve_output_file,
    resolved_claim_roots,
)
from ._claim_scope import (
    MANUSCRIPT_KEY,
    ScopedRow,
    manuscript_rel,
    moved_checkouts,
    owned_rows,
)
from ._claim_source import (
    check_claim_against_source,
    normalize_source_keys,
    normalize_tolerance,
)

logger = getLogger(__name__)

LEGACY_BACKUP = "00_shared/claims.json.pre-clew"
EXPORT_VERSION = "2.0"
DERIVED_MARKER = "scitex-clew"
EXPORT_NOTE = (
    "DERIVED EXPORT of the scitex-clew claim store - do not edit. Register "
    "claims with scitex_writer.claim.add / writer_claim_add; the store is the "
    "single source of truth."
)
#: writer claim_type -> clew claim_type (no "citation" there; a sentence is
#: the "text" claim, listed under "Sentences" in the Live Paper).
_CLEW_TYPE = {"citation": "text", "sentence": "text"}
#: fields that define a claim's identity for conflict detection
_COMPARED = (
    "type",
    "value",
    "context",
    "test",
    "session_id",
    "output_file",
    "source_keys",
    "tolerance",
    "supports",
)
_NO_LIMIT = 10**9


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


def register(
    project_path: Path,
    claim_id: str,
    entry: Dict[str, Any],
    display: str,
    *,
    tex_file: Optional[str] = None,
    line_number: Optional[int] = None,
    strict_hash: bool = True,
    call_sites: Optional[Dict[str, Tuple[Path, int]]] = None,
) -> List[str]:
    """Register (or overwrite) one writer claim in clew. Returns warnings.

    ``call_sites`` (:func:`index_call_sites`) locates the claim in the
    manuscript without re-reading it, when many claims are registered.

    Raises ValueError for a claim that contradicts its own provenance (hash or
    located value), ClewUnavailableError when clew/the store is unavailable.
    """
    entry = dict(entry)
    entry["source_keys"] = normalize_source_keys(entry.get("source_keys"))
    entry["tolerance"] = normalize_tolerance(entry.get("tolerance"))
    notices: List[str] = []

    source_abs = resolve_output_file(project_path, entry.get("output_file"))
    if entry.get("output_hash") and source_abs is not None:
        problem = hash_mismatch(entry["output_hash"], source_abs)
        if problem and strict_hash:
            raise ValueError(problem)
        if problem:
            notices.append(f"{claim_id}: {problem}")

    if entry["source_keys"]:
        failed = [
            r
            for r in check_claim_against_source(
                entry["value"],
                str(source_abs) if source_abs else None,
                entry["source_keys"],
                entry["tolerance"],
            )
            if not r["ok"]
        ]
        if failed:
            raise ValueError(
                f"claim {claim_id!r} disagrees with its source: "
                + "; ".join(f"{r['field']}: {r['detail']}" for r in failed)
            )

    if tex_file:
        tex_path = Path(tex_file)
        tex_path = tex_path if tex_path.is_absolute() else project_path / tex_path
    else:
        if call_sites is None:
            tex_path, found_line = locate_in_tex(project_path, claim_id)
        else:
            tex_path, found_line = call_sites.get(
                claim_id, (project_path / CLAIMS_FILE, None)
            )
        line_number = line_number if line_number is not None else found_line

    with _clew_store() as clew, warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        root = Path(_clew_root(clew, project_path))
        fields = clew_fields(entry, display)
        # The lookup key that survives a move or another checkout: the
        # manuscript directory relative to the clew project (see _claim_scope).
        fields["metadata"][MANUSCRIPT_KEY] = manuscript_rel(project_path, root)
        clew.add_claim(
            file_path=str(tex_path),
            claim_type=_CLEW_TYPE.get(entry["type"], entry["type"]),
            line_number=line_number,
            source_file=str(source_abs) if source_abs else None,
            source_session=entry.get("session_id"),
            claim_id=claim_id,
            project_root=str(root),
            **fields,
        )
    notices.extend(f"{claim_id}: {warning.message}" for warning in w)
    return notices


def retire(project_path: Path, claim_id: str) -> bool:
    """Soft-retire (clew ``supersede_claim``): kept for audit, out of every view.

    Unlike ``remove_claim`` (which hides the row), the retired claim stays in
    clew's audit trail (``list_claims(include_superseded=True)``).
    Registering the same id again makes it active again.
    """
    with _clew_store() as clew:
        return bool(
            clew.supersede_claim(claim_id, project_root=_clew_root(clew, project_path))
        )


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------


def _scope_rows(project_path: Path) -> Tuple[Path, List[Any]]:
    """Every claim row of this project's clew SCOPE, retired ones included.

    Not filtered by path: a checkout at another path (a linked worktree, a
    moved directory) shares the scope but not the absolute prefix.
    """
    with _clew_store() as clew:
        root = Path(_clew_root(clew, project_path)).resolve()
        rows = clew.list_claims(
            limit=_NO_LIMIT, include_superseded=True, project_root=str(root)
        )
    return root, rows


#: ``(scope root, every claim row of the scope)`` as :func:`_scope_rows` returns.
Scope = Tuple[Path, List[Any]]


def _manuscript_rows(
    project_path: Path, scope: Optional[Scope] = None
) -> Tuple[Path, List[ScopedRow]]:
    """This manuscript's writer claim rows (active and retired), with roots.

    ``scope`` reuses rows already read from the store (see :func:`sync`).
    """
    root, rows = scope if scope is not None else _scope_rows(project_path)
    writer_rows = [r for r in rows if writer_payload(r) is not None]
    return root, owned_rows(writer_rows, root, manuscript_rel(project_path, root))


def adopt_moved_checkouts(
    project_path: Path, scope: Optional[Scope] = None
) -> List[str]:
    """Point claims recorded in a checkout that no longer exists at this one.

    The idempotent migration for rows stored with absolute paths: a moved
    checkout's rows are relocated by ``clew.relocate_claims`` (clew >= 0.41),
    which rewrites the paths and KEEPS the status. Rows of another live
    checkout (the main tree, seen from a linked worktree) are left alone.
    Returns notices.
    """
    root, owned = _manuscript_rows(project_path.resolve(), scope)
    notices: List[str] = []
    for old in moved_checkouts(owned, root):
        with _clew_store() as clew:
            changed = clew.relocate_claims(old, root, project_root=str(root))
        notices.append(
            f"RELOCATED {len(changed)} claim(s) recorded under {old}, which no "
            f"longer exists, to {root}. Verification status is kept."
        )
    return notices


def load_store_claims(
    project_path: Path, scope: Optional[Scope] = None
) -> Dict[str, Dict[str, Any]]:
    """Every active writer claim of this manuscript, straight from the clew store.

    Looked up by clew project scope + repo-relative manuscript directory (see
    :mod:`._claim_scope`), never by absolute path. Paths recorded in another
    checkout of the same repository are rebased onto this one, so an entry
    (and the derived export) is the same whichever checkout reads it.
    """
    project_path = project_path.resolve()
    root, owned = _manuscript_rows(project_path, scope)
    roots = resolved_claim_roots(project_path)
    claims: Dict[str, Dict[str, Any]] = {}
    for scoped in owned:
        row = scoped.row
        if row.status == "superseded":
            continue
        payload = writer_payload(row)
        entry: Dict[str, Any] = {
            "type": payload.get("type"),
            "value": payload.get("value"),
            "context": payload.get("context"),
            "session_id": row.source_session,
            "output_file": portable_output_file(
                project_path, scoped.rebased(row.source_file, root), roots
            ),
            "output_hash": row.source_hash,
            "file_path": portable_output_file(
                project_path, scoped.rebased(row.file_path, root), roots
            ),
            "line_number": row.line_number,
            "status": row.status,
        }
        for key in ("test", "source_keys", "tolerance", "supports", "origin"):
            if payload.get(key):
                entry[key] = payload[key]
        claims[row.claim_id] = entry
    return dict(sorted(claims.items()))


def _comparable(entry: Dict[str, Any]) -> Dict[str, Any]:
    return {k: (entry.get(k) or None) for k in _COMPARED}


def write_export(
    project_path: Path,
    claims: Dict[str, Dict[str, Any]],
    *,
    expected: Optional[str] = None,
) -> Path:
    """Regenerate the derived ``00_shared/claims.json`` (only if it changed)."""
    path = project_path / CLAIMS_FILE
    body = {
        "version": EXPORT_VERSION,
        "_derived_from": DERIVED_MARKER,
        "_note": EXPORT_NOTE,
        # Definitions only: the volatile verification STATUS stays in the
        # store, so a committed export does not churn on every `clew verify`.
        "claims": {
            cid: {k: v for k, v in entry.items() if k != "status"}
            for cid, entry in claims.items()
        },
    }
    text = json.dumps(body, indent=2, ensure_ascii=False, sort_keys=False) + "\n"
    files = WorkspaceFiles(project_path)
    try:
        written = files.read_text(CLAIMS_FILE)
    except FileNotFoundError:
        written = None
    if written != text:
        if expected is None:
            files.write_text(CLAIMS_FILE, text)
        else:
            files.save(CLAIMS_FILE, text.encode("utf-8"), expected=expected)
    return path


class LegacyClaimsError(ValueError):
    """``claims.json`` is an old one with claims; only its author moves it."""


def _keep_original(files: WorkspaceFiles, original: bytes) -> str:
    """Put the original beside ``claims.json``, replacing nothing; its name.

    Where a different original lies under the name, the next free one is taken.
    """
    name, number = LEGACY_BACKUP, 1
    while True:
        try:
            files.save(name, original, expected=NO_FILE)
            return name
        except FileChanged:
            if files.read_bytes(name) == original:
                return name
        number += 1
        name = f"{LEGACY_BACKUP}.{number}"


def sync(
    project_path: Path, render: Any, *, migrate_legacy: bool = False
) -> Tuple[Dict[str, Dict[str, Any]], List[str]]:
    """Load claims from Clew and reconcile its derived export.

    Set ``migrate_legacy`` only from the explicit legacy migration command; a
    host's store (:func:`host_gave_store`) takes legacy claims in by itself.

    ``render`` renders a claim entry to its display string (the envelope's
    ``display``) — passed in to keep this module free of the format layer.

    Returns ``(claims, notices)``. Every notice is ALSO logged at WARNING:
    a migration that only shows up in a return value nobody prints is silent.
    """
    project_path = project_path.resolve()
    files = WorkspaceFiles(project_path)
    try:
        written = files.read_bytes(CLAIMS_FILE)
    except FileNotFoundError:
        written = None
    data = {}
    if written is not None:
        try:
            data = json.loads(written)
        except ValueError as exc:
            raise ValueError(
                f"{project_path / CLAIMS_FILE} is not valid JSON: {exc}"
            ) from exc
    if not isinstance(data, dict):
        raise ValueError(f"{project_path / CLAIMS_FILE} holds no claims file")
    derived = data.get("_derived_from") == DERIVED_MARKER
    file_claims = data.get("claims", {}) or {}
    if not isinstance(file_claims, dict):
        raise ValueError(f"The claims in {project_path / CLAIMS_FILE} have no names")
    empty_template = data in ({}, {"claims": {}}, {"version": "1.0", "claims": {}})
    legacy = bool(file_claims) and not derived
    by_host = host_gave_store()
    if legacy and not (migrate_legacy or by_host):
        raise LegacyClaimsError(
            f"{CLAIMS_FILE} contains legacy claims. Run "
            f'scitex-writer claims migrate -p "{project_path}" to import them into Clew.'
        )
    if migrate_legacy and not legacy:
        return {}, ["No legacy claims to migrate."]

    if legacy and not by_host and files.exists(LEGACY_BACKUP):
        # Somebody at a terminal can sort this out; nobody in a browser can.
        if files.read_bytes(LEGACY_BACKUP) != written:
            raise ValueError(
                f"{LEGACY_BACKUP} contains a different original. Keep it under a "
                "different name before migrating this version."
            )
    target = claims_store_description()
    if legacy:
        logger.warning(
            "scitex-writer claims: migrating %s into %s", CLAIMS_FILE, target
        )

    # Re-read the scope only when a reconciliation step changes it.
    scope = _scope_rows(project_path)
    notices: List[str] = adopt_moved_checkouts(project_path, scope)
    if notices:
        scope = _scope_rows(project_path)
    store = load_store_claims(project_path, scope)
    if written is not None:
        missing, held = importable(file_claims, store, scope[1])
        notices.extend(held)
        if derived:
            missing, skipped = split_rederived(missing, file_claims, target)
            notices.extend(skipped)

        if legacy:
            kept = _keep_original(files, written)
            notices.append(
                f"MIGRATING legacy writer-owned {CLAIMS_FILE} into the "
                f"scitex-clew store {target} ({len(missing)} of {len(file_claims)} "
                f"claim(s) newly registered: {', '.join(missing) or '-'}). The "
                f"original is kept at {kept}; {CLAIMS_FILE} becomes a "
                "derived export of the store."
            )
        if missing:
            if derived:
                notices.append(
                    f"IMPORTING {len(missing)} claim(s) recorded in the derived "
                    f"{CLAIMS_FILE} but absent from the clew store {target} (fresh clone "
                    f"or new host?): {', '.join(missing)}. Their source hashes are "
                    "taken NOW, not at original registration."
                )
            logger.info(
                "scitex-writer claims: registering %d claim(s) into %s",
                len(missing),
                target,
            )
            for cid in missing:
                entry = dict(file_claims[cid])
                entry.setdefault("type", "value")
                try:
                    notices.extend(
                        register(
                            project_path,
                            cid,
                            entry,
                            render(entry),
                            line_number=entry.get("line_number"),
                            strict_hash=False,
                        )
                    )
                except ValueError as exc:
                    # The file's value no longer matches its source (the data
                    # was regenerated after the export was written). Importing
                    # it would record a claim known to be false, and raising
                    # aborted the whole sync, so the author could not even
                    # register the new value. Hold this one claim instead.
                    notices.append(
                        f"claim {cid!r} is in {CLAIMS_FILE} but NOT imported: "
                        f"{exc} Register its current value with "
                        "writer_claim_add."
                    )
            store = load_store_claims(project_path)

        for cid, file_entry in file_claims.items():
            if cid in missing or cid not in store:
                continue
            if _comparable(file_entry) != _comparable(store[cid]):
                notices.append(
                    f"{CLAIMS_FILE} disagrees with the clew store for claim "
                    f"{cid!r}; the STORE wins and the file is regenerated. "
                    "Edit claims through writer_claim_add, not the file."
                )

    if store or derived or legacy:
        if written is not None and not (derived or legacy or empty_template):
            # No claims in it, but something else somebody wrote there.
            _keep_original(files, written)
        expected = NO_FILE if written is None else file_version(written)
        write_export(project_path, store, expected=expected)
    for notice in notices:
        logger.warning("scitex-writer claims: %s", notice)
    return store, notices


__all__ = [
    "CLAIMS_FILE",
    "ClewUnavailableError",
    "ENVELOPE_SCHEMA",
    "LegacyClaimsError",
    "METADATA_SCHEMA",
    "clew_fields",
    "decode_envelope",
    "index_call_sites",
    "load_store_claims",
    "locate_in_tex",
    "register",
    "retire",
    "sync",
    "write_export",
    "writer_payload",
]

# EOF
