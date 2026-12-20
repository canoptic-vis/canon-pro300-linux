#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare two decoded pages: same size, and the content's bounding box lines up."""
import struct
import sys
import zlib


def load(path):
    d = open(path, "rb").read()
    w, h = struct.unpack(">II", d[16:24])
    idat = b""
    p = 8
    while p < len(d):
        n, = struct.unpack(">I", d[p:p + 4])
        t = d[p + 4:p + 8]
        if t == b"IDAT":
            idat += d[p + 8:p + 8 + n]
        p += 12 + n
    raw = zlib.decompress(idat)
    return w, h, raw


def bbox(w, h, raw):
    stride = w * 3 + 1
    xs, ys = [], []
    for y in range(0, h, 2):
        line = raw[y * stride + 1:(y + 1) * stride]
        dark = [x for x in range(0, w, 2) if sum(line[x * 3:x * 3 + 3]) < 600]
        if dark:
            xs += [dark[0], dark[-1]]
            ys.append(y)
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


a, b = load(sys.argv[1]), load(sys.argv[2])
if a[:2] != b[:2]:
    print("    sizes differ: %s vs %s" % (a[:2], b[:2]))
    sys.exit(1)
ba, bb = bbox(*a), bbox(*b)
diff = max(abs(p - q) for p, q in zip(ba, bb))
print("    content box %s vs %s (max offset %d px)" % (ba, bb, diff))
sys.exit(0 if diff <= 6 else 1)
