#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Letter test page for the first real prints: margins, colour, grey, detail.

Usage: make_testpage.py OUT.pdf [LABEL]...   (one page per LABEL; default one unlabelled page)
"""
import sys
from datetime import date
from PIL import Image, ImageDraw, ImageFont

DPI = 300
W, H = int(8.5 * DPI), int(11 * DPI)
mm = lambda v: round(v / 25.4 * DPI)


def page(label):
    global d
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    draw(img, label)
    return img


def font(size, bold=False):
    for f in ("/usr/share/fonts/noto/NotoSans-%s.ttf" % ("Bold" if bold else "Regular"),
              "/usr/share/fonts/TTF/DejaVuSans%s.ttf" % ("-Bold" if bold else "")):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    return ImageFont.load_default()


def draw(img, label):
    # Printer's Letter margins: top 3.0 mm, left 6.4, bottom 5.0, right 6.3.
    L, T, R, B = mm(6.4), mm(3.0), W - mm(6.3), H - mm(5.0)
    d.rectangle([L, T, R - 1, B - 1], outline=(0, 0, 0), width=2)          # edge of printable area
    for i in range(1, 6):                                                    # ruler ticks every 5 mm inward
        o = mm(5 * i)
        d.line([L, T + o, L + mm(3), T + o], fill=0, width=2)
        d.line([L + o, T, L + o, T + mm(3)], fill=0, width=2)

    y = T + mm(14)
    d.text((W // 2, y), "Canon PRO-300 — native Linux driver", font=font(90, True), fill="black", anchor="mt")
    y += 130
    d.text((W // 2, y), "test print · plain paper · Letter · %s" % date.today().isoformat(),
           font=font(44), fill=(70, 70, 70), anchor="mt")

    # Primary/secondary patches + the PRO-300's special inks' targets
    y += 120
    patches = [("C", (0, 255, 255)), ("M", (255, 0, 255)), ("Y", (255, 255, 0)), ("K", (0, 0, 0)),
               ("R", (255, 0, 0)), ("G", (0, 255, 0)), ("B", (0, 0, 255)), ("light C", (150, 230, 255)),
               ("light M", (255, 170, 230)), ("grey", (128, 128, 128))]
    pw = (R - L - mm(20)) // len(patches)
    x0 = L + mm(10)
    for i, (name, rgb) in enumerate(patches):
        d.rectangle([x0 + i * pw + 6, y, x0 + (i + 1) * pw - 6, y + 260], fill=rgb)
        d.text((x0 + i * pw + pw // 2, y + 280), name, font=font(34), fill="black", anchor="mt")

    # Smooth hue ramp
    y += 380
    for x in range(R - L - mm(20)):
        h = x / (R - L - mm(20))
        img_h = Image.new("HSV", (1, 1), (int(h * 255), 255, 255)).convert("RGB").getpixel((0, 0))
        d.line([x0 + x, y, x0 + x, y + 180], fill=img_h)

    # Grey ramp and 21-step wedge
    y += 230
    for x in range(R - L - mm(20)):
        v = int(255 * x / (R - L - mm(20)))
        d.line([x0 + x, y, x0 + x, y + 150], fill=(v, v, v))
    y += 180
    sw = (R - L - mm(20)) / 21
    for i in range(21):
        v = round(255 * i / 20)
        d.rectangle([x0 + i * sw, y, x0 + (i + 1) * sw - 1, y + 150], fill=(v, v, v))
        d.text((x0 + i * sw + sw / 2, y + 165), "%d" % round(100 * i / 20), font=font(24), fill="black", anchor="mt")

    # Fine detail: line pairs and small text
    y += 260
    for k, lw in enumerate((1, 2, 3, 4)):
        bx = x0 + k * mm(48)
        for j in range(0, mm(40), lw * 2):
            d.line([bx + j, y, bx + j, y + mm(25)], fill="black", width=lw)
        d.text((bx, y + mm(27)), "%d px lines @300dpi" % lw, font=font(28), fill="black")
    y += mm(40)
    for s in (16, 20, 26, 34):
        d.text((x0, y), "%d px: The quick brown fox jumps over the lazy dog 0123456789" % s, font=font(s), fill="black")
        y += s + 20

    # Corner marks 2 mm inside the printable area (should all be visible)
    for cx, cy in ((L + mm(2), T + mm(2)), (R - mm(2), T + mm(2)), (L + mm(2), B - mm(2)), (R - mm(2), B - mm(2))):
        d.line([cx - mm(2), cy, cx + mm(2), cy], fill=(255, 0, 0), width=3)
        d.line([cx, cy - mm(2), cx, cy + mm(2)], fill=(255, 0, 0), width=3)

    d.text((W // 2, B - mm(12)), "The black frame is the printer's printable area; red crosses sit 2 mm inside it.",
           font=font(30), fill=(70, 70, 70), anchor="mb")
    if label:
        d.text((W // 2, B - mm(30)), label, font=font(110, True), fill=(200, 0, 60), anchor="mb")


labels = sys.argv[2:] or [""]
pages = [page(l) for l in labels]
pages[0].save(sys.argv[1], resolution=DPI, save_all=True, append_images=pages[1:])
