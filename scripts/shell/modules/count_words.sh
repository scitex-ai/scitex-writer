#!/bin/bash
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# Timestamp: "2025-09-26 10:52:54 (ywatanabe)"
# File: ./paper/scripts/shell/modules/count_words.sh

# shellcheck disable=SC2034  # ORIG_DIR exported from standard module header
# Engine files (scripts/, config/load_config.sh) live beside this script, which
# may be the installed package rather than the project (see workspace_layout).
: "${SCITEX_WRITER_ENGINE_ROOT:=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)}"
export SCITEX_WRITER_ENGINE_ROOT

ORIG_DIR="$(pwd)"
THIS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_PATH="${SCITEX_WRITER_LOG_DIR:-$THIS_DIR}/.$(basename "$0").log"
echo >"$LOG_PATH"

# shellcheck disable=SC2034  # GIT_ROOT exported from standard module header
GIT_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || echo "${SCITEX_WRITER_PROJECT_ROOT:-${PROJECT_ROOT:-$PWD}}")"

GRAY='\033[0;90m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo_info() { echo -e "${GRAY}INFO: $1${NC}"; }
log_info() {
    if [ "${SCITEX_LOG_LEVEL:-1}" -ge 2 ]; then
        echo -e "  \033[0;90m→ $1\033[0m"
    fi
}
echo_success() { echo -e "${GREEN}SUCC: $1${NC}"; }
echo_warning() { echo -e "${YELLOW}WARN: $1${NC}"; }
echo_error() { echo -e "${RED}ERRO: $1${NC}"; }
echo_header() { echo_info "=== $1 ==="; }
# ---------------------------------------

# Configurations
# shellcheck source=/dev/null
source "$SCITEX_WRITER_ENGINE_ROOT/config/load_config.sh" "$SCITEX_WRITER_DOC_TYPE"

# Source the 00_shared command switching module
# shellcheck source=/dev/null
source "$(dirname "${BASH_SOURCE[0]}")/command_switching.src"

# Logging
touch "$LOG_PATH" >/dev/null 2>&1
echo
log_info "Running $0 ..."

