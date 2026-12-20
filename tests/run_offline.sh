#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Offline tests for the PRO-300 driver: no printer, no root, no paper.
#
#  1. PPD passes cupstestppd (apart from filters not yet installed).
#  2. Every page size gives exactly the printable area the printer reports.
#  3. Real CUPS rasterizers (pdftoraster via a PDF, imagetoraster via a PNG)
#     feed rastertocanonpro300 for a set of size / paper / mode combinations,
#     and the job stream decodes cleanly (tools/parse_job.py).
#  4. Bordered output from pdftoraster and imagetoraster is pixel-aligned.
#  5. Maintenance command filter output decodes cleanly.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
PPD=$ROOT/ppd/canon-pro300.ppd
FILTER=$ROOT/src/filter/rastertocanonpro300
PARSE="python3 -I $ROOT/tools/parse_job.py"
export PRO300_LIBDIR=$ROOT/src
W=$(mktemp -d "${TMPDIR:-/tmp}/pro300-test.XXXXXX")
trap 'rm -rf "$W"' EXIT
pass=0 fail=0
ok()  { echo "  ok   $*"; pass=$((pass+1)); }
bad() { echo "  FAIL $*"; fail=$((fail+1)); }

if [ ! -f "$ROOT/data/media.json" ]; then
    echo "data/media.json is missing: run make canon-data CANON_EXE=/path/to/Canon's PRO-300 installer first" >&2
    exit 1
fi

echo "== build"
make -C "$ROOT" -s filter >/dev/null
python3 -I "$ROOT/ppd/gen_ppd.py" "$ROOT/research/pro300-capability-print.xml" "$ROOT/data/media.json" > "$PPD"

echo "== PPD"
if cupstestppd -W translations "$PPD" 2>&1 | grep FAIL | grep -v 'Missing cupsFilter\|: FAIL$' >"$W/ppd.txt"; then
    bad "cupstestppd: $(head -3 "$W/ppd.txt")"
else
    ok "cupstestppd (only uninstalled-filter failures)"
fi

echo "== printable areas"
if python3 -I "$ROOT/tests/check_areas.py" "$ROOT/research/pro300-capability-print.xml" "$PPD"; then
    ok "all sizes match the printer's printarea"
else
    bad "printable area mismatch"
fi

echo "== test images"
python3 -I "$ROOT/tests/make_target.py" "$W/target.png" 1800 2700
if command -v magick >/dev/null; then magick "$W/target.png" "$W/target.pdf"; else convert "$W/target.png" "$W/target.pdf"; fi

run() {  # name input options...
    local name=$1 input=$2; shift 2
    local opts=() spec="$*"
    for kv in "$@"; do opts+=(-o "$kv"); done
    if ! cupsfilter -p "$PPD" -m application/vnd.cups-raster "${opts[@]}" "$input" >"$W/$name.ras" 2>"$W/$name.cf.log"; then
        bad "$name: rasterize"; return
    fi
    if ! PPD=$PPD "$FILTER" 1 test "$name" 1 "$spec" "$W/$name.ras" >"$W/$name.bin" 2>"$W/$name.log"; then
        bad "$name: filter ($(grep ERROR "$W/$name.log" | head -1))"; return
    fi
    if $PARSE "$W/$name.bin" --save "$W/$name" >"$W/$name.parse" 2>&1; then
        ok "$name: $(grep -o 'page 1: [0-9x]*' "$W/$name.parse") $(grep -o 'papersize=[^ ]*' "$W/$name.parse") $(grep -o 'printcolormode=[^ ]*' "$W/$name.parse")"
    else
        bad "$name: $(tail -1 "$W/$name.parse")"
    fi
}

echo "== jobs"
run letter-plain       "$W/target.pdf" PageSize=Letter MediaType=PlainPaper
run letter-draft       "$W/target.pdf" PageSize=Letter MediaType=PlainPaper cupsPrintQuality=Draft
run 4x6-bl-luster      "$W/target.png" PageSize=4x6.Fullbleed MediaType=PhotoPaperProLuster
run 5x7-glossy         "$W/target.pdf" PageSize=5x7 MediaType=PhotoPaperPlusGlossyIIA InputSlot=RearTray
run 5x7-glossy-png     "$W/target.png" PageSize=5x7 MediaType=PhotoPaperPlusGlossyIIA InputSlot=RearTray
run a3plus-bl-platinum "$W/target.pdf" PageSize=329x483mm.Fullbleed MediaType=PhotoPaperProPlatinum CNBorderlessExtent=1
run a4-fineart         "$W/target.pdf" PageSize=A4.FineArt MediaType=PremiumFineArtRough InputSlot=ManualFeed
run 8x10-mono-warm     "$W/target.pdf" PageSize=8x10 MediaType=PhotoPaperProLuster ColorModel=Gray CNMonoTone=Warm CNToneX=20
run letter-adjust      "$W/target.pdf" PageSize=Letter MediaType=PhotoPaperProPlatinum CNCyan=-10 CNContrast=10 CNColorProcessing=pro
run plain-mono-warm    "$W/target.pdf" PageSize=Letter MediaType=PlainPaper ColorModel=Gray CNMonoTone=Warm CNToneX=40
run 4x6-warm-preset    "$W/target.pdf" PageSize=4x6.Fullbleed MediaType=PhotoPaperPlusGlossyIIA ColorModel=Gray CNMonoTone=Warm
run fineart-tray       "$W/target.pdf" PageSize=Letter.FineArt MediaType=PremiumFineArtRough
run 4x6-large-refused "$W/target.pdf" PageSize=4x6.Fullbleed MediaType=PhotoPaperPlusGlossyIIA CNBorderlessExtent=3
run custom-size        "$W/target.pdf" PageSize=Custom.300x400 MediaType=PlainPaper

