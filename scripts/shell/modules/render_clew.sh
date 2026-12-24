#!/bin/bash
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/shell/modules/render_clew.sh
#
# Prepare the clew presentation-layer inputs before the manuscript is flattened:
#   1. render_clew_toggles.py -> 00_shared/clew_presentation_toggles.tex: resolve
#      the WRITER opt-in (config/env `clew_presentation`) into the \clewpres*
#      \newif toggles (the ONE knob for the page-1 provenance set).
#   2. 00_shared/clew_rendered.tex: the clew DATA (palette, counts, the reader's
#      explanation, per-claim value/status/colour/source). scitex-clew OWNS it
#      and writes it itself (`clew export-tex`, scitex-clew >= 0.44), after
#      re-verifying every claim. An older clew without that command falls back
#      to render_clew.py (JSON -> TeX here), WARNING that the explanation in the
#      "Provenance marks" box stays pending until scitex-clew is upgraded.
# Both no-op gracefully when their input is absent (clew layer optional) and
# FAIL LOUD (non-zero) on a malformed config / claims.json.

# Engine files (scripts/, config/load_config.sh) live beside this script, which
# may be the installed package rather than the project (see workspace_layout).
: "${SCITEX_WRITER_ENGINE_ROOT:=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)}"
export SCITEX_WRITER_ENGINE_ROOT

THIS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Honor the PROJECT_ROOT the caller (compile_*.sh) already resolved + exported;
# fall back to the install-relative root when run standalone.
PROJECT_ROOT="${PROJECT_ROOT:-$(cd "$THIS_DIR/../../.." && pwd)}"
PY="${SCITEX_WRITER_PYTHON:-python3}"

"$PY" "$SCITEX_WRITER_ENGINE_ROOT/scripts/python/render_clew_toggles.py" "$PROJECT_ROOT" || exit $?

# Clew writes the provenance marks itself (`clew export-tex`: re-verify, then
# write clew_rendered.tex), then refreshes the unified claims.json the live
# paper and the legacy renderer read -- AFTER the verify, so both carry this
# compile's statuses. clew ABSENT -> skip (the layer is optional). clew present
# but a step FAILS -> show clew's own message and continue: the marks are a
# decorative layer, the citation/clew_verify GATES are the fail-loud path.
# SCITEX_WRITER_CLEW_BIN defaults to the clew beside the installed writer's
# interpreter, and SCITEX_SESSION_PROJECT_ROOT to the clew project that owns
# this manuscript; both are resolved in config/load_config.sh.
CLEW_BIN="${SCITEX_WRITER_CLEW_BIN:-clew}"
CLEW_WROTE_TEX=false
if command -v "$CLEW_BIN" >/dev/null 2>&1; then
    # Figure claims first: they are registered after the PDF exists, so a
    # figure redrawn since the last compile still has the OLD image's claim.
    # Re-registering it now makes the marks written below show the redrawn
    # figure's state on THIS compile (else its bar is red until the next one).
    if ! (cd "$PROJECT_ROOT" && "$PY" "$SCITEX_WRITER_ENGINE_ROOT/scripts/python/register_figure_claims.py" --refresh); then
        echo "WARN: figure claims not refreshed; a redrawn figure's mark may be stale until the next compile" >&2
    fi
    # Citation claims (scripts/python/register_citation_claims.py): one
    # per cited entry, checked against the work its DOI names, so the box's
    # citation line below counts this compile's citations. Never fatal.
    "$PY" "$SCITEX_WRITER_ENGINE_ROOT/scripts/python/register_citation_claims.py" "$PROJECT_ROOT" ||
        echo "WARN: citation claims were not registered (see above)." >&2
    CLEW_TEX="$PROJECT_ROOT/00_shared/clew_rendered.tex"
    if "$CLEW_BIN" export-tex --help >/dev/null 2>&1; then
        if _clew_err="$(cd "$PROJECT_ROOT" && "$CLEW_BIN" export-tex --path "$CLEW_TEX" 2>&1 >/dev/null)"; then
            CLEW_WROTE_TEX=true
            echo "INFO:     Provenance marks written by scitex-clew -> 00_shared/clew_rendered.tex"
        else
            echo "WARN: clew export-tex failed; the provenance marks may be stale:" >&2
            printf '%s\n' "$_clew_err" | tail -n 15 | sed 's/^/      /' >&2
        fi
    else
        echo "WARN: this scitex-clew has no \`clew export-tex\`; the 'Provenance marks'" >&2
        echo "      explanation stays pending. Upgrade: pip install -U scitex-clew" >&2
    fi
    if ! _clew_err="$(cd "$PROJECT_ROOT" && "$CLEW_BIN" export-claims --unified 2>&1 >/dev/null)"; then
        echo "WARN: clew export-claims --unified failed; using existing claims.json (if any):" >&2
        printf '%s\n' "$_clew_err" | tail -n 15 | sed 's/^/      /' >&2
    fi
    # Capture the clew TOOL version so render_clew can stamp the rendered
    # provenance attestation ("audited by SciTeX Clew vX.Y.Z"). The export's
    # own version stamp (if any) still wins inside render_clew.py; this is the
    # fallback source. First semver-looking token from `clew --version`.
    if [ -z "${SCITEX_WRITER_CLEW_VERSION:-}" ]; then
        SCITEX_WRITER_CLEW_VERSION="$("$CLEW_BIN" --version 2>/dev/null \
            | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)"
        export SCITEX_WRITER_CLEW_VERSION
    fi
fi

# Loud-but-graceful degrade for --clew-overlay: the overlay was REQUESTED
# (master switch on) but no clew feed exists to color from. The presentation
# layer is DECORATIVE -- it must never abort a compile -- so warn clearly and
# continue (exit 0, marks simply do not light up). This is distinct from the
# FAIL-LOUD path for a MALFORMED claims.json, which stays in render_clew.py.
_clew_pres="$(printf '%s' "${SCITEX_WRITER_CLEW_PRESENTATION:-}" | tr '[:upper:]' '[:lower:]')"
case "$_clew_pres" in
1 | true | yes | on)
    # clew writes the feed at ITS project root (load_config.sh exports it).
    _clew_feed="${SCITEX_SESSION_PROJECT_ROOT:-$PROJECT_ROOT}/.scitex/clew/runtime/claims.json"
    if [ ! -s "$_clew_feed" ]; then
        echo "WARN: --clew-overlay requested but no clew feed found at $_clew_feed;" >&2
        echo "      run \`clew export-claims --unified\` first -- compiling without provenance marks." >&2
    fi
    ;;
esac

# Clew wrote the file itself: nothing left to render here.
$CLEW_WROTE_TEX && exit 0
exec "$PY" "$SCITEX_WRITER_ENGINE_ROOT/scripts/python/render_clew.py" "$PROJECT_ROOT"
