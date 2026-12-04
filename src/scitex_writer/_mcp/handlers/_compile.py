#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_compile.py

"""Compilation handlers: manuscript, supplementary, revision."""

import hashlib
import json

from ...workspace_layout import resolve_workspace
from ..utils import resolve_project_path, run_compile_script

#: Set in the ENGINE SUBPROCESS's environment (never this process's) to the
#: sha256 of the claims_rendered.tex this process just rendered from the host's
#: claim store. The shell pipeline's own render step (render_claims.py) skips
#: re-rendering only while the file still has exactly that hash: it could not
#: reach the host's store, and the file it would skip is provably fresh.
CLAIMS_PRERENDERED_ENV = "SCITEX_WRITER_CLAIMS_PRERENDERED_SHA256"


def _prepare(project_path, doc_type: str, claims_store=None) -> dict:
    """Run the two fail-loud pre-compile steps, recording a REFUSAL if one raises.

    Both steps raise before the engine starts, so a raise here is a refusal
    (the manuscript was never judged), not a compile failure. The exception
    is re-raised unchanged -- the record is added, the behaviour is not --
    tagged with the recorded reason (``REFUSAL_REASON_ATTR``) so a caller can
    tell the user WHY without parsing the message or recording it twice.

    Returns the extra environment for the engine subprocess (see
    :data:`CLAIMS_PRERENDERED_ENV`); empty unless a host ``claims_store`` was
    given.
    """
    from ..._compile._diagnostics import REFUSAL_REASON_ATTR
    from ..._compile._event_log import EVENT_REFUSAL, record_event

    try:
        engine_env = _auto_render_claims(project_path, claims_store)
    except Exception as exc:
        record_event(
            project_path,
            EVENT_REFUSAL,
            reason="claims-render-failed",
            doc_type=doc_type,
            entry_point="mcp",
            detail=f"{type(exc).__name__}: {exc}",
        )
        setattr(exc, REFUSAL_REASON_ATTR, "claims-render-failed")
        raise
    try:
        _inject_version_stamp(project_path)
    except Exception as exc:
        record_event(
            project_path,
            EVENT_REFUSAL,
            reason="version-stamp-failed",
            doc_type=doc_type,
            entry_point="mcp",
            detail=f"{type(exc).__name__}: {exc}",
        )
        setattr(exc, REFUSAL_REASON_ATTR, "version-stamp-failed")
        raise
    return engine_env


def _no_claims_store(exc) -> dict:
    """The compile result when the host has no claim store (nothing was built)."""
    return {
        "success": False,
        "reason": "claims-render-failed",
        "error": str(exc),
        "error_kind": "claims_store_unavailable",
    }


def _auto_render_claims(project_path, claims_store=None) -> dict:
    """Regenerate claims_rendered.tex from claims.json (\\vclaim SSoT), fail loud.

    claims.json is the source of truth for \\vclaim values; a stale
    claims_rendered.tex would ship outdated values into the PDF. If claims.json
    is absent there is nothing to render. If rendering fails, raise rather than
    compile with a stale file — a render failure when claims.json is present is
    always a defect (malformed JSON / broken claim definition).

    ``claims_store`` (a :class:`~._claim_clew.ClaimsStore` from a host) renders
    from that store instead of the environment's, inside this thread's context.
    :meth:`ClaimsStore.none` with registered claims raises
    :class:`~._claim_clew.ClaimsStoreUnavailableError` before anything is
    written; with none registered, an empty claim set is rendered.

    Returns the extra engine-subprocess environment (empty without
    ``claims_store``): the store selectors of
    :func:`~._claim_clew.claims_store_engine_env` and the hash of the file
    just rendered, under :data:`CLAIMS_PRERENDERED_ENV`.
    """
    from ._claim_clew import active_claims_store, claims_store_engine_env

    if claims_store is None:
        # A host that cannot pass the parameter (an MCP tool, a project_dir-
        # only API) sets it for the block: claims_store_scope().
        claims_store = active_claims_store()
    # The engine subprocess (compile.sh and its python steps, the clew CLI)
    # gets the SAME store through its own environment, even when there is
    # nothing to render here: the provenance checks still open clew.
    engine_env = claims_store_engine_env(claims_store)
    claims_json = project_path / "00_shared" / "claims.json"
    if not claims_json.exists():
        return engine_env
    from ._claim import CLAIMS_RENDERED, render_claims
    from ._claim_clew import ClaimsStoreUnavailableError, claims_store_scope

    if claims_store is not None and not claims_store.available:
        if _registered_claim_count(claims_json):
            raise ClaimsStoreUnavailableError()
        result = _render_empty_claims(project_path, CLAIMS_RENDERED)
    else:
        with claims_store_scope(claims_store):
            result = render_claims(str(project_path))
    if not result.get("success"):
        raise RuntimeError(
            f"Failed to render claims_rendered.tex from {claims_json}: "
            f"{result.get('error', 'unknown error')}. Fix claims.json or the "
            f"claim definitions; compiling now would ship a stale "
            f"claims_rendered.tex."
        )
    if claims_store is None:
        return engine_env
    rendered = project_path / CLAIMS_RENDERED
    digest = hashlib.sha256(rendered.read_bytes()).hexdigest()
    return {**engine_env, CLAIMS_PRERENDERED_ENV: digest}


