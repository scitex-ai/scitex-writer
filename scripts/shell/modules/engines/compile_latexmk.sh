#!/bin/bash
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# Timestamp: "2025-11-11 23:14:00 (ywatanabe)"
# File: ./scripts/shell/modules/engines/compile_latexmk.sh
# latexmk compilation engine with BIBINPUTS fix

THIS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Not THIS_DIR: the files sourced below set that name themselves.
STXW_MODULES_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Which program prints this text; without it Japanese would be lost silently.
# shellcheck source=/dev/null
source "$STXW_MODULES_DIR/latex_program.src" || {
    echo "ERRO: The writer is not installed completely: latex_program.src is missing" >&2
    exit 1
}
# Source command switching for command detection
source "$STXW_MODULES_DIR/command_switching.src"

compile_with_latexmk() {
    local tex_file="$1"
    local pdf_file="${tex_file%.tex}.pdf"

    echo_info "    Using latexmk engine"

    # Get latexmk command
    local latexmk_cmd=$(get_cmd_latexmk)
    if [ -z "$latexmk_cmd" ]; then
        echo_error "    latexmk not available"
        return 1
    fi

    # Setup paths (use configured LOG_DIR for clean separation)
    local project_root=$(git rev-parse --show-toplevel 2>/dev/null || pwd)

    # FIX: Set BIBINPUTS to find bibliography files
    # latexmk runs bibtex from output directory, need to point to project root
    if [ "${SCITEX_WRITER_LATEXMK_SET_BIBINPUTS:-true}" = "true" ]; then
        export BIBINPUTS="${project_root}:"
        echo_info "    Set BIBINPUTS=${BIBINPUTS}"
    fi

    # A copy of the bibliography the merge made for BibTeX (_bib_printed.py).
    # latexmk puts the working folder before BIBINPUTS when it calls bibtex, so
    # the copy's folder is put in front in the call itself.
    local -a bib_copy=()
    if [ -d "$PWD/00_shared/made_by_compile" ]; then
        export STXW_BIB_COPY="$PWD/00_shared/made_by_compile"
        # shellcheck disable=SC2016 # expanded by the shell latexmk starts
        bib_copy=(-e '$bibtex = q{BIBINPUTS="$STXW_BIB_COPY:$BIBINPUTS" bibtex %O %S};')
    fi

    # Build latexmk options as array for proper quoting
    local -a opts=(
        -norc
        -bibtex
        -synctex=1
        -interaction=nonstopmode
        -file-line-error
        # Go on after an error in the text: without it, one wrong command also
        # cost the reference list and every number. The exit code stays non-zero.
        -f
        "-output-directory=$LOG_DIR"
        "${bib_copy[@]}"
    )
    local latex_program
    if ! latex_program=$(yq -r '.compilation.engines.latexmk.program // "pdflatex"' "$CONFIG_FILE"); then
        echo_error "    Could not read the latexmk program from $CONFIG_FILE"
        return 1
    fi
    if stxw_needs_xelatex "$tex_file"; then
        latex_program=xelatex
        echo_info "    The text needs XeLaTeX (Japanese, Chinese or Korean letters)"
        if [ "$latexmk_cmd" = latexmk ] && ! command -v xelatex >/dev/null 2>&1; then
            echo_error "    xelatex: not found"
            return 1
        fi
    fi
    case "$latex_program" in
        pdflatex)
            opts+=(-pdf "-pdflatex=pdflatex -no-shell-escape %O %S")
            ;;
        xelatex)
            opts+=(-pdfxe "-pdfxelatex=xelatex -no-shell-escape %O %S")
            ;;
        *)
            echo_error "    compilation.engines.latexmk.program must be pdflatex or xelatex"
            return 1
            ;;
    esac

    # Quiet mode
    if [ "${SCITEX_WRITER_VERBOSE_LATEXMK:-false}" != "true" ]; then
        opts+=(-quiet)
    fi

    # Draft mode (single pass)
    if [ "$SCITEX_WRITER_DRAFT_MODE" = "true" ]; then
        opts+=(-dvi- -ps-)
        echo_info "    Draft mode: single pass only"
    fi

    # Max passes
    if [ -n "$SCITEX_WRITER_LATEXMK_MAX_PASSES" ]; then
        opts+=("-latexoption=-interaction=nonstopmode")
    fi

    # Force a full, deterministic build (latex -> bibtex -> latex x2), unless in
    # draft mode. latexmk's "smart incremental" logic can run bibtex against a
    # STALE/EMPTY .aux under -output-directory when its .fdb_latexmk fingerprint
    # or the .aux/.bbl desync from the real state (e.g. a manual `rm *.aux`, or a
    # partially-cleared prior run). bibtex then reports "I found no \citation /
    # \bibdata / \bibstyle command --- while reading manuscript.aux" -> no .bbl
    # -> EVERY \cite undefined (?? / [?]) while a PDF is still emitted. -gg cleans
    # generated files and rebuilds ignoring prior state, so bibtex always reads a
    # freshly-written aux. The compile re-flattens manuscript.tex each run
    # (source always changes), so -gg adds little cost over the normal rebuild.
    # Escape hatch: SCITEX_WRITER_LATEXMK_FORCE_CLEAN=false for incremental.
    if [ "${SCITEX_WRITER_DRAFT_MODE:-false}" != "true" ] &&
        [ "${SCITEX_WRITER_LATEXMK_FORCE_CLEAN:-true}" = "true" ]; then
        opts+=(-gg)
        echo_info "    Forcing clean full build (-gg) for deterministic bibtex/refs"
    fi

    # Run compilation
    local start=$(date +%s)

    echo_info "    Running: latexmk [${#opts[@]} options] $(basename $tex_file)"

    # Optional timeout (set by diff compilation to prevent infinite loops)
    local timeout_prefix=""
    if [ -n "${SCITEX_WRITER_COMPILE_TIMEOUT:-}" ]; then
        timeout_prefix="timeout ${SCITEX_WRITER_COMPILE_TIMEOUT}"
        echo_info "    Timeout: ${SCITEX_WRITER_COMPILE_TIMEOUT}s"
    fi

    # Run latexmk with properly quoted array expansion.
    # Capture latexmk's REAL exit code, then filter the output for display in a
    # SEPARATE step. Piping latexmk straight into `grep` and reading `$?` would
    # capture grep's exit, not latexmk's: a failed build still prints output, so
    # grep exits 0 and the engine falsely reports success -- masking the failure
    # and letting cleanup keep a stale PDF (the soul.sty silent-failure bug).
    local output
    output=$($timeout_prefix $latexmk_cmd "${opts[@]}" "$tex_file" 2>&1)
    local exit_code=$?
    output=$(printf '%s\n' "$output" | grep -v "gocryptfs not found")

    # Check for timeout (exit code 124)
    if [ $exit_code -eq 124 ]; then
        echo_warning "    Compilation timed out after ${SCITEX_WRITER_COMPILE_TIMEOUT}s"
        return 1
    fi

    local end=$(date +%s)

    # Check for critical errors
    if echo "$output" | grep -q "Missing bbl file\|failed to resolve\|gave return code"; then
        echo_warning "    Compilation completed with warnings (check citations/references)"
    fi

    # Check result
    if [ $exit_code -eq 0 ]; then
        echo_success "    latexmk compilation: $(($end - $start))s"
        return 0
    else
        echo_error "    latexmk compilation failed (exit code: $exit_code)"

        # Show output if verbose or on failure
        if [ "$SCITEX_WRITER_VERBOSE_LATEXMK" = "true" ] || [ $exit_code -ne 0 ]; then
            echo "$output" | grep -i "error\|warning" | head -10
        fi

        # If in auto mode, signal to try fallback
        if [ "$SCITEX_WRITER_ENGINE" = "auto" ]; then
            return 2 # Special code: try next engine
        else
            return 1 # Fatal error
        fi
    fi
}

# Export function
export -f compile_with_latexmk

# EOF
