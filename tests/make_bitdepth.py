#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Writes a 16-bit RGB CUPS raster (uncompressed RaS3) for a borderless 4x6
page at 600 dpi: pairs of shallow gradients, the upper strip of each pair
rounded to 8-bit steps, the lower one at full 16-bit precision.  If the printer
uses the extra depth, the lower strips print visibly smoother.

Usage: make_bitdepth.py OUT.ras
"""
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, DPI = 2485, 3709, 600          # PRO-300 borderless 4x6 printarea (Medium overhang) at 600 dpi
PAIRS = [  # label, colour at left, colour at right (sRGB 0..1)
    ("dark grey", (0.04, 0.04, 0.04), (0.16, 0.16, 0.16)),
    ("night sky", (0.08, 0.11, 0.28), (0.14, 0.19, 0.40)),
    ("skin", (0.80, 0.62, 0.52), (0.90, 0.72, 0.60)),
    ("highlight", (0.86, 0.86, 0.86), (0.96, 0.96, 0.96)),
]

img = np.ones((H, W, 3), dtype=np.float64)
labels = Image.new("L", (W, H), 0)
d = ImageDraw.Draw(labels)
try:
    f = ImageFont.truetype("/usr/share/fonts/noto/NotoSans-Bold.ttf", 56)
    fs = ImageFont.truetype("/usr/share/fonts/noto/NotoSans-Regular.ttf", 44)
except OSError:
    f = fs = ImageFont.load_default()

d.text((W // 2, 150), "8-BIT vs 16-BIT", font=f, fill=255, anchor="mm")
d.text((W // 2, 230), "upper strip of each pair: 8-bit steps; lower: 16-bit", font=fs, fill=255, anchor="mm")
margin, strip, gap, y = 160, 300, 40, 330
t = np.linspace(0.0, 1.0, W - 2 * margin)
for name, a, b in PAIRS:
    d.text((margin, y + 10), name, font=fs, fill=255, anchor="lt")
    y += 70
    ramp = np.stack([a[i] + (b[i] - a[i]) * t for i in range(3)], axis=-1)
    for k, (tag, data) in enumerate((("8", np.round(ramp * 255) / 255), ("16", ramp))):
        img[y:y + strip, margin:W - margin] = data
        d.text((margin - 20, y + strip // 2), tag, font=fs, fill=255, anchor="rm")
        y += strip + (8 if k == 0 else gap)
img[np.array(labels) > 127] = 0.0      # labels in black

pix = np.round(img * 65535).astype(">u2")   # RaS3: big-endian samples

hdr = bytearray(1796)
def put(off, fmt, *v):
    struct.pack_into(">" + fmt, hdr, off, *v)
hdr[0:9] = b"PwgRaster"[:9]
hdr[1732:1745] = b"4x6.Fullbleed"
put(276, "II", DPI, DPI)               # HWResolution
put(340, "I", 1)                       # NumCopies
put(352, "II", 288, 432)               # PageSize (points)
put(372, "IIIIIIIIII", W, H, 0, 16, 48, W * 6, 0, 19, 0, 0)  # width..compression,rowcount
put(420, "I", 3)                       # cupsNumColors
put(428, "ff", 288.0, 432.0)           # cupsPageSize
put(436, "ffff", 0.0, 0.0, 288.0, 432.0)  # cupsImagingBBox
with open(sys.argv[1], "wb") as fp:
    fp.write(b"RaS3" + bytes(hdr) + pix.tobytes())
