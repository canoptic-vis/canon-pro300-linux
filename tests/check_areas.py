#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check every *CNPaperSize in the PPD against the printer's printarea report."""
import re
import sys

cap = open(sys.argv[1], encoding="utf-8").read()
ppd = open(sys.argv[2], encoding="utf-8").read()
ext = dict(re.findall(r'\*CNBorderlessExtension (\d): "([^"]*)"', ppd))
area = {(k, cid): tuple(map(int, v.split(","))) for k, cid, v in
        re.findall(r'<ivec:(printarea_border|printarea_borderless) papersize="([^"]+)">([^<]+)<', cap)}
checked = bad = 0
for kw, cid, w, h, t, l, b, r, kind in re.findall(
        r'\*CNPaperSize (\S+): "(\S+) (\d+) (\d+) (-?\d+) (-?\d+) (-?\d+) (-?\d+) (\w+)"', ppd):
    w, h, t, l, b, r = map(int, (w, h, t, l, b, r))
    if kind == "borderless":
        t, l, b, r = map(int, ext["3"].split(","))   # the printer reports the largest overhang
    got = ((w - l - r) * 600 // 2540, (h - t - b) * 600 // 2540)
    key = ("printarea_borderless" if kind == "borderless" else "printarea_border", cid)
    if key in area:
        checked += 1
        if area[key] != got:
            bad += 1
            print("    %s: driver %s, printer %s" % (kw, got, area[key]))
print("    %d sizes checked against the printer, %d mismatches" % (checked, bad))
sys.exit(1 if bad or not checked else 0)
