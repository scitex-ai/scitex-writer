#!/bin/bash
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# Timestamp: "2025-11-11 23:12:00 (ywatanabe)"
# File: ./scripts/shell/modules/engines/compile_tectonic.sh
# Tectonic compilation engine

THIS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Source command switching for command detection
source "${THIS_DIR}/../command_switching.src"

# Fill the empty folder $2 so that Tectonic, started on a .tex in it, finds what
# the text $1 names from the project folder: a link to each entry there. The
# project is checked first, as in every compile.
tectonic_root() {
    local root="$2" entry copy name from to
    local tex="$root/$(basename "$1")"
    "${SCITEX_WRITER_PYTHON:-python3}" "$STXW_TECTONIC_RULE" "$PWD" || return 1
    for entry in "$PWD"/*; do
        if [ -e "$entry" ]; then ln -s "$entry" "$root/" || return 1; fi
    done
    rm -f "$tex" # a link, when the project folder has a file of that name
    cp -f "$1" "$tex" || return 1
    # A bibliography the merge made for BibTeX is read instead of the author's
    # (scripts/python/_bib_printed.py).
    for copy in 00_shared/made_by_compile/*/*/*.bib; do
        if [ ! -f "$copy" ]; then continue; fi
        name="${copy#00_shared/made_by_compile/}"
        name="${name%.bib}"
        # A name is text: no character of it means anything to sed.
        if [[ "$name" = *$'\n'* ]]; then continue; fi
        from=$(sed 's/[][\.*^$|]/\\&/g' <<<"$name")
        to=$(sed 's/[\&|]/\\&/g' <<<"${copy%.bib}")
        sed "/\\\\bibliography{/s|\\([{,]\\)$from\\([,}]\\)|\\1$to\\2|" "$tex" \
            >"$tex.new" && mv -f "$tex.new" "$tex" || return 1
    done
}
STXW_TECTONIC_RULE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../python" && pwd)/_confine_rule.py"
export STXW_TECTONIC_RULE

# A compile that was killed outright leaves its folder in the log folder $1. It
# goes after a day, when it is surely one of ours: the exact form of the name, and
# in it links to this project and at most the one .tex. Everything else stays.
tectonic_clear_left_over() {
    local folder other
    while IFS= read -r -d '' folder; do
        [[ "${folder##*/}" =~ ^tectonic_[0-9]+_[0-9]+$ ]] || continue
        [ -n "$(find "$folder" -mindepth 1 -maxdepth 1 -lname "$PWD/*")" ] || continue
        other=$(find "$folder" -mindepth 1 ! -lname "$PWD/*")
        if [ -n "$other" ]; then
            [[ "$other" = "$folder"/[!.]*.tex && "$other" != *$'\n'* ]] || continue
            [ -f "$other" ] && [ ! -L "$other" ] || continue
        fi
        rm -f "${folder:?}"/* && rmdir "$folder"
    done < <(find "$1" -maxdepth 1 -type d -name 'tectonic_*' -mmin +1440 -print0)
}

compile_with_tectonic() {
    local tex_file="$1"
    local pdf_file="${tex_file%.tex}.pdf"

    echo_info "    Using Tectonic engine"

    # Get tectonic command
    local tectonic_cmd=$(get_cmd_tectonic)
    if [ -z "$tectonic_cmd" ]; then
        echo_error "    Tectonic not available"
        return 1
    fi

    # Build tectonic options
    # --keep-intermediates: the .aux carries the \vclaim position records that
    # emit_claim_anchors.py turns into <pdf stem>.pdf-anchors.json.
    # --untrusted: no shell escape or other insecure feature (modules/confine.src).
    local -a opts=(--untrusted --keep-logs --keep-intermediates)

    # Output directory (use configured LOG_DIR for clean separation)
    # Tectonic requires absolute paths for --outdir
    local abs_log_dir="$(cd "$(dirname "$LOG_DIR")" && pwd)/$(basename "$LOG_DIR")"
    opts+=("--outdir=$abs_log_dir")

    # Tectonic looks for files in the folder of the .tex it reads. The .tex names
    # them from the project folder (01_manuscript/...), and `-Z search-path` is
    # ignored with --untrusted: figures were not found and the reference list
    # was empty. So Tectonic gets a folder that looks like the project folder.
    # Each compile has its own, and takes it away however it ends.
    tectonic_clear_left_over "$abs_log_dir"

    # Incremental mode (use cache)
    if [ "$SCITEX_WRITER_TECTONIC_INCREMENTAL" = "true" ]; then
        # Set cache directory
        if [ -n "$SCITEX_WRITER_TECTONIC_CACHE_DIR" ]; then
            export TECTONIC_CACHE_DIR="$SCITEX_WRITER_TECTONIC_CACHE_DIR"
            echo_info "    Using cache: $TECTONIC_CACHE_DIR"
        fi
    fi

    # Bundle directory (offline mode)
    if [ -n "$SCITEX_WRITER_TECTONIC_BUNDLE_DIR" ] && [ -d "$SCITEX_WRITER_TECTONIC_BUNDLE_DIR" ]; then
        opts+=("--bundle=$SCITEX_WRITER_TECTONIC_BUNDLE_DIR")
        echo_info "    Using offline bundle: $SCITEX_WRITER_TECTONIC_BUNDLE_DIR"
    fi

    # Without --reruns Tectonic goes on until nothing changes (6 passes at most).
    # One rerun, the default before, printed every citation as [?]: the pass
    # that reads the new reference list is not the one that knows its numbers.
    if [ -n "${SCITEX_WRITER_TECTONIC_RERUNS:-}" ]; then
        opts+=("--reruns=$SCITEX_WRITER_TECTONIC_RERUNS")
    fi

    # Everything TeX itself says; without it only what Tectonic says. It is a
    # switch: with a value (--print=error) Tectonic refuses to start.
    if [ "$SCITEX_WRITER_VERBOSE_TECTONIC" = "true" ]; then
        opts+=("--print")
    fi

    # Run compilation
    local start=$(date +%s)
    echo_info "    Running: $tectonic_cmd ${opts[*]} $tex_file"

    # Optional timeout (set by diff compilation to prevent infinite loops)
    local timeout_prefix=""
    if [ -n "${SCITEX_WRITER_COMPILE_TIMEOUT:-}" ]; then
        timeout_prefix="timeout ${SCITEX_WRITER_COMPILE_TIMEOUT}"
        echo_info "    Timeout: ${SCITEX_WRITER_COMPILE_TIMEOUT}s"
    fi

    local output exit_code
    output=$(
        # The name is known before the folder is there: a stop right after it was
        # made must still find it.
        root="$abs_log_dir/tectonic_${BASHPID}_$RANDOM$RANDOM"
        trap 'exit 143' TERM INT HUP
        trap 'rm -rf "${root:?}"' EXIT
        mkdir "$root" || exit 1
        if ! tectonic_root "$tex_file" "$root" 2>&1; then
            echo "error: could not prepare a folder for Tectonic in $LOG_DIR"
            exit 1
        fi
        $timeout_prefix $tectonic_cmd "${opts[@]}" "$root/$(basename "$tex_file")" 2>&1
    )
    exit_code=$?

    # Check for timeout (exit code 124)
    if [ $exit_code -eq 124 ]; then
        echo_warning "    Compilation timed out after ${SCITEX_WRITER_COMPILE_TIMEOUT}s"
        return 1
    fi

    local end=$(date +%s)

    # Check result
    if [ $exit_code -eq 0 ]; then
        echo_success "    Tectonic compilation: $(($end - $start))s"
        # Its limit is 6 reruns. It does not see that a reference list has
        # settled, so LaTeX is asked whether something is still open.
        if grep -q "stopping at [0-9]* passes" <<<"$output"; then
            if grep -qE "Rerun to get|may have changed" "$LOG_DIR/$(basename "${tex_file%.tex}").log" 2>/dev/null; then
                echo_warning "    Tectonic stopped at its limit of 6 reruns and numbers still changed; some references or page numbers may be wrong"
            else
                echo_info "    Tectonic stopped at its limit of 6 reruns; LaTeX reports nothing left to change"
            fi
        fi
        return 0
    else
        echo_error "    Tectonic compilation failed (exit code: $exit_code)"

        # Show errors if verbose or on failure
        if [ "$SCITEX_WRITER_VERBOSE_TECTONIC" = "true" ] || [ $exit_code -ne 0 ]; then
            # A crash of Tectonic itself has neither word: then its last lines.
            echo "$output" | grep -i "error\|warning" | head -10 | grep . ||
                echo "$output" | tail -3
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
export -f compile_with_tectonic tectonic_root tectonic_clear_left_over

# EOF