init() {
    rm -f "$SCITEX_WRITER_WORDCOUNT_DIR"/*.txt
    mkdir -p "$SCITEX_WRITER_WORDCOUNT_DIR"
}

_count_elements() {
    local dir="$1"
    local pattern="$2"
    local output_file="$3"

    if [[ -n $(find "$dir" -maxdepth 1 -name "$pattern" 2>/dev/null) ]]; then
        # Count files matching pattern, excluding *_Header.tex and FINAL.tex.
        # Iterate via bash glob rather than `ls | grep` so filenames with
        # unusual characters still count correctly (SC2010).
        local _match
        local count=0
        shopt -s nullglob
        for _match in "$dir"/$pattern; do
            case "$(basename "$_match")" in
            *_Header.tex | FINAL.tex) continue ;;
            esac
            count=$((count + 1))
        done
        shopt -u nullglob
        echo "$count" >"$output_file"
    else
        echo "0" >"$output_file"
    fi
}

# How texcount reads the claim macros. Without these rules it counts the ids
# in \sclaim{<id>}{<supports>}{<sentence>} as words of the text (an abstract
# of 232 words was printed as 305). A value counts as one word, a sentence as
# its own words. Written into the word-count folder because a containerised
# texcount sees the project only; removed again by main.
TEXCOUNT_RULES=""
write_texcount_rules() {
    # texcount finds an option file by its absolute path only
    TEXCOUNT_RULES="$(realpath "$SCITEX_WRITER_WORDCOUNT_DIR")/.texcount-rules"
    cat >"$TEXCOUNT_RULES" <<'EOF_RULES'
%macro \sclaim [ignore,ignore,text]
%macro \clewmark [ignore,text]
%macro \noclaim [text]
%macro \vclaim [ignore]
%macroword \vclaim [1]
%macro \clewval [ignore]
%macroword \clewval [1]
EOF_RULES
}

# Cache texcount command (resolved once, used multiple times)
TEXCOUNT_CMD=""

texcount_available_for_tectonic() {
    local -a command_words
    read -ra command_words <<<"$TEXCOUNT_CMD"
    if command -v timeout >/dev/null; then
        timeout -k 2 "${SCITEX_WRITER_TOOL_PROBE_SECONDS:-10}" "${command_words[@]}" --version >/dev/null 2>&1
    else
        "${command_words[@]}" --version >/dev/null 2>&1
    fi
}

_count_words() {
    local input_file="$1"
    local output_file="$2"

    # NEVER write an empty/non-numeric count file: an empty file makes the
    # manuscript's \readwordcount emit \num{} -> siunitx "Invalid number" ->
    # EVERY latexmk pass fails -> citations render as [?] (neurovista incident
    # 2026-07-04). So capture texcount, extract the first integer, and default
    # to 0 when texcount printed nothing (empty section / warning-only output /
    # texcount hiccup). Fail-safe, never fatal.
    local _raw _count
    local -a texcount_words
    read -ra texcount_words <<<"$TEXCOUNT_CMD"
    _raw=$("${texcount_words[@]}" "-opt=$TEXCOUNT_RULES" "$input_file" -inc -1 -sum \
        2> >(grep -v 'gocryptfs not found' >&2))
    _count=$(printf '%s' "$_raw" | grep -oE '[0-9]+' | head -1)
    echo "${_count:-0}" >"$output_file"
}

count_tables() {
    _count_elements "$SCITEX_WRITER_TABLE_COMPILED_DIR" "[0-9]*.tex" "$SCITEX_WRITER_WORDCOUNT_DIR/table_count.txt"
}

count_figures() {
    _count_elements "$SCITEX_WRITER_FIGURE_COMPILED_DIR" "[0-9]*.tex" "$SCITEX_WRITER_WORDCOUNT_DIR/figure_count.txt"
    # Figures written in the text itself, as in a paper that was brought in.
    local left_out section_tex count
    left_out="$(left_out_files)"
    count=$(cat "$SCITEX_WRITER_WORDCOUNT_DIR/figure_count.txt")
    for section_tex in "$SCITEX_WRITER_ROOT_DIR"/contents/*.tex; do
        [ -f "$section_tex" ] || continue
        grep -qxF "${section_tex#./}" <<<"$left_out" && continue
        count=$((count + $(grep -cE '^[^%]*\\begin\{figure\*?\}' "$section_tex")))
    done
    echo "$count" >"$SCITEX_WRITER_WORDCOUNT_DIR/figure_count.txt"
}

# Files whose text is not printed, for nobody wrote it yet: they count as 0.
left_out_files() {
    local python="${SCITEX_WRITER_PYTHON:-python3}"
    "$python" "$SCITEX_WRITER_ENGINE_ROOT/scripts/python/_unwritten_rule.py" \
        "${SCITEX_WRITER_PROJECT_ROOT:-${PROJECT_ROOT:-$PWD}}" \
        "$SCITEX_WRITER_DOC_TYPE" | cut -f2 || true
}

count_IMRaD() {
    local left_out
    left_out="$(left_out_files)"
    for section in abstract introduction methods results discussion; do
        local section_tex="$SCITEX_WRITER_ROOT_DIR/contents/$section.tex"
        if [ -e "$section_tex" ] &&
            ! grep -qxF "${section_tex#./}" <<<"$left_out"; then
            _count_words "$section_tex" "$SCITEX_WRITER_WORDCOUNT_DIR/${section}_count.txt"
        else
            echo 0 >"$SCITEX_WRITER_WORDCOUNT_DIR/${section}_count.txt"
        fi
    done

    # Calculate IMRD total (only count sections that exist)
    local imrd_total=0
    for section in introduction methods results discussion; do
        if [ -f "$SCITEX_WRITER_WORDCOUNT_DIR/${section}_count.txt" ]; then
            local count
            count=$(cat "$SCITEX_WRITER_WORDCOUNT_DIR/${section}_count.txt" 2>/dev/null || echo 0)
            count="${count//[^0-9]/}"
            imrd_total=$((imrd_total + 10#${count:-0}))
        fi
    done
    echo "$imrd_total" >"$SCITEX_WRITER_WORDCOUNT_DIR/imrd_count.txt"
}

# The summary line (_fmt_number, _count_noun, display_counts).
# shellcheck source=/dev/null
source "$(dirname "${BASH_SOURCE[0]}")/count_words_display.src"

# A Japanese text is counted in characters (_character_count.py says when and
# how). With a folder the counts are written there. Prints the unit.
count_characters() {
    local out status
    out="$("${SCITEX_WRITER_PYTHON:-python3}" \
        "$SCITEX_WRITER_ENGINE_ROOT/scripts/python/_character_count.py" \
        "${SCITEX_WRITER_PROJECT_ROOT:-${PROJECT_ROOT:-$PWD}}" \
        "$SCITEX_WRITER_DOC_TYPE" "$@")"
    status=$?
    # 2: a wrong limits.unit, already said. The rest must not stop a compile.
    [ "$status" -eq 2 ] && return 2
    if [ "$status" -ne 0 ]; then
        echo_warning "Word count: the characters could not be counted; words are" >&2
        echo "words"
        return 0
    fi
    sed -n 's/^unit\t//p' <<<"$out"
}

main() {
    if [ "${SCITEX_WRITER_ASSET_COUNTS_ONLY:-false}" = true ]; then
        mkdir -p "$SCITEX_WRITER_WORDCOUNT_DIR" || return 1
        count_tables && count_figures
        return
    fi

    local unit
    unit="$(count_characters)" || return 1

    if [ "$unit" = "characters" ]; then
        init
        count_tables
        count_figures
        count_characters "$SCITEX_WRITER_WORDCOUNT_DIR" >/dev/null || return 1
        display_counts
        return
    fi

    # Resolve texcount command once at startup
    TEXCOUNT_CMD=$(get_cmd_texcount "$ORIG_DIR") || TEXCOUNT_CMD=""

    if [ -n "$TEXCOUNT_CMD" ] &&
        [ "${SCITEX_WRITER_SELECTED_ENGINE:-}" = "tectonic" ] &&
        ! texcount_available_for_tectonic; then
        TEXCOUNT_CMD=""
    fi
    if [ -z "$TEXCOUNT_CMD" ] && [ "${SCITEX_WRITER_SELECTED_ENGINE:-}" != "tectonic" ]; then
        echo_error "    texcount not found"
        return 1
    fi

    if [ -z "$TEXCOUNT_CMD" ]; then
        if [ -n "${SCITEX_WRITER_WORDCOUNT_STATUS_FILE:-}" ]; then
            : >"$SCITEX_WRITER_WORDCOUNT_STATUS_FILE" || return 1
        fi
        echo_warning "Word count warning: texcount is unavailable. Omitting the generated word-count block." >&2
        return 0
    fi

    init
    count_tables
    count_figures
    write_texcount_rules
    count_IMRaD
    rm -f "$TEXCOUNT_RULES"
    display_counts
}

main

# EOF