echo "== expected settings"
expect() {  # name pattern...
    local name=$1; shift
    for pat in "$@"; do
        grep -q -- "$pat" "$W/$name.parse" 2>/dev/null || { bad "$name: expected '$pat'"; return; }
    done
    ok "$name: $*"
}
expect letter-plain       "page 1: 4800x6411" "custom_papertype=custom-media-type-canon-00000000-0000-0000-0000-000000000044" "borderlessprint=OFF"
expect letter-draft       "page 1: 2400x3205 @(300, 300)" "printquality=4"
expect 4x6-bl-luster      "page 1: 2485x3709" "borderlessprint=ON" "printarea_left=-180" "printarea_height=15704" "inputbin=inputbin_p1" "printcolormode_intent=pro" "000000002005"
expect a3plus-bl-platinum "printarea_left=-100" "papersize=custom_canon_329x483mm"
expect a4-fineart         "papersize=custom_canon_210x297mm_blank25mm" "page 1: 4800x5834" "inputbin=inputbin_p2"
expect 8x10-mono-warm     "printcolormode=monochrome" "printcolormode_intent=mono" "color_adjustment tone_x=20" "cs=18"
expect letter-adjust      "printcolormode_intent=pro" "color_adjustment cyan=-10" "color_adjustment contrast=10"
expect plain-mono-warm   "printcolormode=monochrome" "cs=18"
if ! grep -q "tone_x=0" "$W/plain-mono-warm.parse"; then bad "plain-mono-warm: tone sent on plain paper"; else ok "plain-mono-warm: no tone adjustment on plain paper"; fi
expect 4x6-warm-preset   "printcolormode=monochrome" "color_adjustment tone_x=30" "color_adjustment tone_y=0"
expect fineart-tray      "inputbin=inputbin_p2" "printarea_top=2500"
expect 4x6-large-refused "page 1: 2485x3709" "printarea_left=-180" "printarea_top=-130"
expect custom-size        "papersize=UserDefinitionSize" "papersize_custom_width=10583"

echo "== alignment (pdftoraster vs imagetoraster, bordered 5x7)"
if [ -f "$W/5x7-glossy/page1.png" ] && [ -f "$W/5x7-glossy-png/page1.png" ]; then
    if python3 -I "$ROOT/tests/compare_pages.py" "$W/5x7-glossy/page1.png" "$W/5x7-glossy-png/page1.png"; then
        ok "both rasterizers place the image identically"
    else
        bad "placement differs between rasterizers"
    fi
fi

echo "== 16-bit"
python3 "$ROOT/tests/make_bitdepth.py" "$W/bd.ras"
if PRO300_ALLOW16=1 PPD="$PPD" "$ROOT/src/filter/rastertocanonpro300" 1 u t 1 \
     "PageSize=4x6.Fullbleed MediaType=PhotoPaperPlusGlossyIIA cupsPrintQuality=High CNBorderlessExtent=2" \
     "$W/bd.ras" >"$W/bd.bin" 2>"$W/bd.log" &&
   python3 - "$ROOT/tools" "$W/bd.bin" "$W/bd.ras" <<'PY'
import re, sys, numpy as np
sys.path.insert(0, sys.argv[1]); import parse_job
d = open(sys.argv[2], "rb").read()
m = re.search(rb"<ivec:datasize>(\d+)</ivec:datasize>.*?</cmd>", d, re.S)
hdr, pix = parse_job.pwg_decode(d[m.end():m.end() + int(m.group(1))])
assert hdr["bpc"] == 16, hdr["bpc"]
out = np.frombuffer(pix, ">u2")
src = np.frombuffer(open(sys.argv[3], "rb").read()[1800:], ">u2")
assert out.size == src.size and (out == src).all(), "16-bit samples changed"
PY
then ok "16-bit RGB passes through bit-exact (PRO300_ALLOW16)"; else bad "16-bit RGB pass-through"; fi
if PPD="$PPD" "$ROOT/src/filter/rastertocanonpro300" 1 u t 1 "PageSize=4x6.Fullbleed" \
     "$W/bd.ras" 2>/dev/null | $PARSE /dev/stdin | grep -q "3 colors, 8-bit"; then
    ok "16-bit input reduced to 8-bit by default"; else bad "16-bit to 8-bit"; fi

echo "== maintenance"
printf '#CUPS-COMMAND\nClean all\n' | "$ROOT/src/filter/commandtocanonpro300" 1 u t 1 "" >"$W/clean.bin"
$PARSE "$W/clean.bin" | grep -q 'Cleaning' && ok "Clean all" || bad "Clean all"
printf '#CUPS-COMMAND\nPrintSelfTestPage\n' | "$ROOT/src/filter/commandtocanonpro300" 1 u t 1 "" >"$W/nozzle.bin"
$PARSE "$W/nozzle.bin" | grep -q 'nozzle_check' && ok "PrintSelfTestPage" || bad "PrintSelfTestPage"

echo
echo "$pass passed, $fail failed"
[ "$fail" -eq 0 ]
