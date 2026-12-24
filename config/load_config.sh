#!/bin/bash
# -*- coding: utf-8 -*-
# Timestamp: "2025-11-12 09:05:04 (ywatanabe)"
# File: ./config/load_config.sh

ORIG_DIR="$(pwd)"
THIS_DIR="$(cd $(dirname ${BASH_SOURCE[0]}) && pwd)"

# TeX file access and shell escape for every process this engine starts.
source "$THIS_DIR/../scripts/shell/modules/confine.src"
LOG_PATH="${SCITEX_WRITER_LOG_DIR:-$THIS_DIR}/.$(basename $0).log"
echo >"$LOG_PATH"

# This file is ENGINE (it ships in the installed package); the YAML it reads is
# PROJECT content. Read the project's config/ when the caller named a project,
# else the directory beside this file (a repo checkout compiling itself).
_STXW_PROJECT_DIR="${SCITEX_WRITER_PROJECT_ROOT:-${PROJECT_ROOT:-}}"
if [ -n "$_STXW_PROJECT_DIR" ] && [ -d "$_STXW_PROJECT_DIR/config" ]; then
    SCITEX_WRITER_CONFIG_DIR="$(cd "$_STXW_PROJECT_DIR/config" && pwd)"
else
    SCITEX_WRITER_CONFIG_DIR="$THIS_DIR"
fi
export SCITEX_WRITER_CONFIG_DIR

# Clew, as the INSTALLED writer sees it. Both are resolved once per compile
# (the first source exports them; every module that sources this file again
# inherits them) and an explicit value from the caller always wins.
#
# 1. The `clew` CLI beside the interpreter writer runs its Python steps with
#    (SCITEX_WRITER_PYTHON, which engine_env sets to the installed writer's
#    own interpreter), not whichever `clew` comes first on PATH: a system clew
#    of another version would write the provenance marks and stamp ITS version
#    on the attribution line.
if [ -z "${SCITEX_WRITER_CLEW_BIN:-}" ]; then
    _stxw_py="$(command -v "${SCITEX_WRITER_PYTHON:-python3}" 2>/dev/null || true)"
    if [ -n "$_stxw_py" ] && [ -x "$(dirname "$_stxw_py")/clew" ]; then
        SCITEX_WRITER_CLEW_BIN="$(dirname "$_stxw_py")/clew"
        export SCITEX_WRITER_CLEW_BIN
    fi
fi
# 2. The clew PROJECT that owns this manuscript. A `create-project` workspace
#    (<project>/.scitex/writer) is its own git repository under the default
#    `child` strategy, so clew started inside it would not see the claims
#    registered at <project>. See scripts/python/clew_project_root.py.
if [ -z "${SCITEX_SESSION_PROJECT_ROOT:-}" ] && [ -n "$_STXW_PROJECT_DIR" ] && [ -d "$_STXW_PROJECT_DIR" ]; then
    _stxw_clew_root="$("${SCITEX_WRITER_PYTHON:-python3}" "$THIS_DIR/../scripts/python/clew_project_root.py" "$_STXW_PROJECT_DIR" 2>/dev/null | tail -n 1 || true)"
    if [ -n "$_stxw_clew_root" ] && [ -d "$_stxw_clew_root" ]; then
        SCITEX_SESSION_PROJECT_ROOT="$_stxw_clew_root"
        export SCITEX_SESSION_PROJECT_ROOT
    fi
fi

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

echo_warn() { echo -e "${YELLOW}WARN: $1${NC}"; }
echo_error_soft() { echo -e "${RED}ERRO: $1${NC}"; }

# Fail loud if yq is missing or broken BEFORE we read any config value. Every
# path below is extracted with `yq`; a silently-failing yq (e.g. a .venv/bin/yq
# whose Python shebang no longer resolves -> "bad interpreter") otherwise yields
# EMPTY paths that cascade into `mkdir ''` / `tee ''` and a cryptic "Failed to
# compile" far from the real cause. One clear error here beats 30 of those.
_require_working_yq() {
    if ! command -v yq &>/dev/null; then
        echo_error "yq not found on PATH -- required to read the YAML config."
        echo_error "  Install it (Go: https://github.com/mikefarah/yq) or add a working yq to PATH."
        exit 1
    fi
    if ! yq --version >/dev/null 2>&1; then
        local _yq_path _yq_err
        _yq_path="$(command -v yq)"
        _yq_err="$(yq --version 2>&1 | head -1)"
        echo_error "yq is present ($_yq_path) but does NOT run: ${_yq_err}"
        echo_error "  Likely a broken interpreter (e.g. a .venv/bin/yq whose Python shebang no longer resolves)."
        echo_error "  Fix: repair/recreate the venv, or put a working yq first on PATH; then re-run."
        exit 1
    fi
}
_require_working_yq

