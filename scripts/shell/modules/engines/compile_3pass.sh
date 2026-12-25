#!/bin/bash
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# Timestamp: "2025-11-11 23:16:00 (ywatanabe)"
# File: ./scripts/shell/modules/engines/compile_3pass.sh
# 3-pass compilation engine (most compatible)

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

# Portable file mtime (epoch seconds); prints 0 if absent/unsupported.
_file_mtime() {
    stat -c %Y "$1" 2>/dev/null || stat -f %m "$1" 2>/dev/null || echo 0
}

# Checksum of what the next pass would read back; empty if there is no .aux.
_aux_state() {
    if [ -f "$1" ]; then cksum <"$1"; fi # `&&` would end a `set -e` caller
}

# Passes added after the third while the .aux still changes.
MAX_EXTRA_PASSES=3
export MAX_EXTRA_PASSES

compile_with_3pass() {
    local tex_file="$1"
    local pdf_file="${tex_file%.tex}.pdf"

    echo_info "    Using 3-pass engine"

    # Get commands
    local pdf_cmd=$(get_cmd_pdflatex)
    local bib_cmd=$(get_cmd_bibtex)

    if [ -z "$pdf_cmd" ] || [ -z "$bib_cmd" ]; then
        echo_error "    No LaTeX installation found (native, module, or container)"
        return 1
    fi

    if stxw_needs_xelatex "$tex_file"; then
        echo_info "    The text needs XeLaTeX (Japanese, Chinese or Korean letters)"
        if [ "$pdf_cmd" = pdflatex ] && ! command -v xelatex >/dev/null 2>&1; then
            echo_error "    xelatex: not found"
            return 1
        fi
        pdf_cmd="${pdf_cmd%pdflatex}xelatex"
    fi

    # Add compilation options (use configured LOG_DIR for clean separation)
    # A command may be several words (a container); names are never split.
    local -a pdf_words bib_words
    read -ra pdf_words <<<"$pdf_cmd"
    read -ra bib_words <<<"$bib_cmd"
    pdf_words+=("-output-directory=$LOG_DIR" -no-shell-escape
        -interaction=nonstopmode -file-line-error -synctex=1)

    # A copy of the bibliography the merge made for BibTeX (_bib_printed.py).
    if [ -d "$PWD/00_shared/made_by_compile" ]; then
        export BIBINPUTS="$PWD/00_shared/made_by_compile:${BIBINPUTS:-}"
    fi

    # Helper function for timed execution
    run_pass() {
        local desc="$1"
        local verbose="$2"
        shift 2

        echo_info "    $desc"
        local start=$(date +%s)

        if [ "$verbose" = "true" ]; then
            "$@" 2>&1 | grep -v "gocryptfs not found"
            local ret=${PIPESTATUS[0]}
        else
            "$@" >/dev/null 2>&1
            local ret=$?
        fi

        local end=$(date +%s)
        echo_info "      ($(($end - $start))s)"

        return $ret
    }

    # Optional timeout prefix (set by diff compilation to prevent infinite loops)
    if [ -n "${SCITEX_WRITER_COMPILE_TIMEOUT:-}" ]; then
        echo_info "    Timeout: ${SCITEX_WRITER_COMPILE_TIMEOUT}s"
        pdf_words=(timeout "$SCITEX_WRITER_COMPILE_TIMEOUT" "${pdf_words[@]}")
    fi

    # Main compilation sequence
    local total_start=$(date +%s)
    local tex_basename=$(basename "${tex_file%.tex}")
    local aux_file="${LOG_DIR}/${tex_basename}.aux"
    local bib_base="${LOG_DIR}/${tex_basename}"
    local out_pdf="${LOG_DIR}/${tex_basename}.pdf"

    # Record the output PDF's mtime BEFORE compiling so we can prove a fresh
    # build afterwards. Without this, a pre-existing (stale) PDF makes a no-op
    # run look successful even when pdflatex never executed (e.g. the container
    # failed to mount). We FAIL LOUD below instead of trusting a stale PDF.
    local before_mtime=0
    [ -f "$out_pdf" ] && before_mtime=$(_file_mtime "$out_pdf")

    # Check draft mode
    if [ "$SCITEX_WRITER_DRAFT_MODE" = "true" ]; then
        # Draft: single pass only
        run_pass "Single pass (draft mode)" "$SCITEX_WRITER_VERBOSE_PDFLATEX" "${pdf_words[@]}" "$tex_file"
    else
        # Full: 3-pass compilation
        run_pass "Pass 1/3: Initial" "${SCITEX_WRITER_VERBOSE_PDFLATEX:-false}" "${pdf_words[@]}" "$tex_file"

        # Process bibliography if needed
        if [ -f "$aux_file" ]; then
            if grep -q "\\citation\|\\bibdata\|\\bibstyle" "$aux_file" 2>/dev/null; then
                run_pass "Processing bibliography" "${SCITEX_WRITER_VERBOSE_BIBTEX:-false}" "${bib_words[@]}" "$bib_base"
            fi
        fi

        run_pass "Pass 2/3: Bibliography" "${SCITEX_WRITER_VERBOSE_PDFLATEX:-false}" "${pdf_words[@]}" "$tex_file"
        local aux_before
        aux_before=$(_aux_state "$aux_file")
        run_pass "Pass 3/3: Final" "${SCITEX_WRITER_VERBOSE_PDFLATEX:-false}" "${pdf_words[@]}" "$tex_file"

        # A pass prints the page numbers the pass BEFORE it wrote to the .aux.
        # If the last pass changed that file, the PDF shows old ones (a document
        # that grew by a page). LaTeX's "Rerun" warning covers only \label, not
        # e.g. the last-page stamp, so compare the file itself. Bounded: some
        # documents never settle.
        local extra=0
        while [ "$(_aux_state "$aux_file")" != "$aux_before" ]; do
            if [ "$extra" -ge "$MAX_EXTRA_PASSES" ]; then
                echo_warning "    Page numbers still changed after $((3 + extra)) passes; some may be wrong"
                break
            fi
            extra=$((extra + 1))
            aux_before=$(_aux_state "$aux_file")
            run_pass "Extra pass $extra: page numbers changed" "${SCITEX_WRITER_VERBOSE_PDFLATEX:-false}" "${pdf_words[@]}" "$tex_file"
        done
    fi

    local total_end=$(date +%s)

    # HONESTY GATE: report success only if a NEWER PDF was actually produced.
    # A newer mtime proves pdflatex ran and wrote output this run; its absence
    # means the engine did not run (e.g. container mount failure) -- never pass
    # off a stale PDF as a successful compile.
    local after_mtime=0
    [ -f "$out_pdf" ] && after_mtime=$(_file_mtime "$out_pdf")

    if [ ! -f "$out_pdf" ] || [ "$after_mtime" -le "$before_mtime" ]; then
        echo_error "    3-pass compilation did NOT produce a fresh PDF."
        echo_error "      No newer $out_pdf than before the run -- pdflatex did not actually run"
        echo_error "      (e.g. the container failed to mount: squashfuse 'fuse: device not found')."
        echo_error "      Refusing to report a stale PDF as success."
        echo_error "      Fix: 'scitex-writer containers install texlive -y' or install native TeX Live."
        return 1
    fi

    echo_success "    3-pass compilation: $(($total_end - $total_start))s"

    return 0
}

# Export function
export -f compile_with_3pass _aux_state

# EOF
