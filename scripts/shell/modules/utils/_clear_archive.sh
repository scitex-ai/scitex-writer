#!/bin/bash
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.

echo -e "$0 ..."

rm compiled_v* diff_v* -f
mv old .old/old-$(date +%s)

## EOF
