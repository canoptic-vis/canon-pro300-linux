#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Build the PRO-300 media table from Canon's HMI database (.hmn/.hmi1) and the printer's media_info.

Usage: hmi_table.py HMI_DIR PRINTER_MEDIA_INFO_XML > media.json
"""
import json, os, re, sys
import xml.etree.ElementTree as ET

hmi_dir, media_info = sys.argv[1], sys.argv[2]
installed = re.findall(r'custom_papertype="([^"]+)"', open(media_info, encoding="utf-8").read())
pop = open(os.path.join(hmi_dir, "pop-header.xml"), encoding="utf-8").read()
order = re.findall(r'papertype_info id="([^"]+)"', pop)
visible = dict(re.findall(r'papertype_info id="([^"]+)">\s*<ivec:visible>(\w+)', pop))

out = []
for uuid in sorted({f.rsplit(".", 1)[0] for f in os.listdir(hmi_dir) if f.endswith(".hmn")}):
    names = {}
    for it in ET.parse(os.path.join(hmi_dir, uuid + ".hmn")).getroot().iter("medianame_item"):
        names[it.get("language")] = (it.text or "").strip()
    m = ET.parse(os.path.join(hmi_dir, uuid + ".hmi1")).getroot()
    bins = m.find("availableinputbinid")
    modes = {}
    for pcm in m.findall("printcolormode"):
        bl = pcm.find("availableborderlessprint")
        q = {}
        for pq in pcm.iter("printquality_rgb"):
            q[pq.get("type")] = {
                "name": pq.get("threeposition"),
                "bits": int(pq.findtext("bit")),
                "dpi": pq.find("availableresolution").text,
                "icc": (pq.findtext("output_icc") or "").strip(),
            }
        aq = pcm.find(".//availableprintquality_rgb")
        modes[pcm.get("type")] = {
            "borderless": bl.text.split(","), "borderless_default": bl.get("default"),
            "quality": q, "quality_default": aq.get("default") if aq is not None else None,
        }
    cm = m.find("availableprintcolormode")
    out.append({
        "uuid": uuid, "id": uuid.rsplit("-", 1)[1].lstrip("0"),
        "names": names, "category": m.findtext("medium_category"),
        "inputbins": bins.text.split(","), "inputbin_default": bins.get("default"),
        "colormodes": cm.text.split(","), "colormode_default": cm.get("default"),
        "modes": modes,
        "installed_in_printer": uuid in installed,
        "visible": visible.get(uuid), "pop_order": order.index(uuid) if uuid in order else None,
    })
out.sort(key=lambda r: (r["pop_order"] is None, r["pop_order"] or 0))
json.dump({"printer_installed": installed, "media": out}, sys.stdout, indent=1, ensure_ascii=False)