# Resolve dark mode from config BEFORE the load-cache guard, so `theme: dark`
# ALWAYS applies -- even when CONFIG_LOADED is inherited (a cached re-source
# must not silently render the PDF light; dark is an accessibility default).
# Precedence: an already-set SCITEX_WRITER_DARK_MODE (env / CLI flag) wins.
if [ -z "${SCITEX_WRITER_DARK_MODE:-}" ]; then
    _stxw_dt="${1:-${SCITEX_WRITER_DOC_TYPE:-manuscript}}"
    _stxw_cfg="$SCITEX_WRITER_CONFIG_DIR/config_${_stxw_dt}.yaml"
    if [ -f "$_stxw_cfg" ]; then
        _stxw_theme="$(yq -r '.theme' "$_stxw_cfg")"
        case "$_stxw_theme" in
        dark) export SCITEX_WRITER_DARK_MODE=true ;;
        light | null | "") export SCITEX_WRITER_DARK_MODE=false ;;
        *)
            echo_warning "    invalid theme '$_stxw_theme' in $_stxw_cfg (use: light | dark); defaulting to light"
            export SCITEX_WRITER_DARK_MODE=false
            ;;
        esac
    fi
fi

# Skip if already loaded (prevents redundant 4s overhead per load)
if [ "$CONFIG_LOADED" = "true" ]; then
    return 0
fi

# Load version from pyproject.toml (single source of truth)
VERSION_FILE=""
if [ -f "${THIS_DIR}/../VERSION" ]; then
    VERSION_FILE="${THIS_DIR}/../VERSION"
fi

if [ -n "$VERSION_FILE" ] && [ -f "$VERSION_FILE" ]; then
    SCITEX_WRITER_VERSION=$(cat "$VERSION_FILE")
else
    SCITEX_WRITER_VERSION="unknown"
fi
export SCITEX_WRITER_VERSION

# Logging (quiet by default)
CONFIG_LOADED=${CONFIG_LOADED:-false}
if [ "$CONFIG_LOADED" != "true" ] && [ "${SCITEX_LOG_LEVEL:-1}" -ge 2 ]; then
    echo_info "Loading configuration for ${SCITEX_WRITER_VERSION}..."
fi

# Manuscript Type
SCITEX_WRITER_DOC_TYPE="${1:-$SCITEX_WRITER_DOC_TYPE}"
# Exported: a later step of the compile loads this file again, returns at the
# guard above, and still reads the YAML by this name.
export CONFIG_FILE="$SCITEX_WRITER_CONFIG_DIR/config_${SCITEX_WRITER_DOC_TYPE}.yaml"
if [ ! -f "$CONFIG_FILE" ]; then
    echo "ERROR: Config file $CONFIG_FILE not found"
    echo "ERROR: Please check SCITEX_WRITER_DOC_TYPE is set correctly"
    echo "ERROR: (e.g., export SCITEX_WRITER_DOC_TYPE=manuscript # (manuscript, supplementary, or revision))"
    exit
fi

