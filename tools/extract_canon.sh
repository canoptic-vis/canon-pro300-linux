#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Extract the PRO-300 ICC profiles and media database (HMI) from Canon's
# Windows driver installer.  Needs 7z and cabextract.
#
# Usage: extract_canon.sh CANON_INSTALLER.exe OUTDIR
#   -> OUTDIR/icc/*.icc, OUTDIR/hmi/*.hmn|*.hmi1|pop-header.xml
set -euo pipefail

exe=$1 out=$2
for t in 7z cabextract; do
    command -v $t >/dev/null || { echo "$t is required" >&2; exit 1; }
done
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

7z x -y -o"$work/exe" "$exe" >/dev/null
prncm=$(find "$work/exe" -iname '*PrnCm.cab' | head -1)
[ -n "$prncm" ] || { echo "PrnCm.cab not found: is this the PRO-300 Windows driver?" >&2; exit 1; }
cabextract -q -d "$work/prncm" "$prncm"

mkdir -p "$out/icc" "$out/hmi"
find "$work/prncm" -maxdepth 1 -iname '*.icc' -exec cp {} "$out/icc/" \;
hm=$(find "$work/prncm" -iname 'cnmhmgb.cab' | head -1)
[ -n "$hm" ] || { echo "cnmhmgb.cab (media database) not found" >&2; exit 1; }
cabextract -q -d "$out/hmi" "$hm"
# pop-header.xml (paper order / visibility) may sit beside the media files or in the model cab
if [ ! -f "$out/hmi/pop-header.xml" ]; then
    find "$work/exe" -iname '*PRNG6.cab' -print0 | while IFS= read -r -d '' cab; do
        cabextract -q -d "$work/prng6" "$cab" || true
    done
    ph=$(grep -rl --include='*' 'papertype_info' "$work/prncm" "$work/prng6" 2>/dev/null | head -1 || true)
    [ -n "$ph" ] && cp "$ph" "$out/hmi/pop-header.xml"
fi
echo "ICC profiles: $(ls "$out/icc" | wc -l), media files: $(ls "$out/hmi" | grep -c hmi1)"
[ -f "$out/hmi/pop-header.xml" ] || echo "warning: pop-header.xml not found; paper order falls back to id order" >&2
