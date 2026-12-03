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
* a LEGACY (writer-authored) ``claims.json`` is migrated into the store on
  first read — loudly — and replaced by the derived export (the original is
  kept as ``claims.json.pre-clew``);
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

import hashlib
import json
import re
import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from scitex_logging import getLogger

from ._claim_clew import (  # noqa: F401  (ClewUnavailableError re-exported)
    ClewUnavailableError,
    _clew_root,
    _clew_store,
    claims_store_description,
)
from ._claim_fields import (
    ENVELOPE_SCHEMA,
    METADATA_SCHEMA,
    clew_fields,
    decode_envelope,
    writer_payload,
)
from ._claim_paths import portable_output_file, resolve_output_file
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

CLAIMS_FILE = "00_shared/claims.json"
LEGACY_BACKUP = "00_shared/claims.json.pre-clew"
EXPORT_VERSION = "2.0"
DERIVED_MARKER = "scitex-clew"
EXPORT_NOTE = (
    "DERIVED EXPORT of the scitex-clew claim store - do not edit. Register "
    "claims with scitex_writer.claim.add / writer_claim_add; the store is the "
    "single source of truth."
)
#: Where \vclaim call sites are searched for a claim's manuscript location.
_TEX_DIRS = (
    "01_manuscript/contents",
    "02_supplementary/contents",
    "03_revision/contents",
)
#: writer claim_type -> clew claim_type (clew has no "citation").
_CLEW_TYPE = {"citation": "text"}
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
)
_NO_LIMIT = 10**9
_TEX_COMMENT = re.compile(r"(?<!\\)%.*")


# ---------------------------------------------------------------------------
# Location of the claim in the manuscript
# ---------------------------------------------------------------------------


def locate_in_tex(project_path: Path, claim_id: str) -> Tuple[Path, Optional[int]]:
    r"""First ``\vclaim[..]{claim_id}`` call site, else the export file itself.

    A claim may be registered before it is cited; it then anchors at
    ``00_shared/claims.json`` with no line until it is re-registered.
    """
    pattern = re.compile(r"\\vclaim(?:\[[^\]]*\])?\{" + re.escape(claim_id) + r"\}")
    for rel in _TEX_DIRS:
        base = project_path / rel
        if not base.is_dir():
            continue
        for tex in sorted(base.rglob("*.tex")):
            try:
                lines = tex.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for lineno, line in enumerate(lines, start=1):
                if pattern.search(_TEX_COMMENT.sub("", line)):
                    return tex, lineno
    return project_path / CLAIMS_FILE, None


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _hash_mismatch(given: str, path: Path) -> Optional[str]:
    if not path.is_file():
        return None
    want = given.lower().removeprefix("sha256:").strip()
    have = _sha256(path)
    if have == want or (len(want) >= 16 and have.startswith(want)):
        return None
    return (
        f"output_hash {given!r} does not match the current SHA-256 of "
        f"{path} ({have}). The value was computed from a different version of "
        "the file; re-run the pipeline or re-read the value before registering."
    )


def register(
    project_path: Path,
    claim_id: str,
    entry: Dict[str, Any],
    display: str,
    *,
    tex_file: Optional[str] = None,
    line_number: Optional[int] = None,
    strict_hash: bool = True,
) -> List[str]:
    """Register (or overwrite) one writer claim in clew. Returns warnings.

    Raises ValueError for a claim that contradicts its own provenance (hash or
    located value), ClewUnavailableError when clew/the store is unavailable.
    """
    entry = dict(entry)
    entry["source_keys"] = normalize_source_keys(entry.get("source_keys"))
    entry["tolerance"] = normalize_tolerance(entry.get("tolerance"))
    notices: List[str] = []

    source_abs = resolve_output_file(project_path, entry.get("output_file"))
    if entry.get("output_hash") and source_abs is not None:
        problem = _hash_mismatch(entry["output_hash"], source_abs)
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
        tex_path, found_line = locate_in_tex(project_path, claim_id)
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


def _manuscript_rows(project_path: Path) -> Tuple[Path, List[ScopedRow]]:
    """This manuscript's writer claim rows (active and retired), with roots."""
    root, rows = _scope_rows(project_path)
    writer_rows = [r for r in rows if writer_payload(r) is not None]
    return root, owned_rows(writer_rows, root, manuscript_rel(project_path, root))


