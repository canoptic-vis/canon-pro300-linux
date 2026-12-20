#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate the Canon PRO-300 PPD from the printer's own capability report and
Canon's media database (data/media.json, built by tools/hmi_table.py).

Usage: gen_ppd.py CAPABILITY_PRINT_XML MEDIA_JSON > canon-pro300.ppd

Every page size, margin, tray, paper type and option offered here is one the
printer advertises; nothing is guessed.  Vendor attributes (*CN...) carry the
Canon identifiers to the rastertocanonpro300 filter.
"""
import json
import re
import sys
import xml.etree.ElementTree as ET

NS = {"ivec": "http://www.canon.com/ns/cmd/2008/07/common/",
      "vcn": "http://www.canon.com/ns/cmd/2008/07/canon/"}
VERSION = "0.1.0"

# Canon paper-size id -> (PPD keyword, display name).  Names follow the PWG/CUPS
# conventions so applications and IPP clients recognise them.
SIZES = {
    "na_index-4x6_4x6in": ("4x6", '4x6"'),
    "na_5x7_5x7in": ("5x7", '5x7"'),
    "custom_canon_89x127mm": ("3.5x5", '3.5x5" (L, 89x127mm)'),
    "custom_canon_127x178mm": ("127x178mm", "127x178mm (2L)"),
    "custom_canon_127x127mm": ("5x5", '5x5" (127x127mm)'),
    "custom_canon_203x254mm": ("8x10", '8x10"'),
    "custom_canon_254x304mm": ("10x12", '10x12"'),
    "custom_canon_7x10in": ("7x10", '7x10"'),
    "custom_canon_12x12in": ("12x12", '12x12"'),
    "na_letter_8.5x11in": ("Letter", "Letter"),
    "na_legal_8.5x14in": ("Legal", "Legal"),
    "na_ledger_11x17in": ("Tabloid", '11x17" (Tabloid)'),
    "iso_a5_148x210mm": ("A5", "A5"),
    "iso_a4_210x297mm": ("A4", "A4"),
    "iso_a3_297x420mm": ("A3", "A3"),
    "custom_canon_329x483mm": ("329x483mm", 'A3+ / 13x19"'),
    "jis_b5_182x257mm": ("B5", "B5 (JIS)"),
    "jis_b4_257x364mm": ("B4", "B4 (JIS)"),
    "jpn_hagaki_100x148mm": ("Postcard", "Hagaki 100x148mm"),
    "custom_canon_200x148mm": ("DoublePostcardRotated", "Oufuku Hagaki 200x148mm"),
    "custom_canon_210x594mm": ("210x594mm", "Panorama 210x594mm"),
    "custom_canon_disc_120x120mm": ("Disc120", "Printable Disc 120mm"),
    # Fine-art sizes: Canon requires 25 mm top/bottom margins on fine-art media.
    "custom_canon_8.5x11in_blank25mm": ("Letter.FineArt", "Letter, Fine Art margins"),
    "custom_canon_210x297mm_blank25mm": ("A4.FineArt", "A4, Fine Art margins"),
    "custom_canon_297x420mm_blank25mm": ("A3.FineArt", "A3, Fine Art margins"),
    "custom_canon_329x483mm_blank25mm": ("329x483mm.FineArt", 'A3+ / 13x19", Fine Art margins'),
    "custom_canon_11x17in_blank25mm": ("Tabloid.FineArt", '11x17", Fine Art margins'),
    "custom_canon_210x594mm_blank25mm": ("210x594mm.FineArt", "Panorama 210x594mm, Fine Art margins"),
}

# HMI language code -> PPD locale
LANGS = {"DE": "de", "FR": "fr", "IT": "it", "ES": "es", "NL": "nl", "PT": "pt", "SV": "sv",
         "DA": "da", "NO": "nb", "FI": "fi", "PL": "pl", "CS": "cs", "RU": "ru", "UK": "uk",
         "JP": "ja", "KO": "ko", "SC": "zh_CN", "TC": "zh_TW", "TR": "tr", "HU": "hu",
         "EL": "el", "RO": "ro", "SK": "sk"}

BINS = {  # Canon physical bin -> (PPD InputSlot keyword, label, HMI bin id)
    "inputbin_p1": ("RearTray", "Rear Tray", "AUTO"),
    "inputbin_p2": ("ManualFeed", "Manual Feed Tray", "MANUAL03"),
    "inputbin_p3": ("DiscTray", "Disc Tray", "MULTITRAYFORDISC"),
}


def pts(hmm):  # hundredths of a millimetre -> PostScript points
    return hmm / 2540.0 * 72.0


def fmt(x):
    return ("%.2f" % x).rstrip("0").rstrip(".")


def media_keyword(name):
    k = "".join(w[:1].upper() + w[1:] for w in re.sub(r"[^A-Za-z0-9]+", " ", name).split())
    return k[:40]


def quoted(s):
    return s.replace('"', "'")


def main():
    cap = ET.parse(sys.argv[1]).getroot()
    media = json.load(open(sys.argv[2], encoding="utf-8"))["media"]
    ps = cap.find("ivec:contents/ivec:param_set", NS)

    def per(tag, attr):
        return {e.get(attr): e.text for e in ps.findall("ivec:" + tag, NS) if e.get(attr)}

    dims = per("papersize_size", "papersize")
    m_border = per("margin_border", "papersize")
    m_bl = per("margin_borderless", "papersize")
    bins_for = per("availableinputbin", "papersize")
    ext = {e.get("borderlessextension"): e.text for e in ps.findall("ivec:margin_borderlessextension", NS)}

    sizes = []  # (keyword, label, canon_id, w, h, margins, borderless_ok, bins)
    for cid, (kw, label) in SIZES.items():
        if cid not in dims or not dims[cid]:
            continue
        w, h = map(int, dims[cid].split(","))
        t, l, b, r = map(int, m_border[cid].split(",")) if cid in m_border else (0, 0, 0, 0)
        bins = [x for x in (bins_for.get(cid) or "").split(",") if x in BINS]
        sizes.append((kw, label, cid, w, h, (t, l, b, r), cid in m_bl, bins))

    # Media list: Canon order, plain paper first.
    meds = []
    seen = set()
    for m in media:
        en = m["names"].get("EN") or m["id"]
        kw = media_keyword(en)
        if kw in seen:
            kw += m["id"]
        seen.add(kw)
        c = m["modes"].get("color") or next(iter(m["modes"].values()))
        meds.append({
            "kw": kw, "name": en, "names": m["names"], "uuid": m["uuid"],
            "bins": [k for k, v in BINS.items() if v[2] in m["inputbins"]],
            "borderless": "ON" in c["borderless"],
            "quality": sorted(c["quality"].keys()),
            "dpi": {q: c["quality"][q]["dpi"] for q in c["quality"]},
            "icc": next(iter(c["quality"].values()))["icc"],
            "category": m["category"],
            "inputbin_default": m.get("inputbin_default", "AUTO"),
        })

    o = []
    w = o.append
    w("*PPD-Adobe: \"4.3\"")
    w("*%% Canon imagePROGRAF PRO-300, native IVEC driver (pro300-driver %s)" % VERSION)
    w("*%% Generated by ppd/gen_ppd.py from the printer's GetCapability report and Canon's media database.")
    w("*FormatVersion: \"4.3\"")
    w("*FileVersion: \"%s\"" % VERSION)
    w("*LanguageVersion: English")
    w("*LanguageEncoding: ISOLatin1")
    w("*PCFileName: \"CNPRO300.PPD\"")
    w("*Manufacturer: \"Canon\"")
    w("*Product: \"(PRO-300 series)\"")
    w("*ModelName: \"Canon PRO-300\"")
    w("*ShortNickName: \"Canon PRO-300 IVEC\"")
    w("*NickName: \"Canon PRO-300 series, pro300-driver %s\"" % VERSION)
    w("*1284DeviceID: \"MFG:Canon;CMD:IVEC,URF;MDL:PRO-300 series;CLS:PRINTER;DES:Canon PRO-300 series;\"")
    w("*PSVersion: \"(3010.000) 0\"")
    w("*LanguageLevel: \"3\"")
    w("*ColorDevice: True")
    w("*DefaultColorSpace: RGB")
    w("*FileSystem: False")
    w("*Throughput: \"1\"")
    w("*LandscapeOrientation: Plus90")
    w("*TTRasterizer: Type42")
    w("*cupsVersion: 2.4")
    w("*cupsManualCopies: True")
    w("*cupsFilter: \"application/vnd.cups-raster 0 rastertocanonpro300\"")
    w("*cupsFilter: \"application/vnd.cups-command 0 commandtocanonpro300\"")
    w("*cupsCommands: \"Clean PrintSelfTestPage ReportLevels\"")
    w("*cupsSNMPSupplies: False")
    w("*HWMargins: 0 0 0 0")
    w("*ParamCustomPageSize Width: 1 points 252.28 932.66")
    w("*ParamCustomPageSize Height: 2 points 360 2808")
    w("*ParamCustomPageSize WidthOffset: 3 points 0 0")
    w("*ParamCustomPageSize HeightOffset: 4 points 0 0")
    w("*ParamCustomPageSize Orientation: 5 int 0 0")
    w("*CustomPageSize True: \"pop pop pop <</PageSize[5 -2 roll]/ImagingBBox null>>setpagedevice\"")
    w("*MaxMediaWidth: \"932.66\"")
    w("*MaxMediaHeight: \"2808\"")
    w("*CNBorderlessExtension 0: \"%s\"" % ext.get("0", "0,0,0,0"))
    w("*CNBorderlessExtension 1: \"%s\"" % ext.get("1", ""))
    w("*CNBorderlessExtension 2: \"%s\"" % ext.get("2", ""))
    w("*CNBorderlessExtension 3: \"%s\"" % ext.get("3", ""))
    w("")

    # --- Page size --------------------------------------------------------
    def size_entries():
        for kw, label, cid, wd, ht, mg, bl, bins in sizes:
            yield kw, label, cid, wd, ht, mg, False, bins
            if bl:
                yield kw + ".Fullbleed", label + " (borderless)", cid, wd, ht, (0, 0, 0, 0), True, bins

    entries = list(size_entries())
    w("*OpenUI *PageSize/Page Size: PickOne")
    w("*OrderDependency: 10 AnySetup *PageSize")
    w("*DefaultPageSize: Letter")
    for kw, label, cid, wd, ht, mg, bl, _ in entries:
        w("*PageSize %s/%s: \"<</PageSize[%s %s]/ImagingBBox null>>setpagedevice\""
          % (kw, quoted(label), fmt(pts(wd)), fmt(pts(ht))))
    w("*CloseUI: *PageSize")
    w("")
    w("*OpenUI *PageRegion/Page Region: PickOne")
    w("*OrderDependency: 10 AnySetup *PageRegion")
    w("*DefaultPageRegion: Letter")
    for kw, label, cid, wd, ht, mg, bl, _ in entries:
        w("*PageRegion %s/%s: \"<</PageSize[%s %s]/ImagingBBox null>>setpagedevice\""
          % (kw, quoted(label), fmt(pts(wd)), fmt(pts(ht))))
    w("*CloseUI: *PageRegion")
    w("")
    w("*DefaultImageableArea: Letter")
    w("*DefaultPaperDimension: Letter")
    for kw, label, cid, wd, ht, (t, l, b, r), bl, _ in entries:
        W, H = pts(wd), pts(ht)
        w("*ImageableArea %s: \"%s %s %s %s\"" % (kw, fmt(pts(l)), fmt(pts(b)), fmt(W - pts(r)), fmt(H - pts(t))))
        w("*PaperDimension %s: \"%s %s\"" % (kw, fmt(W), fmt(H)))
    for kw, label, cid, wd, ht, (t, l, b, r), bl, _ in entries:
        # Canon id, paper size and margins (1/100 mm: top left bottom right), borderless flag
        w("*CNPaperSize %s: \"%s %d %d %d %d %d %d %s\"" % (kw, cid, wd, ht, t, l, b, r, "borderless" if bl else "bordered"))
    w("")

    # --- Media type -------------------------------------------------------
    w("*OpenUI *MediaType/Paper Type: PickOne")
    w("*OrderDependency: 20 AnySetup *MediaType")
    w("*DefaultMediaType: %s" % meds[0]["kw"])
    for m in meds:
        w("*MediaType %s/%s: \"<</MediaType(%s)>>setpagedevice\"" % (m["kw"], quoted(m["name"]), m["kw"]))
    w("*CloseUI: *MediaType")
    for m in meds:
        w("*CNMediaUUID %s: \"%s\"" % (m["kw"], m["uuid"]))
        if m["category"] == "01":
            w("*CNMediaTone %s: \"no\"" % m["kw"])
        hmi2bin = {v[2]: k for k, v in BINS.items()}
        w("*CNMediaBin %s: \"%s\"" % (m["kw"], hmi2bin.get(m["inputbin_default"], "inputbin_p1")))
        # quality level @ raster resolution, from Canon's media database
        w("*CNMediaQuality %s: \"%s\"" % (m["kw"], ",".join("%s@%s" % (q, m["dpi"][q]) for q in m["quality"])))
        if m["icc"]:
            w("*CNMediaICC %s: \"%s\"" % (m["kw"], m["icc"]))
    w("")

    # --- Input slot -------------------------------------------------------
    w("*OpenUI *InputSlot/Paper Source: PickOne")
    w("*OrderDependency: 20 AnySetup *InputSlot")
    w("*DefaultInputSlot: Auto")
    w("*InputSlot Auto/Automatic: \"\"")
    for k, (kw, label, _) in BINS.items():
        w("*InputSlot %s/%s: \"\"" % (kw, label))
    w("*CloseUI: *InputSlot")
    # Automatic = the paper type's own tray (Canon's driver never sends "auto")
    w("*CNInputBin Auto: \"\"")
    for k, (kw, _, _) in BINS.items():
        w("*CNInputBin %s: \"%s\"" % (kw, k))
    w("")

    # --- Quality ----------------------------------------------------------
    w("*OpenUI *cupsPrintQuality/Print Quality: PickOne")
    w("*OrderDependency: 25 AnySetup *cupsPrintQuality")
    w("*DefaultcupsPrintQuality: High")
    w("*cupsPrintQuality Draft/Draft: \"<</HWResolution[600 600]>>setpagedevice\"")
    w("*cupsPrintQuality Normal/Standard: \"<</HWResolution[600 600]>>setpagedevice\"")
    w("*cupsPrintQuality High/High: \"<</HWResolution[600 600]>>setpagedevice\"")
    w("*CloseUI: *cupsPrintQuality")
    w("*CNQuality Draft: \"4\"")
    w("*CNQuality Normal: \"3\"")
    w("*CNQuality High: \"2\"")
    w("*DefaultResolution: 600dpi")
    w("")

    # --- Colour -----------------------------------------------------------
    w("*OpenUI *ColorModel/Color Mode: PickOne")
    w("*OrderDependency: 10 AnySetup *ColorModel")
    w("*DefaultColorModel: RGB")
    w("*ColorModel RGB/Color: \"<</cupsColorOrder 0/cupsColorSpace 19/cupsBitsPerColor 8>>setpagedevice\"")
    w("*ColorModel Gray/Black and White: \"<</cupsColorOrder 0/cupsColorSpace 18/cupsBitsPerColor 8>>setpagedevice\"")
    w("*CloseUI: *ColorModel")
    w("")
    w("*OpenUI *CNMonoTone/Black and White Tone (photo papers): PickOne")
    w("*OrderDependency: 30 AnySetup *CNMonoTone")
    w("*DefaultCNMonoTone: Neutral")
    w("*CNMonoTone Neutral/Neutral: \"\"")
    w("*CNMonoTone Warm/Warm: \"\"")
    w("*CNMonoTone Cool/Cool: \"\"")
    w("*CloseUI: *CNMonoTone")
    w("")
    w("*OpenUI *CNColorProcessing/Color Processing: PickOne")
    w("*OrderDependency: 30 AnySetup *CNColorProcessing")
    w("*DefaultCNColorProcessing: Default")
    w("*CNColorProcessing Default/Canon color (Pro mode): \"\"")
    w("*CNColorProcessing none/No color correction (application-managed): \"\"")
    w("*CloseUI: *CNColorProcessing")
    w("")
    adj = [("CNCyan", "Cyan", 50, 10), ("CNMagenta", "Magenta", 50, 10), ("CNYellow", "Yellow", 50, 10),
           ("CNBrightness", "Brightness", 50, 10), ("CNContrast", "Contrast", 50, 10),
           ("CNToneX", "B&W tone, cool (-) to warm (+) (photo papers)", 100, 20), ("CNToneY", "B&W tone, magenta (-) to green (+) (photo papers)", 50, 10)]
    for kw, label, lim, step in adj:
        w("*OpenUI *%s/%s: PickOne" % (kw, label))
        w("*OrderDependency: 40 AnySetup *%s" % kw)
        w("*Default%s: 0" % kw)
        for v in range(-lim, lim + 1, step):
            w("*%s %d/%+d: \"\"" % (kw, v, v) if v else "*%s 0/0: \"\"" % kw)
        w("*CloseUI: *%s" % kw)
    w("")

    # --- Advanced ---------------------------------------------------------
    def pick(kw, label, default, choices):
        w("*OpenUI *%s/%s: PickOne" % (kw, label))
        w("*OrderDependency: 50 AnySetup *%s" % kw)
        w("*Default%s: %s" % (kw, default))
        for c, l in choices:
            w("*%s %s/%s: \"\"" % (kw, c, l))
        w("*CloseUI: *%s" % kw)

    pick("CNBorderlessExtent", "Borderless Overhang", "2",
         [("0", "None"), ("1", "Small"), ("2", "Medium (Canon default)")])
    # Level 3 ("Large", Canon's Maximum) is left out on purpose: the PRO-300
    # ejected blank sheets for it twice (4x6 Glossy II A, 2026-12-19), even
    # though the job matched Canon's own level-3 job exactly.
    pick("CNPaperGap", "Paper Gap (head height, experimental)", "auto", [("auto", "Auto"), ("wide", "Wide")])
    pick("CNDryingTime", "Drying Time Between Pages (experimental)", "auto",
         [("auto", "Auto"), ("none", "None"), ("30sec", "30 seconds"), ("1min", "1 minute"),
          ("3min", "3 minutes"), ("5min", "5 minutes")])
    pick("CNChromaOptimizer", "Chroma Optimizer", "auto", [("auto", "Auto"), ("all", "Overall")])
    w("")

    # --- Constraints ------------------------------------------------------
    w("*% Paper types the printer cannot print borderless, quality levels per paper,")
    w("*% and trays per paper type and size, all from Canon's media database and the")
    w("*% printer's capability report.")
    for m in meds:
        if not m["borderless"]:
            for kw, *_ in [e for e in entries if e[6]]:
                w("*UIConstraints: *MediaType %s *PageSize %s" % (m["kw"], kw))
                w("*UIConstraints: *PageSize %s *MediaType %s" % (kw, m["kw"]))
        if m["category"] == "01":
            # Tested 2026-12-18: on plain paper the printer ignores warm/cool
            # black and tone_x/tone_y (it offers only colour and mono there).
            for c in ("Warm", "Cool"):
                w("*UIConstraints: *MediaType %s *CNMonoTone %s" % (m["kw"], c))
                w("*UIConstraints: *CNMonoTone %s *MediaType %s" % (c, m["kw"]))
            for kw, lim, step in (("CNToneX", 100, 20), ("CNToneY", 50, 10)):
                for v in range(-lim, lim + 1, step):
                    if v:
                        w("*UIConstraints: *MediaType %s *%s %d" % (m["kw"], kw, v))
                        w("*UIConstraints: *%s %d *MediaType %s" % (kw, v, m["kw"]))
        for q, qk in (("3", "Normal"), ("4", "Draft")):
            if q not in m["quality"]:
                w("*UIConstraints: *MediaType %s *cupsPrintQuality %s" % (m["kw"], qk))
                w("*UIConstraints: *cupsPrintQuality %s *MediaType %s" % (qk, m["kw"]))
        for k, (bkw, _, _) in BINS.items():
            if k not in m["bins"]:
                w("*UIConstraints: *MediaType %s *InputSlot %s" % (m["kw"], bkw))
                w("*UIConstraints: *InputSlot %s *MediaType %s" % (bkw, m["kw"]))
    for kw, label, cid, wd, ht, mg, bl, bins in entries:
        for k, (bkw, _, _) in BINS.items():
            if bins and k not in bins:
                w("*UIConstraints: *PageSize %s *InputSlot %s" % (kw, bkw))
                w("*UIConstraints: *InputSlot %s *PageSize %s" % (bkw, kw))
    w("")

    # --- Translations -----------------------------------------------------
    for code, loc in sorted(LANGS.items(), key=lambda x: x[1]):
        for m in meds:
            n = m["names"].get(code)
            if n:
                w("*%s.MediaType %s/%s: \"\"" % (loc, m["kw"], quoted(n)))
    w("")
    w("*% End of PPD")
    text = "\n".join(o) + "\n"
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
