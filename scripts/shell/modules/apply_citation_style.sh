#!/bin/bash
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# Timestamp: "2025-11-08 10:42:00 (ywatanabe)"
# File: ./scripts/shell/modules/apply_citation_style.sh

# ============================================================================
# Apply Citation Style from Config to LaTeX Bibliography File
# ============================================================================
# This script reads the citation style from SCITEX_WRITER_CITATION_STYLE environment
# variable and updates the bibliography.tex file to use that style.
#
# Usage:
#   source config/load_config.sh
#   ./scripts/shell/modules/apply_citation_style.sh
#
# Or call it from compilation scripts after loading config
# ============================================================================

set -euo pipefail

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo_success() { echo -e "${GREEN}SUCC: $1${NC}"; }
echo_warning() { echo -e "${YELLOW}WARN: $1${NC}"; }
echo_error() {
    echo -e "${RED}ERRO: $1${NC}"
    exit 1
}

# Check if SCITEX_WRITER_CITATION_STYLE is set
if [ -z "${SCITEX_WRITER_CITATION_STYLE:-}" ]; then
    echo_warning "SCITEX_WRITER_CITATION_STYLE not set, skipping citation style update"
    echo_warning "Using default style in 00_shared/latex_styles/bibliography.tex"
    echo_warning "→ Fix (if you want a different style): add to config/config_manuscript.yaml:"
    echo_warning "      citation_style: \"nature\"    # or ieee, apa, unsrtnat, etc."
    echo_warning "→ Why: journals have required styles (Nature = \"nature\", IEEE = \"ieee\");"
    echo_warning "       running the wrong style means reformatting at the submission stage."
    exit 0
fi

# Path to bibliography file
BIBLIOGRAPHY_FILE="./00_shared/latex_styles/bibliography.tex"

if [ ! -f "$BIBLIOGRAPHY_FILE" ]; then
    echo_error "Bibliography file not found: $BIBLIOGRAPHY_FILE"
fi

# Current style
CURRENT_STYLE=$(grep '^\\bibliographystyle' "$BIBLIOGRAPHY_FILE" | sed 's/\\bibliographystyle{\(.*\)}/\1/')

if [ "$CURRENT_STYLE" = "$SCITEX_WRITER_CITATION_STYLE" ]; then
    echo_success "Citation style already set to: $SCITEX_WRITER_CITATION_STYLE"
    exit 0
fi

# Create backup
BACKUP_FILE="${BIBLIOGRAPHY_FILE}.bak"
cp "$BIBLIOGRAPHY_FILE" "$BACKUP_FILE"

# Update the bibliography style
# This will comment out the current active style and uncomment the target style
# If target style is not in the file, it will add it

# Every active style becomes a comment; the first line that names the wanted
# one is used, else a new line follows line 20 (after the OPTION 1 header).
# The name is compared as text, never as a pattern.
STYLE_LINE="\\bibliographystyle{${SCITEX_WRITER_CITATION_STYLE}}"
export STYLE_LINE
awk '
    BEGIN { want = ENVIRON["STYLE_LINE"] }
    { line[NR] = ($0 ~ /^\\bibliographystyle/) ? "% " $0 : $0 }
    !at && index(line[NR], "% " want) == 1 { at = NR }
    END {
        for (i = 1; i <= NR; i++) {
            print (i == at) ? substr(line[i], 3) : line[i]
            if (!at && (i == 20 || (NR < 20 && i == NR))) print want
        }
    }' "$BACKUP_FILE" >"$BIBLIOGRAPHY_FILE"
echo_success "Updated citation style to: $SCITEX_WRITER_CITATION_STYLE"

echo_success "Citation style changed: $CURRENT_STYLE → $SCITEX_WRITER_CITATION_STYLE"
echo_success "Backup saved to: $BACKUP_FILE"

# EOF