# Main - Use GNU parallel for speed (with fallback to sequential)
if command -v parallel &>/dev/null; then
    # Fast path: Use GNU parallel for truly parallel yq calls
    eval "$(parallel -k --colsep ':' "echo \"export {1}=\\\"\$(yq -r '{2}' '$CONFIG_FILE')\\\"\"" ::: \
        'SCITEX_WRITER_VERBOSE_PDFLATEX:.verbosity.pdflatex' \
        'SCITEX_WRITER_VERBOSE_BIBTEX:.verbosity.bibtex' \
        'SCITEX_WRITER_CITATION_STYLE:.citation.style' \
        'SCITEX_WRITER_ROOT_DIR:.paths.doc_root_dir' \
        'LOG_DIR:.paths.doc_log_dir' \
        'SCITEX_WRITER_GLOBAL_LOG_FILE:.paths.global_log_file' \
        'SCITEX_WRITER_BASE_TEX:.paths.base_tex' \
        'SCITEX_WRITER_COMPILED_TEX:.paths.compiled_tex' \
        'SCITEX_WRITER_COMPILED_PDF:.paths.compiled_pdf' \
        'SCITEX_WRITER_DIFF_TEX:.paths.diff_tex' \
        'SCITEX_WRITER_DIFF_PDF:.paths.diff_pdf' \
        'SCITEX_WRITER_VERSIONS_DIR:.paths.archive_dir' \
        'SCITEX_WRITER_TEXLIVE_APPTAINER_SIF:.paths.texlive_apptainer_sif' \
        'SCITEX_WRITER_MERMAID_APPTAINER_SIF:.paths.mermaid_apptainer_sif' \
        'SCITEX_WRITER_FIGURE_DIR:.figures.dir' \
        'SCITEX_WRITER_FIGURE_CAPTION_MEDIA_DIR:.figures.caption_media_dir' \
        'SCITEX_WRITER_FIGURE_JPG_DIR:.figures.jpg_dir' \
        'SCITEX_WRITER_FIGURE_COMPILED_DIR:.figures.compiled_dir' \
        'SCITEX_WRITER_FIGURE_COMPILED_FILE:.figures.compiled_file' \
        'SCITEX_WRITER_FIGURE_TEMPLATES_DIR:.figures.templates_dir' \
        'SCITEX_WRITER_FIGURE_TEMPLATE_TEX:.figures.template_tex' \
        'SCITEX_WRITER_FIGURE_TEMPLATE_JPG:.figures.template_jpg' \
        'SCITEX_WRITER_FIGURE_TEMPLATE_PPTX:.figures.template_pptx' \
        'SCITEX_WRITER_FIGURE_TEMPLATE_JNT:.figures.template_jnt' \
        'SCITEX_WRITER_FIGURE_MAX_HEIGHT_FRAC:.figures.max_height_frac' \
        'SCITEX_WRITER_TABLE_DIR:.tables.dir' \
        'SCITEX_WRITER_TABLE_CAPTION_MEDIA_DIR:.tables.caption_media_dir' \
        'SCITEX_WRITER_TABLE_COMPILED_DIR:.tables.compiled_dir' \
        'SCITEX_WRITER_TABLE_COMPILED_FILE:.tables.compiled_file' \
        'SCITEX_WRITER_WORDCOUNT_DIR:.misc.wordcount_dir' \
        'SCITEX_WRITER_TREE_TXT:.misc.tree_txt' \
        'SCITEX_WRITER_DARK_BG:.dark_mode.background' \
        'SCITEX_WRITER_DARK_FG:.dark_mode.foreground' \
        'SCITEX_WRITER_DARK_LINK_INTERNAL:.dark_mode.link_internal' \
        'SCITEX_WRITER_DARK_LINK_CITATION:.dark_mode.link_citation' \
        'SCITEX_WRITER_DARK_LINK_URL:.dark_mode.link_url')"
