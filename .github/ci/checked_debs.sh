#!/bin/bash
# checked_debs.sh FOLDER PACKAGE...: remove from FOLDER every .deb that is not
# exactly what apt's signed package lists name for these packages.
#
# For packages kept from an earlier run. apt looks only at the size of a file it
# finds there, not at its checksum.
set -euo pipefail

folder="$1"
shift
mkdir -p "$folder/partial"
nothing="$(mktemp -d)"
mkdir "$nothing/partial"

# With an empty folder apt names all files, each with its checksum.
apt-get -o Dir::Cache::Archives="$nothing" -o Debug::NoLocking=1 \
    -o Acquire::ForceHash=SHA256 install -y --no-install-recommends --print-uris "$@" |
    sed -n "s/^'[^']*' \([^ ]*\) [0-9]* SHA256:\([0-9a-f]\{64\}\)$/\2 \1/p" >"$nothing/wanted"

kept=0 removed=0
for file in "$folder"/*.deb; do
    [ -e "$file" ] || continue
    if grep -qxF "$(sha256sum <"$file" | cut -d' ' -f1) ${file##*/}" "$nothing/wanted"; then
        kept=$((kept + 1))
    else
        rm -f -- "$file"
        removed=$((removed + 1))
    fi
done
echo "$(wc -l <"$nothing/wanted") package files are needed; $kept are here, $removed others removed"
