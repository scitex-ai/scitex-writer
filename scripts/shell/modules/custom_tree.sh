#!/bin/bash
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# Timestamp: "2025-09-26 10:52:59 (ywatanabe)"
# File: ./paper/scripts/shell/modules/custom_tree.sh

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
echo_info "$0..."

# Main
mkdir -p "$(dirname "$SCITEX_WRITER_TREE_TXT")"
tree -I "compiled_*|diff_*|*.pyc|*.cpython-38.pyc|*.so|*.pdf|*.tif|*.csv|*.ipynb|env|__pycache__|*.dist-info|*.whl|*.exe|*.tmpl|*.sh|cache|*.txt|*.md|manually_edited|old|*.xml|*.1" config/ >"$SCITEX_WRITER_TREE_TXT"
echo_success "    $SCITEX_WRITER_TREE_TXT created"

# EOF
