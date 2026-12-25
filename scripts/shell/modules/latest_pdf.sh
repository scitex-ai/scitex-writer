#!/bin/bash
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: ./scripts/shell/modules/latest_pdf.sh

# <doc>-latest.pdf always shows the PDF that was just made. It used to look for
# the newest archive by its old name (<doc>_v007.pdf) and showed a PDF of the
# time when archives were still called that.
link_latest_pdf() {
    local pdf_file="$1"
    local latest_path
    latest_path="$(dirname "$pdf_file")/$(basename "$pdf_file" .pdf)-latest.pdf"
    ln -sfn "$(basename "$pdf_file")" "$latest_path"
    echo "$latest_path"
}
