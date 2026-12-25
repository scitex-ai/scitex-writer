#!/bin/bash
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# Timestamp: "2025-11-10 00:00:00 (ywatanabe)"
# File: ./scripts/shell/modules/merge_bibliographies.sh

# ============================================================================
# Merge Multiple Bibliography Files
# ============================================================================
# This script checks if multiple .bib files exist in 00_shared/bib_files/
# and merges them into a single bibliography.bib file with deduplication.
#
# Features:
# - Smart deduplication by DOI and title+year
# - Hash-based caching (skips merge if files unchanged)
# - Automatic during compilation
#
# Usage:
#   source ./scripts/shell/modules/merge_bibliographies.sh
# ============================================================================

# Engine files (scripts/, config/load_config.sh) live beside this script, which
# may be the installed package rather than the project (see workspace_layout).
: "${SCITEX_WRITER_ENGINE_ROOT:=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)}"
export SCITEX_WRITER_ENGINE_ROOT

# The compile scripts EXECUTE this module, so their echo_* helpers are not
# inherited; define plain ones unless a sourcing caller already has them.
command -v echo_info >/dev/null 2>&1 || echo_info() { echo "INFO: $1"; }
command -v echo_warning >/dev/null 2>&1 || echo_warning() { echo "WARN: $1"; }
command -v echo_error >/dev/null 2>&1 || echo_error() { echo "ERRO: $1" >&2; }

BIB_DIR="./00_shared/bib_files"
BIB_OUTPUT="bibliography.bib"
MERGE_SCRIPT="$SCITEX_WRITER_ENGINE_ROOT/scripts/python/merge_bibliographies.py"

# Count EVERY .bib file, the output included. The merge used to be skipped when
# bibliography.bib was the only one -- but a repeated cite key INSIDE it (e.g.
# scholar appended a stub for a key the author already had) is exactly what makes
# bibtex emit "Repeated entry ... I'm skipping whatever remains of this entry",
# drop the reference, and exit non-zero. Skipping the merge in that case is what
# let the duplicate reach bibtex at all, so: if there is any .bib, de-duplicate it.
bib_file_count=$(find "$BIB_DIR" -maxdepth 1 -name "*.bib" -type f 2>/dev/null | wc -l)

# The .bib files in the project's main folder count too: that is where an
# author uploads one (scripts/python/_project_bibs.py).
PROJECT_DIR="."
case "$(pwd -P)" in
*/.scitex/writer) PROJECT_DIR="../.." ;;
esac
PROJECT_BIBS=()
for _bib in "$PROJECT_DIR"/*.bib; do
    [ -f "$_bib" ] && PROJECT_BIBS+=("$_bib")
done
bib_file_count=$((bib_file_count + ${#PROJECT_BIBS[@]}))

if [ "$bib_file_count" -gt 0 ]; then
    if [ -f "$MERGE_SCRIPT" ]; then
        # --include-output: bibliography.bib is CONSUMER-OWNED (the manuscript
        # cites it via the contents/ symlink), so it is merged as an INPUT.
        # Without this the merge regenerates it from the OTHER .bib files only
        # and silently destroys every entry that lived just in bibliography.bib.
        # A failed merge FAILS the stage: it used to be ignored, so the stage
        # showed a check mark while the manuscript compiled against an empty
        # or stale bib and every \cite came out undefined.
        if ! "${SCITEX_WRITER_PYTHON:-python3}" "$MERGE_SCRIPT" "$BIB_DIR" \
            -o "$BIB_OUTPUT" --include-output -q; then
            echo_error "Bibliography merge failed (see the ERROR line above); $BIB_DIR/$BIB_OUTPUT was not rebuilt"
            exit 1
        fi
    else
        echo_warning "Bibliography files found but merge script missing: $MERGE_SCRIPT"
        echo_warning "Skipping bibliography merge"
    fi
else
    echo_warning "No bibliography files found in $BIB_DIR"
    echo_warning "→ Fix: place a \`bibliography.bib\` in \`$BIB_DIR\`,"
    echo_warning "       or drop multiple \`*.bib\` files in that directory to be auto-merged."
    echo_warning "→ Why: without a bib file, \\cite{...} keys in the manuscript cannot resolve"
    echo_warning "       and scitex-scholar cannot run verification."
fi

# ============================================================================
# Bib freshness guard
# ============================================================================
# Force a bibtex rerun when a source .bib is newer than the compiled .bbl.
# Under latexmk -output-directory + custom BIBINPUTS, a source-only .bib edit
# can leave the .bbl/.fdb_latexmk looking up-to-date, so bibtex is skipped and
# the PDF ships with the OLD bibliography (silent wrong output). Clearing the
# stale .bbl (and latexmk's fdb) forces regeneration. Confirmed on neurovista's
# manuscript. Safe: worst case is one extra bibtex pass.
if [ -n "${LOG_DIR:-}" ] && [ -n "${SCITEX_WRITER_DOC_TYPE:-}" ]; then
    _bbl="${LOG_DIR}/${SCITEX_WRITER_DOC_TYPE}.bbl"
    if [ -f "$_bbl" ]; then
        for _bib in "$BIB_DIR"/*.bib ./00_shared/made_by_compile/*/*/*.bib ./"$BIB_OUTPUT" "${PROJECT_BIBS[@]}"; do
            [ -f "$_bib" ] || continue
            if [ "$_bib" -nt "$_bbl" ]; then
                echo_info "Source bib $_bib newer than $_bbl → clearing stale .bbl to force bibtex"
                rm -f "$_bbl" "${LOG_DIR}/${SCITEX_WRITER_DOC_TYPE}.fdb_latexmk"
                break
            fi
        done
    fi
fi

# EOF