def adopt_moved_checkouts(project_path: Path) -> List[str]:
    """Point claims recorded in a checkout that no longer exists at this one.

    The idempotent migration for rows stored with absolute paths: a moved
    checkout's rows are relocated by ``clew.relocate_claims`` (clew >= 0.41),
    which rewrites the paths and KEEPS the status. Rows of another live
    checkout (the main tree, seen from a linked worktree) are left alone.
    Returns notices.
    """
    root, owned = _manuscript_rows(project_path.resolve())
    notices: List[str] = []
    for old in moved_checkouts(owned, root):
        with _clew_store() as clew:
            changed = clew.relocate_claims(old, root, project_root=str(root))
        notices.append(
            f"RELOCATED {len(changed)} claim(s) recorded under {old}, which no "
            f"longer exists, to {root}. Verification status is kept."
        )
    return notices


def load_store_claims(project_path: Path) -> Dict[str, Dict[str, Any]]:
    """Every active writer claim of this manuscript, straight from the clew store.

    Looked up by clew project scope + repo-relative manuscript directory (see
    :mod:`._claim_scope`), never by absolute path. Paths recorded in another
    checkout of the same repository are rebased onto this one, so an entry
    (and the derived export) is the same whichever checkout reads it.
    """
    project_path = project_path.resolve()
    root, owned = _manuscript_rows(project_path)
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
                project_path, scoped.rebased(row.source_file, root)
            ),
            "output_hash": row.source_hash,
            "file_path": portable_output_file(
                project_path, scoped.rebased(row.file_path, root)
            ),
            "line_number": row.line_number,
            "status": row.status,
        }
        for key in ("test", "source_keys", "tolerance"):
            if payload.get(key):
                entry[key] = payload[key]
        claims[row.claim_id] = entry
    return dict(sorted(claims.items()))


def _importable(
    project_path: Path,
    file_claims: Dict[str, Any],
    store: Dict[str, Dict[str, Any]],
) -> Tuple[List[str], List[str]]:
    """Ids in ``claims.json`` safe to (re-)register, and notices for the rest.

    An import REGISTERS, and registering resets a claim to ``registered``. So
    only an id the clew SCOPE has never seen is imported. An id the scope
    holds but this manuscript does not list as active is HELD, never
    overwritten: it is retired (re-importing would revive it) or it belongs
    to another manuscript of the project (overwriting would steal it).
    """
    _, rows = _scope_rows(project_path)
    in_scope = {row.claim_id: row for row in rows}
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


def _comparable(entry: Dict[str, Any]) -> Dict[str, Any]:
    return {k: (entry.get(k) or None) for k in _COMPARED}


def write_export(project_path: Path, claims: Dict[str, Dict[str, Any]]) -> Path:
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
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return path


def sync(
    project_path: Path, render: Any
) -> Tuple[Dict[str, Dict[str, Any]], List[str]]:
    """Load claims from clew, migrating/importing any claims.json content first.

    ``render`` renders a claim entry to its display string (the envelope's
    ``display``) — passed in to keep this module free of the format layer.

    Returns ``(claims, notices)``. Every notice is ALSO logged at WARNING:
    a migration that only shows up in a return value nobody prints is silent.
    """
    project_path = project_path.resolve()
    notices: List[str] = adopt_moved_checkouts(project_path)
    store = load_store_claims(project_path)
    path = project_path / CLAIMS_FILE
    target = claims_store_description()

    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise ValueError(f"{path} is not valid JSON: {exc}") from exc
        derived = data.get("_derived_from") == DERIVED_MARKER
        file_claims = data.get("claims", {}) or {}
        missing, held = _importable(project_path, file_claims, store)
        notices.extend(held)

        # A legacy file with no claims (the project template ships one) has
        # nothing to migrate: it just becomes the derived export, silently.
        if not derived and file_claims:
            backup = project_path / LEGACY_BACKUP
            if not backup.exists():
                backup.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
            notices.append(
                f"MIGRATING legacy writer-owned {CLAIMS_FILE} into the "
                f"scitex-clew store {target} ({len(missing)} of {len(file_claims)} "
                f"claim(s) newly registered: {', '.join(missing) or '-'}). The "
                f"original is kept at {LEGACY_BACKUP}; {CLAIMS_FILE} becomes a "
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

    if store or path.exists():
        write_export(project_path, store)
    for notice in notices:
        logger.warning("scitex-writer claims: %s", notice)
    return store, notices


__all__ = [
    "CLAIMS_FILE",
    "ClewUnavailableError",
    "ENVELOPE_SCHEMA",
    "METADATA_SCHEMA",
    "clew_fields",
    "decode_envelope",
    "load_store_claims",
    "locate_in_tex",
    "register",
    "retire",
    "sync",
    "write_export",
    "writer_payload",
]

# EOF
