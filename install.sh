#!/bin/bash
# Build, install and set up the Canon PRO-300 driver.
#
#   ./install.sh [--canon-exe PATH] [--host HOST] [--queue NAME] [--no-queue]
#
# --canon-exe  Canon's PRO-300 Windows driver installer (download it from
#              Canon). The paper list and ICC profiles are extracted from it.
#              Needed on the first install; later runs reuse data/media.json.
# --host       printer address (default: found with avahi-browse)
# --queue      CUPS queue name (default: Canon_PRO-300)
#
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
cd "$(dirname "$0")"

EXE="" HOST="" QUEUE="Canon_PRO-300" MKQUEUE=1
while [ $# -gt 0 ]; do
    case $1 in
        --canon-exe) EXE=$2; shift 2 ;;
        --host) HOST=$2; shift 2 ;;
        --queue) QUEUE=$2; shift 2 ;;
        --no-queue) MKQUEUE=0; shift ;;
        -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
        *) echo "unknown option $1" >&2; exit 1 ;;
    esac
done

need() { command -v "$1" >/dev/null || { echo "missing: $1 ($2)" >&2; exit 1; }; }
need cc "gcc or clang"
need pkg-config pkgconf
need python3 python
need cupstestppd "cups"
pkg-config --exists cups || { echo "missing CUPS development files (libcups)" >&2; exit 1; }

if [ -n "$EXE" ]; then
    need 7z "7zip"
    need cabextract "cabextract"
    echo "== extracting Canon's media database and ICC profiles from $EXE"
    make -s canon-data CANON_EXE="$EXE"
elif [ ! -f data/media.json ]; then
    echo "First install needs Canon's PRO-300 Windows driver installer (free from" >&2
    echo "Canon's support site), for the paper list and ICC profiles:" >&2
    echo "  ./install.sh --canon-exe ~/Downloads/pd__-win-pro_300-1_02-ea34_2.exe" >&2
    exit 1
fi

echo "== building"
make -s all

PPDFILE=$(make -s -f Makefile -f - print-ppddir <<<'print-ppddir: ; @echo $(PPDDIR)')/canon-pro300.ppd

echo "== installing (sudo)"
sudo make -s install

if [ "$MKQUEUE" = 1 ]; then
    if [ -z "$HOST" ]; then
        HOST=$(PRO300_LIBDIR=src src/backend/canonpro300 | sed -n 's|^network canonpro300://\([^ ]*\) .*|\1|p' | head -1)
    fi
    if [ -z "$HOST" ]; then
        echo "No PRO-300 found on the network; add a queue later with:"
        echo "  sudo lpadmin -p $QUEUE -E -v canonpro300://PRINTER-ADDRESS -P $PPDFILE"
        exit 0
    fi
    echo "== creating queue $QUEUE for canonpro300://$HOST"
    # -P with the installed file: the -m model name differs between distros
    sudo lpadmin -p "$QUEUE" -E -v "canonpro300://$HOST" -P "$PPDFILE" \
        -D "Canon PRO-300" -L "native IVEC driver" -o printer-error-policy=retry-current-job
    echo "Done. Try:  lp -d $QUEUE -o media=4x6.Fullbleed -o MediaType=PhotoPaperProLuster photo.jpg"
    echo "            pro300-maint status"
fi