else
    # Fallback: Sequential yq calls (slower but works without GNU parallel)
    echo_warning "    GNU parallel not found - using slower sequential config loading"
    echo_warning "    Install parallel for 5x faster startup: apt install parallel"

    export SCITEX_WRITER_VERBOSE_PDFLATEX="$(yq -r '.verbosity.pdflatex' "$CONFIG_FILE")"
    export SCITEX_WRITER_VERBOSE_BIBTEX="$(yq -r '.verbosity.bibtex' "$CONFIG_FILE")"
    export SCITEX_WRITER_CITATION_STYLE="$(yq -r '.citation.style' "$CONFIG_FILE")"
    export SCITEX_WRITER_ROOT_DIR="$(yq -r '.paths.doc_root_dir' "$CONFIG_FILE")"
    export LOG_DIR="$(yq -r '.paths.doc_log_dir' "$CONFIG_FILE")"
    export SCITEX_WRITER_GLOBAL_LOG_FILE="$(yq -r '.paths.global_log_file' "$CONFIG_FILE")"
    export SCITEX_WRITER_BASE_TEX="$(yq -r '.paths.base_tex' "$CONFIG_FILE")"
    export SCITEX_WRITER_COMPILED_TEX="$(yq -r '.paths.compiled_tex' "$CONFIG_FILE")"
    export SCITEX_WRITER_COMPILED_PDF="$(yq -r '.paths.compiled_pdf' "$CONFIG_FILE")"
    export SCITEX_WRITER_DIFF_TEX="$(yq -r '.paths.diff_tex' "$CONFIG_FILE")"
    export SCITEX_WRITER_DIFF_PDF="$(yq -r '.paths.diff_pdf' "$CONFIG_FILE")"
    export SCITEX_WRITER_VERSIONS_DIR="$(yq -r '.paths.archive_dir' "$CONFIG_FILE")"
    export SCITEX_WRITER_TEXLIVE_APPTAINER_SIF="$(yq -r '.paths.texlive_apptainer_sif' "$CONFIG_FILE")"
    export SCITEX_WRITER_MERMAID_APPTAINER_SIF="$(yq -r '.paths.mermaid_apptainer_sif' "$CONFIG_FILE")"
    export SCITEX_WRITER_FIGURE_DIR="$(yq -r '.figures.dir' "$CONFIG_FILE")"
    export SCITEX_WRITER_FIGURE_CAPTION_MEDIA_DIR="$(yq -r '.figures.caption_media_dir' "$CONFIG_FILE")"
    export SCITEX_WRITER_FIGURE_JPG_DIR="$(yq -r '.figures.jpg_dir' "$CONFIG_FILE")"
    export SCITEX_WRITER_FIGURE_COMPILED_DIR="$(yq -r '.figures.compiled_dir' "$CONFIG_FILE")"
    export SCITEX_WRITER_FIGURE_COMPILED_FILE="$(yq -r '.figures.compiled_file' "$CONFIG_FILE")"
    export SCITEX_WRITER_FIGURE_TEMPLATES_DIR="$(yq -r '.figures.templates_dir' "$CONFIG_FILE")"
    export SCITEX_WRITER_FIGURE_TEMPLATE_TEX="$(yq -r '.figures.template_tex' "$CONFIG_FILE")"
    export SCITEX_WRITER_FIGURE_TEMPLATE_JPG="$(yq -r '.figures.template_jpg' "$CONFIG_FILE")"
    export SCITEX_WRITER_FIGURE_TEMPLATE_PPTX="$(yq -r '.figures.template_pptx' "$CONFIG_FILE")"
    export SCITEX_WRITER_FIGURE_TEMPLATE_JNT="$(yq -r '.figures.template_jnt' "$CONFIG_FILE")"
    export SCITEX_WRITER_FIGURE_MAX_HEIGHT_FRAC="$(yq -r '.figures.max_height_frac' "$CONFIG_FILE")"
    export SCITEX_WRITER_TABLE_DIR="$(yq -r '.tables.dir' "$CONFIG_FILE")"
    export SCITEX_WRITER_TABLE_CAPTION_MEDIA_DIR="$(yq -r '.tables.caption_media_dir' "$CONFIG_FILE")"
    export SCITEX_WRITER_TABLE_COMPILED_DIR="$(yq -r '.tables.compiled_dir' "$CONFIG_FILE")"
    export SCITEX_WRITER_TABLE_COMPILED_FILE="$(yq -r '.tables.compiled_file' "$CONFIG_FILE")"
    export SCITEX_WRITER_WORDCOUNT_DIR="$(yq -r '.misc.wordcount_dir' "$CONFIG_FILE")"
    export SCITEX_WRITER_TREE_TXT="$(yq -r '.misc.tree_txt' "$CONFIG_FILE")"
    export SCITEX_WRITER_DARK_BG="$(yq -r '.dark_mode.background' "$CONFIG_FILE")"
    export SCITEX_WRITER_DARK_FG="$(yq -r '.dark_mode.foreground' "$CONFIG_FILE")"
    export SCITEX_WRITER_DARK_LINK_INTERNAL="$(yq -r '.dark_mode.link_internal' "$CONFIG_FILE")"
    export SCITEX_WRITER_DARK_LINK_CITATION="$(yq -r '.dark_mode.link_citation' "$CONFIG_FILE")"
    export SCITEX_WRITER_DARK_LINK_URL="$(yq -r '.dark_mode.link_url' "$CONFIG_FILE")"
fi

# Fail loud if a critical path came back empty. yq runs fine (probed above), so
# an empty here means the KEY is missing from $CONFIG_FILE -- abort now with the
# offending key rather than letting an empty path reach `mkdir ''` / `tee ''`.
_stxw_missing=""
for _stxw_pair in \
    "paths.doc_root_dir:$SCITEX_WRITER_ROOT_DIR" \
    "paths.doc_log_dir:$LOG_DIR" \
    "paths.compiled_tex:$SCITEX_WRITER_COMPILED_TEX" \
    "paths.compiled_pdf:$SCITEX_WRITER_COMPILED_PDF" \
    "paths.base_tex:$SCITEX_WRITER_BASE_TEX"; do
    _stxw_key="${_stxw_pair%%:*}"
    _stxw_val="${_stxw_pair#*:}"
    if [ -z "$_stxw_val" ] || [ "$_stxw_val" = "null" ]; then
        _stxw_missing="${_stxw_missing} ${_stxw_key}"
    fi
done
if [ -n "$_stxw_missing" ]; then
    echo_error "config $CONFIG_FILE is missing required path key(s):${_stxw_missing}"
    echo_error "  These resolve to empty paths and would break the compile (mkdir/tee on '')."
    echo_error "  Check $CONFIG_FILE has a complete 'paths:' block (compare against the template)."
    exit 1
fi

if [ "$CONFIG_LOADED" != "true" ]; then
    # Only show in verbose mode
    if [ "${SCITEX_LOG_LEVEL:-1}" -ge 2 ]; then
        echo_success "    Configuration loaded: $SCITEX_WRITER_DOC_TYPE (${SCITEX_WRITER_VERSION})"
    fi
    export CONFIG_LOADED=true
fi

# EOF
