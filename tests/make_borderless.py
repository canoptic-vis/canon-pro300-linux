#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""4x6 full-bleed test image: edge markers to measure the borderless overhang,
plus photographic content (smooth gradients, grey wedge, skin and sky tones).

Usage: make_borderless.py OUT.pdf LABEL
"""
import math
import sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont

DPI = 300
W, H = 4 * DPI, 6 * DPI
mm = lambda v: round(v / 25.4 * DPI)
label = sys.argv[2] if len(sys.argv) > 2 else ""


def font(size, bold=False):
    try:
        return ImageFont.truetype("/usr/share/fonts/noto/NotoSans-%s.ttf" % ("Bold" if bold else "Regular"), size)
    except OSError:
        return ImageFont.load_default()


# Background: a dusk sky to warm horizon (smooth gradient tests banding)
img = Image.new("RGB", (W, H))
px = img.load()
for y in range(H):
    t = y / H
    top, mid, bot = (25, 40, 95), (120, 110, 170), (250, 170, 110)
    a, b, u = (top, mid, t / 0.6) if t < 0.6 else (mid, bot, (t - 0.6) / 0.4)
    c = tuple(round(a[i] + (b[i] - a[i]) * u) for i in range(3))
    for x in range(W):
        px[x, y] = c
d = ImageDraw.Draw(img)

# Sun and hills
d.ellipse([W * 0.55, H * 0.52, W * 0.85, H * 0.52 + W * 0.30], fill=(255, 225, 160))
img = img.filter(ImageFilter.GaussianBlur(1))
d = ImageDraw.Draw(img)
pts = [(0, H)] + [(x, H * 0.70 - 60 * math.sin(x / 140) - 30 * math.sin(x / 47)) for x in range(0, W + 1, 10)] + [(W, H)]
d.polygon(pts, fill=(40, 55, 45))
pts = [(0, H)] + [(x, H * 0.80 - 40 * math.sin(x / 90 + 1)) for x in range(0, W + 1, 10)] + [(W, H)]
d.polygon(pts, fill=(20, 28, 24))

# Content block: colour and skin patches, grey wedge
y0 = mm(22)
patches = [(0, 255, 255), (255, 0, 255), (255, 255, 0), (255, 0, 0), (0, 200, 0), (0, 60, 255),
           (241, 194, 167), (224, 172, 105), (141, 85, 36)]
pw = (W - 2 * mm(14)) // len(patches)
for i, c in enumerate(patches):
    d.rectangle([mm(14) + i * pw + 3, y0, mm(14) + (i + 1) * pw - 3, y0 + mm(9)], fill=c)
y0 += mm(12)
for i in range(11):
    v = round(255 * i / 10)
    d.rectangle([mm(14) + i * (W - 2 * mm(14)) / 11, y0, mm(14) + (i + 1) * (W - 2 * mm(14)) / 11 - 1, y0 + mm(8)], fill=(v, v, v))
d.text((W // 2, y0 + mm(12)), label, font=font(54, True), fill="white", anchor="mt")

# Edge markers: coloured bands at each edge with ticks every 1 mm (0-6 mm).
# Whatever survives at the paper edge shows how much the overhang cropped.
for side in ("top", "bottom", "left", "right"):
    for k in range(7):
        o = mm(k)
        col = (255, 255, 255) if k % 2 == 0 else (230, 0, 60)
        if side == "top":
            d.rectangle([W // 2 - mm(14), o, W // 2 + mm(14), o + mm(1) - 1], fill=col)
        elif side == "bottom":
            d.rectangle([W // 2 - mm(14), H - o - mm(1), W // 2 + mm(14), H - o - 1], fill=col)
        elif side == "left":
            d.rectangle([o, H // 2 - mm(14), o + mm(1) - 1, H // 2 + mm(14)], fill=col)
        else:
            d.rectangle([W - o - mm(1), H // 2 - mm(14), W - o - 1, H // 2 + mm(14)], fill=col)
f = font(26)
d.text((W // 2, mm(8)), "edge bands: 1 mm each", font=f, fill="white", anchor="mt")

img.save(sys.argv[1], resolution=DPI)
