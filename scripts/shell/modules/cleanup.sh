#!/bin/bash
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# Timestamp: "2025-09-27 16:35:00 (ywatanabe)"
# File: ./paper/scripts/shell/modules/cleanup.sh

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

# Logging
touch "$LOG_PATH" >/dev/null 2>&1
echo
log_info "Running ${BASH_SOURCE[0]}..."

function cleanup() {
    # Ensure logging directory
    mkdir -p "$LOG_DIR"

    # Remove all bak files from the repository (recursive by design; bypass local find guard)
    command find "$SCITEX_WRITER_ROOT_DIR" -type f -name "*bak*" -exec rm {} \;

    # Remove Emacs temporary files (recursive by design; bypass local find guard)
    command find "$SCITEX_WRITER_ROOT_DIR" -type f -name "#*#" -exec rm {} \;

    # The compile before this one left a copy of its .aux beside the PDF, for the
    # references of the main text. It must not replace the .aux written just now.
    local aux
    for aux in "$SCITEX_WRITER_ROOT_DIR"/*.aux; do
        if [ "$LOG_DIR/${aux##*/}" -nt "$aux" ]; then rm -f "$aux"; fi
    done

    # Move files with these extensions to LOG_DIR
    for ext in log out bbl blg spl dvi toc bak stderr stdout aux fls fdb_latexmk cb cb2; do
        find "$SCITEX_WRITER_ROOT_DIR" -maxdepth 1 -type f -name "*.$ext" -exec mv {} "$LOG_DIR"/ \; 2>/dev/null
    done

    # Remove progress.log files (from parallel commands; recursive by design; bypass local find guard)
    command find "$SCITEX_WRITER_ROOT_DIR" -name "progress.log" -type f -delete 2>/dev/null

    echo_info "    Removing versioned files from current directory..."
    rm -f ./*_v*.pdf ./*_v*.tex 2>/dev/null
}

# Main
cleanup

# EOF
