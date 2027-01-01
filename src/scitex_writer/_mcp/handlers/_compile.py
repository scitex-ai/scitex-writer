#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_compile.py

"""Compilation handlers: manuscript, supplementary, revision."""

import hashlib

from scitex_logging import getLogger

from ..._compile._missing_parts import missing_parts_answer
from ...workspace_layout import resolve_workspace
from ..utils import resolve_project_path, run_compile_script

logger = getLogger(__name__)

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
    given. Nothing is prepared while compiling is turned off: the compile
    that follows is refused (:func:`~..utils.run_compile_script`).
    """
    from ..._compile._diagnostics import REFUSAL_REASON_ATTR
    from ..._compile._event_log import EVENT_REFUSAL, record_event
    from ..._compile._turned_off import compiling_is_off

    if compiling_is_off():
        return {}
    try:
        engine_env = _auto_render_claims(project_path, claims_store)
    except Exception as exc:
        from ._claim_store import LegacyClaimsError

        old_file = isinstance(exc, LegacyClaimsError)
        reason = "claims-in-old-file" if old_file else "claims-render-failed"
        record_event(
            project_path,
            EVENT_REFUSAL,
            reason=reason,
            doc_type=doc_type,
            entry_point="mcp",
            detail=f"{type(exc).__name__}: {exc}",
        )
        setattr(exc, REFUSAL_REASON_ATTR, reason)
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


def _auto_render_claims(project_path, claims_store=None) -> dict:
    """Regenerate claims_rendered.tex from claims.json (\\vclaim SSoT), fail loud.

    claims.json is the source of truth for \\vclaim values; a stale
    claims_rendered.tex would ship outdated values into the PDF. If claims.json
    is absent there is nothing to render. If rendering fails, raise rather than
    compile with a stale file — a render failure when claims.json is present is
    always a defect (malformed JSON / broken claim definition).

    ``claims_store`` (a :class:`~._claim_clew.ClaimsStore` from a host) renders
    from that store instead of the environment's, inside this thread's context.
    :meth:`ClaimsStore.none` (or a host where no store exists at all) renders
    no claim values -- each ``\\vclaim`` prints ``[claim:<id>]`` -- and the
    compile goes on; only a store that exists but fails raises.

    Returns the extra engine-subprocess environment (empty without
    ``claims_store``): the store selectors of
    :func:`~._claim_clew.claims_store_engine_env` and the hash of the file
    just rendered, under :data:`CLAIMS_PRERENDERED_ENV`. A server that compiles
    in separate containers always gets that hash: no store is reachable there.
    """
    from ..._compile._turned_off import compile_places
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
    from ._claim import render_claims
    from ._claim_clew import claims_store_scope

    # A host without a store (ClaimsStore.none) renders no claim values:
    # render_claims handles it, so the PDF is still built.
    with claims_store_scope(claims_store):
        result = render_claims(str(project_path))
    if result.get("error_kind") == "legacy_claims":
        from ._claim_store import LegacyClaimsError

        raise LegacyClaimsError(result["error"])
    if not result.get("success"):
        raise RuntimeError(
            f"Failed to render claims_rendered.tex from {claims_json}: "
            f"{result.get('error', 'unknown error')}. Fix claims.json or the "
            f"claim definitions; compiling now would ship a stale "
            f"claims_rendered.tex."
        )
    for note in result.get("unprinted", ()):
        logger.warning(note)
    if claims_store is None and not compile_places():
        return engine_env
    from ._claim import CLAIMS_RENDERED

    rendered = project_path / CLAIMS_RENDERED
    digest = hashlib.sha256(rendered.read_bytes()).hexdigest()
    return {**engine_env, CLAIMS_PRERENDERED_ENV: digest}


def _inject_version_stamp(project_path) -> None:
    """Write 00_shared/scitex_writer_version.tex for PDF metadata.

    Fails loud, like _render_claims above: this stamp is the manuscript's
    provenance claim about the engine that built it. Stamping a version we
    cannot establish would ship a paper asserting it was built by something
    that did not build it, and swallowing a write failure would make a stamp
    that never happened indistinguishable from a clean compile.
    """
    from ._version_truth import write_version_stamp

    write_version_stamp(project_path)


def _compile_document(
    project_path, doc_type: str, claims_store, language: str | None, **options
) -> dict:
    """Compile the workspace, or its translation ``language``.

    A translation is compiled in a temporary copy of the workspace with
    ``languages/<language>/`` laid over it; its PDF is kept beside the
    original's (``01_manuscript/manuscript.ja.pdf``), and none of the person's
    files change. The original's own language is the ordinary compile.
    """
    from ..._compile._language import (
        NO_COMPARISON_NOTE,
        UNKNOWN_LANGUAGE,
        UnknownLanguageError,
        compile_language,
        is_translation,
    )
    from ..._compile._slot_files import SlotUnavailable
    from ..._compile._slot_words import LINK_OUTSIDE
    from ..._compile._turned_off import compiling_is_off
    from ..._utils._workspace_files import AccessError

    def build(workspace, **changed):
        if refused := missing_parts_answer(workspace, doc_type):
            return refused
        extra_env = _prepare(workspace, doc_type, claims_store)
        return run_compile_script(
            workspace, doc_type, extra_env=extra_env, **{**options, **changed}
        )

    try:
        translated = is_translation(project_path, language)
    except UnknownLanguageError as exc:
        return {"success": False, "reason": UNKNOWN_LANGUAGE, "error": str(exc)}
    # Turned off: the ordinary refusal, and nothing is copied for it.
    if not translated or compiling_is_off():
        return build(project_path)
    # The copy has no history, so there is no earlier version to compare with.
    try:
        result = compile_language(
            project_path, doc_type, language, lambda copy: build(copy, no_diff=True)
        )
    except AccessError as exc:
        return {"success": False, "reason": LINK_OUTSIDE, "error": str(exc)}
    except SlotUnavailable as exc:
        return {"success": False, "reason": exc.reason, "error": str(exc)}
    if not options.get("no_diff") and result.get("success"):
        result["stdout"] = f"{result.get('stdout', '')}\n{NO_COMPARISON_NOTE}\n"
    return result


def compile_manuscript(
    project_dir: str,
    timeout: int | None = None,
    no_figs: bool = False,
    no_tables: bool = False,
    no_diff: bool = False,
    draft: bool = False,
    dark_mode: bool = False,
    quiet: bool = False,
    verbose: bool = False,
    engine: str | None = None,
    claims_store=None,
    language: str | None = None,
) -> dict:
    """Compile manuscript to PDF.

    ``project_dir`` may be the project ROOT or the writer WORKSPACE; the leaf
    owns root→workspace (scitex-hub leaf-v2 contract) and composes every
    workspace-relative path (00_shared/, compile.sh, logs/) through
    :func:`resolve_workspace` so a ROOT passed by the hub no longer fails with
    a bare FileNotFoundError on ``root/00_shared/...``.

    ``claims_store`` (:class:`~._claim_clew.ClaimsStore`) is a host's claim
    store for this project; ``None`` keeps the environment-resolved store.

    ``language`` (``"ja"``) builds the translation in ``languages/ja/``:
    see :func:`_compile_document`.
    """
    project_path = resolve_workspace(resolve_project_path(project_dir))
    return _compile_document(
        project_path,
        "manuscript",
        claims_store,
        language,
        timeout=timeout,
        no_figs=no_figs,
        no_tables=no_tables,
        no_diff=no_diff,
        draft=draft,
        dark_mode=dark_mode,
        quiet=quiet,
        verbose=verbose,
        engine=engine,
    )


def compile_supplementary(
    project_dir: str,
    timeout: int | None = None,
    no_figs: bool = False,
    no_tables: bool = False,
    no_diff: bool = False,
    draft: bool = False,
    dark_mode: bool = False,
    quiet: bool = False,
    engine: str | None = None,
    claims_store=None,
    language: str | None = None,
) -> dict:
    """Compile supplementary materials to PDF (``claims_store``, ``language``: see manuscript)."""
    project_path = resolve_workspace(resolve_project_path(project_dir))
    return _compile_document(
        project_path,
        "supplementary",
        claims_store,
        language,
        timeout=timeout,
        no_figs=no_figs,
        no_tables=no_tables,
        no_diff=no_diff,
        draft=draft,
        dark_mode=dark_mode,
        quiet=quiet,
        engine=engine,
    )


def compile_revision(
    project_dir: str,
    track_changes: bool = False,
    timeout: int | None = None,
    no_diff: bool = True,
    draft: bool = False,
    dark_mode: bool = False,
    quiet: bool = False,
    engine: str | None = None,
    claims_store=None,
) -> dict:
    """Compile revision document to PDF (``claims_store``: see manuscript)."""
    project_path = resolve_workspace(resolve_project_path(project_dir))
    if refused := missing_parts_answer(project_path, "revision"):
        return refused
    extra_env = _prepare(project_path, "revision", claims_store)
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
