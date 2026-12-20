#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Write a registration target PNG: colour ramps, grey wedge, corner marks, 1 px border."""
import struct
import sys
import zlib

path, w, h = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
rows = []
for y in range(h):
    row = bytearray()
    for x in range(w):
        if x == 0 or y == 0 or x == w - 1 or y == h - 1:
            px = (255, 0, 0)                                   # 1 px red border
        elif (x < 60 and y < 60) or (x > w - 61 and y > h - 61):
            px = (0, 0, 0)                                     # corner blocks
        elif y < h // 3:
            v = x * 255 // w
            px = (v, 255 - v, (x * 3 + y) % 256)               # colour ramp
        elif y < 2 * h // 3:
            v = (x * 16 // w) * 17
            px = (v, v, v)                                     # 16-step grey wedge
        else:
            px = (30, 60, 120) if ((x // 50) + (y // 50)) % 2 else (240, 220, 180)
        row += bytes(px)
    rows.append(b"\0" + bytes(row))
chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
with open(path, "wb") as f:
    f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"pHYs", struct.pack(">IIB", 11811, 11811, 1))   # 300 dpi
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 6)) + chunk(b"IEND", b""))
