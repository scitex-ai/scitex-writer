#!/bin/bash
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/shell/modules/print_image.sh
#
# print_image.sh TOOL VARIABLE [SETTING]: the container image a compile uses,
# for Python (scitex_writer/_utils/_latexmk.py), so that both take the same one.
# In this order: the image VARIABLE names; SETTING, from the project's settings;
# ~/.scitex/writer/containers/TOOL.sif.
#
# The image is the only text on stdout; what there is to say goes to stderr.
# Returns 1 when there is no image, 2 when SETTING cannot be used.

tool="$1" variable="$2" setting="${3:-}"
modules="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo_info() { echo "$1" >&2; }
echo_warning() { echo "$1" >&2; }
echo_error() { echo "$1" >&2; }

# shellcheck source=/dev/null
source "$modules/confine.src"
# shellcheck source=/dev/null
source "$modules/settings.src"
# shellcheck source=/dev/null
source "$modules/container_runtime.src"

# Inside a compile the settings are read already, and VARIABLE is the answer.
if [ "${CONFIG_LOADED:-}" != true ]; then
    if ! _stxw_setting_fits image "$setting"; then
        echo_error "the image in the project's settings is not usable: $setting"
        exit 2
    fi
    stxw_take_image "$variable" "$setting"
fi
_writer_resolve_sif "$tool" "$variable" || exit 1
printf '%s\n' "${!variable}"

# EOF
