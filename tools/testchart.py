#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Make the standard PRO-300 test chart as a PDF, for any paper size.

Usage: testchart.py SIZE OUT.pdf
  SIZE: 4x6, 5x7, 8x10, 10x12, 11x14, 13x19, Letter, Legal, A4, A3, A3+,
        or WIDTHxHEIGHT in inches (portrait), e.g. 3.5x5

Print it with "fit to page" (the chart has the paper's shape, so nothing is
cropped or letterboxed). It holds:
  * 1 mm edge bands on all four sides: on a borderless print the outermost
    bands are cut off by the overhang, so the count left shows how much was lost
  * colour patches: primaries, secondaries, skin tones, sky, foliage
  * a 21-step grey wedge, plus fine steps in the shadows (0-60) and
    highlights (195-255): note where steps start to separate, to compare
    shadow and highlight detail between settings
  * smooth grey and hue gradients, to show banding
All values are sRGB.
"""
import sys
from datetime import date
from PIL import Image, ImageDraw, ImageFont

DPI = 300
SIZES = {"4x6": (4, 6), "5x7": (5, 7), "8x10": (8, 10), "10x12": (10, 12),
         "11x14": (11, 14), "13x19": (13, 19), "letter": (8.5, 11),
         "legal": (8.5, 14), "a4": (210 / 25.4, 297 / 25.4),
         "a3": (297 / 25.4, 420 / 25.4), "a3+": (329 / 25.4, 483 / 25.4)}

PATCHES = [  # name, sRGB
    ("red", (255, 0, 0)), ("green", (0, 255, 0)), ("blue", (0, 0, 255)),
    ("cyan", (0, 255, 255)), ("magenta", (255, 0, 255)), ("yellow", (255, 255, 0)),
    ("skin 1", (255, 224, 196)), ("skin 2", (234, 192, 160)), ("skin 3", (198, 145, 108)),
    ("skin 4", (160, 106, 72)), ("skin 5", (110, 70, 48)), ("skin 6", (68, 44, 32)),
    ("sky", (110, 160, 220)), ("foliage", (80, 110, 50)), ("orange", (240, 130, 30)),
    ("purple", (110, 60, 150)), ("neutral 50", (119, 119, 119)), ("white", (255, 255, 255)),
]


def font(size, bold=False):
    for f in ("/usr/share/fonts/noto/NotoSans-%s.ttf" % ("Bold" if bold else "Regular"),
              "/usr/share/fonts/truetype/noto/NotoSans-%s.ttf" % ("Bold" if bold else "Regular"),
              "/usr/share/fonts/TTF/DejaVuSans%s.ttf" % ("-Bold" if bold else ""),
              "/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf" % ("-Bold" if bold else "")):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def chart(w_in, h_in, label):
    W, H = round(w_in * DPI), round(h_in * DPI)
    mm = lambda v: round(v / 25.4 * DPI)
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    u = min(W, H) / 1200          # layout unit: 1 at 4 inches wide

    # Edge bands: alternating red/white 1 mm stripes, 6 mm deep, on every side
    for i in range(6):
        c = (220, 30, 30) if i % 2 == 0 else (255, 255, 255)
        o = mm(i)
        d.rectangle([o, o, W - 1 - o, H - 1 - o], outline=c, width=mm(1))
    M = mm(10)                    # content margin inside the bands
    x0, x1 = M, W - M
    cw = x1 - x0

    y = M
    d.text((W // 2, y), "PRO-300 test chart", font=font(round(60 * u), True), fill="black", anchor="mt")
    y += round(80 * u)
    d.text((W // 2, y), "%s  ·  %s" % (label, date.today().isoformat()),
           font=font(round(30 * u)), fill=(60, 60, 60), anchor="mt")
    y += round(60 * u)

    # Colour patches, 6 per row
    cols, rows = 6, (len(PATCHES) + 5) // 6
    pw = cw / cols
    ph = min(pw * 0.8, H * 0.07)
    f = font(round(20 * u))
    for i, (name, rgb) in enumerate(PATCHES):
        r, c = divmod(i, cols)
        px, py = x0 + c * pw, y + r * (ph + 30 * u)
        d.rectangle([px + 4 * u, py, px + pw - 4 * u, py + ph], fill=rgb, outline=(200, 200, 200))
        d.text((px + pw / 2, py + ph + 3 * u), name, font=f, fill="black", anchor="mt")
    y += rows * (ph + 30 * u) + 20 * u

    def wedge(values, top, height, label_every=1):
        sw = cw / len(values)
        for i, v in enumerate(values):
            d.rectangle([x0 + i * sw, top, x0 + (i + 1) * sw, top + height], fill=(v, v, v))
            if i % label_every == 0:
                d.text((x0 + i * sw + sw / 2, top + height + 3 * u), str(v), font=f, fill="black", anchor="mt")
        return top + height + 30 * u

    bh = H * 0.045
    d.text((x0, y), "grey wedge, 0-255 in 21 steps", font=f, fill="black"); y += 26 * u
    y = wedge([round(255 * i / 20) for i in range(21)], y, bh, 2)
    d.text((x0, y), "shadow detail 0-60 (the darkest steps merge on most papers)", font=f, fill="black"); y += 26 * u
    y = wedge(list(range(0, 64, 4)), y, bh)
    d.text((x0, y), "highlight detail 195-255 (the lightest steps merge into paper white)", font=f, fill="black"); y += 26 * u
    y = wedge(list(range(195, 256, 4)), y, bh)

    # Smooth gradients for banding
    gh = H * 0.04
    d.text((x0, y), "smooth grey (look for bands)", font=f, fill="black"); y += 26 * u
    for x in range(round(cw)):
        v = round(255 * x / (cw - 1))
        d.line([x0 + x, y, x0 + x, y + gh], fill=(v, v, v))
    y += gh + 14 * u
    d.text((x0, y), "smooth hue", font=f, fill="black"); y += 26 * u
    hue = Image.new("HSV", (round(cw), 1))
    hue.putdata([(round(255 * x / cw), 255, 255) for x in range(round(cw))])
    img.paste(hue.convert("RGB").resize((round(cw), round(gh))), (round(x0), round(y)))
    y += gh + 14 * u
    d.text((x0, y), "sky gradient", font=f, fill="black"); y += 26 * u
    for x in range(round(cw)):
        t = x / (cw - 1)
        d.line([x0 + x, y, x0 + x, y + gh], fill=(round(40 + 180 * t), round(80 + 150 * t), round(160 + 90 * t)))
    y += gh + 14 * u

    # Fine detail
    if y + 60 * u < H - M:
        lw = max(1, round(u))
        for j in range(0, round(cw / 3), lw * 2):
            d.line([x0 + j, y, x0 + j, y + 40 * u], fill="black", width=lw)
        d.text((x0 + cw / 3 + 20 * u, y), "1 px lines at 300 dpi; small text 0123456789",
               font=font(max(10, round(16 * u))), fill="black")
    return img


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    key = sys.argv[1].lower()
    if key in SIZES:
        w, h = SIZES[key]
    else:
        try:
            w, h = (float(v) for v in key.split("x"))
        except ValueError:
            sys.exit("unknown size %r\n%s" % (sys.argv[1], __doc__))
    chart(w, h, sys.argv[1]).save(sys.argv[2], resolution=DPI)


if __name__ == "__main__":
    main()
