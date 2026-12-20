#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Decode a PRO-300 job stream (what rastertocanonpro300 writes) for checking.

Splits the stream into IVEC commands, checks each is well-formed XML, follows
SendData datasize into the PWG raster, decodes every page and optionally saves
it as PNG/PGM (needs nothing beyond the standard library).

Usage: parse_job.py JOBFILE [--save DIR]
"""
import os
import re
import struct
import sys
import xml.etree.ElementTree as ET
import zlib

NS = {"ivec": "http://www.canon.com/ns/cmd/2008/07/common/",
      "vcn": "http://www.canon.com/ns/cmd/2008/07/canon/"}


def pwg_decode(data):
    """Return (header dict, pixel bytes) for a single-page PWG raster."""
    if data[:4] != b"RaS2":
        raise ValueError("bad PWG sync word %r" % data[:4])
    h = data[4:4 + 1796]
    u32 = lambda off: struct.unpack(">I", h[off:off + 4])[0]
    hdr = {
        "MediaClass": h[0:64].split(b"\0")[0].decode(),
        "MediaType": h[128:192].split(b"\0")[0].decode(),
        "HWResolution": (u32(276), u32(280)),
        "PageSize": (u32(352), u32(356)),
        "width": u32(372), "height": u32(376),
        "bpc": u32(384), "bpp": u32(388), "bpl": u32(392),
        "order": u32(396), "colorspace": u32(400), "numcolors": u32(420),
        "TotalPageCount": u32(452),
        "ImageBox": tuple(u32(452 + 4 * i) for i in range(3, 7)),
        "AlternatePrimary": u32(452 + 28),
        "PageSizeName": h[1732:1796].split(b"\0")[0].decode(),
    }
    # RLE unit is one pixel: bpp/8 bytes (6 for 16-bit RGB); 16-bit samples are big-endian
    w, ht, bpl, nc = hdr["width"], hdr["height"], hdr["bpl"], hdr["bpp"] // 8
    p = 4 + 1796
    out = bytearray()
    rows = 0
    while rows < ht:
        rep = data[p] + 1
        p += 1
        line = bytearray()
        while len(line) < bpl:
            n = data[p]
            p += 1
            if n < 128:
                line += data[p:p + nc] * (n + 1)
                p += nc
            else:
                cnt = (257 - n) * nc
                line += data[p:p + cnt]
                p += cnt
        if len(line) != bpl:
            raise ValueError("line length %d != %d at row %d" % (len(line), bpl, rows))
        out += bytes(line) * rep
        rows += rep
    if p != len(data):
        raise ValueError("%d trailing bytes after page" % (len(data) - p))
    return hdr, bytes(out)


def save_png(path, w, h, nc, pix, bpc=8):
    """nc is bytes per pixel; 16-bit PWG samples are big-endian, as PNG wants."""
    ch = nc // (bpc // 8)
    raw = b"".join(b"\0" + pix[y * w * nc:(y + 1) * w * nc] for y in range(h))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, bpc, 2 if ch == 3 else 0, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    open(path, "wb").write(png)


def main():
    data = open(sys.argv[1], "rb").read()
    save = sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == "--save" else None
    pos, pages, ops = 0, 0, []
    while pos < len(data):
        if not data.startswith(b"<?xml", pos):
            raise SystemExit("unexpected bytes at %d: %r" % (pos, data[pos:pos + 40]))
        end = data.index(b"</cmd>", pos) + len(b"</cmd>")
        xml = data[pos:end]
        pos = end
        root = ET.fromstring(xml)
        op = root.findtext("ivec:contents/ivec:operation", "", NS)
        ops.append(op)
        ps = root.find("ivec:contents/ivec:param_set", NS)
        fields = {re.sub(r"\{.*\}", "", e.tag): (e.text or "") for e in ps}
        print("%-20s %s %s" % (op, ps.get("servicetype"),
              " ".join("%s=%s" % (k, v) for k, v in fields.items() if k != "jobID")))
        for item in ps.iter("{%s}color_adjustment_item" % NS["ivec"]):
            print("    color_adjustment %s=%s" % (item.get("name"), item.text))
        if op == "SendData":
            size = int(fields["datasize"])
            hdr, pix = pwg_decode(data[pos:pos + size])
            pos += size
            pages += 1
            print("    page %d: %dx%d @%s, %d colors, %d-bit, cs=%d, MediaType=%s ImageBox=%s"
                  % (pages, hdr["width"], hdr["height"], hdr["HWResolution"], hdr["numcolors"], hdr["bpc"],
                     hdr["colorspace"], hdr["MediaType"][-12:], hdr["ImageBox"]))
            if save:
                os.makedirs(save, exist_ok=True)
                save_png(os.path.join(save, "page%d.png" % pages), hdr["width"], hdr["height"],
                         hdr["bpp"] // 8, pix, hdr["bpc"])
    assert ops[:2] == ["StartJob", "SetJobConfiguration"], ops[:2]
    if "SendData" in ops:
        assert ops[2] == "SetConfiguration", ops[2]
    assert ops[-1] in ("EndJob", "CancelJob"), ops[-1]
    print("OK: %d commands, %d pages" % (len(ops), pages))


if __name__ == "__main__":
    main()