def _registered_claim_count(claims_json) -> int:
    """How many claims claims.json lists; unreadable counts as registered.

    The project template ships a claims.json with no claims, which must not
    block a compile on a host without a claim store. A file that cannot be
    parsed may hold claims, so it fails closed.
    """
    try:
        data = json.loads(claims_json.read_text(encoding="utf-8"))
        return len(data.get("claims") or {})
    except (OSError, ValueError, AttributeError):
        return 1


def _render_empty_claims(project_path, relative: str) -> dict:
    """claims_rendered.tex for a project with no registered claims (no store)."""
    from ._claim_render import claims_rendered_tex

    output = project_path / relative
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        claims_rendered_tex({}, "no claims registered (no claim store on this host)"),
        encoding="utf-8",
    )
    return {"success": True, "rendered_path": str(output), "claims_count": 0}


def _inject_version_stamp(project_path) -> None:
    """Write 00_shared/scitex_writer_version.tex for PDF metadata.

    Fails loud, like _render_claims above: this stamp is the manuscript's
    provenance claim about the engine that built it. Stamping a version we
    cannot establish would ship a paper asserting it was built by something
    that did not build it, and swallowing a write failure would make a stamp
    that never happened indistinguishable from a clean compile.
    """
    from ._version_truth import project_stamp_tex, stamp_version

    version = stamp_version()
    version_tex = project_path / "00_shared" / "scitex_writer_version.tex"
    version_tex.write_text(project_stamp_tex(project_path, version))


def compile_manuscript(
    project_dir: str,
    timeout: int = 300,
    no_figs: bool = False,
    no_tables: bool = False,
    no_diff: bool = False,
    draft: bool = False,
    dark_mode: bool = False,
    quiet: bool = False,
    verbose: bool = False,
    engine: str | None = None,
    claims_store=None,
) -> dict:
    """Compile manuscript to PDF.

    ``project_dir`` may be the project ROOT or the writer WORKSPACE; the leaf
    owns root→workspace (scitex-hub leaf-v2 contract) and composes every
    workspace-relative path (00_shared/, compile.sh, logs/) through
    :func:`resolve_workspace` so a ROOT passed by the hub no longer fails with
    a bare FileNotFoundError on ``root/00_shared/...``.

    ``claims_store`` (:class:`~._claim_clew.ClaimsStore`) is a host's claim
    store for this project; ``None`` keeps the environment-resolved store.
    """
    from ._claim_clew import ClaimsStoreUnavailableError

    project_path = resolve_workspace(resolve_project_path(project_dir))
    try:
        extra_env = _prepare(project_path, "manuscript", claims_store)
    except ClaimsStoreUnavailableError as exc:
        return _no_claims_store(exc)
    return run_compile_script(
        project_path,
        "manuscript",
        timeout=timeout,
        no_figs=no_figs,
        no_tables=no_tables,
        no_diff=no_diff,
        draft=draft,
        dark_mode=dark_mode,
        quiet=quiet,
        verbose=verbose,
        engine=engine,
        extra_env=extra_env,
    )


def compile_supplementary(
    project_dir: str,
    timeout: int = 300,
    no_figs: bool = False,
    no_tables: bool = False,
    no_diff: bool = False,
    draft: bool = False,
    dark_mode: bool = False,
    quiet: bool = False,
    engine: str | None = None,
    claims_store=None,
) -> dict:
    """Compile supplementary materials to PDF (``claims_store``: see manuscript)."""
    from ._claim_clew import ClaimsStoreUnavailableError

    project_path = resolve_workspace(resolve_project_path(project_dir))
    try:
        extra_env = _prepare(project_path, "supplementary", claims_store)
    except ClaimsStoreUnavailableError as exc:
        return _no_claims_store(exc)
    return run_compile_script(
        project_path,
        "supplementary",
        timeout=timeout,
        no_figs=no_figs,
        no_tables=no_tables,
        no_diff=no_diff,
        draft=draft,
        dark_mode=dark_mode,
        quiet=quiet,
        engine=engine,
        extra_env=extra_env,
    )


def compile_revision(
    project_dir: str,
    track_changes: bool = False,
    timeout: int = 300,
    no_diff: bool = True,
    draft: bool = False,
    dark_mode: bool = False,
    quiet: bool = False,
    engine: str | None = None,
    claims_store=None,
) -> dict:
    """Compile revision document to PDF (``claims_store``: see manuscript)."""
    from ._claim_clew import ClaimsStoreUnavailableError

    project_path = resolve_workspace(resolve_project_path(project_dir))
    try:
        extra_env = _prepare(project_path, "revision", claims_store)
    except ClaimsStoreUnavailableError as exc:
        return _no_claims_store(exc)
    return run_compile_script(
        project_path,
        "revision",
        timeout=timeout,
        no_diff=no_diff,
        draft=draft,
        dark_mode=dark_mode,
        quiet=quiet,
        track_changes=track_changes,
        engine=engine,
        extra_env=extra_env,
    )


# EOF
