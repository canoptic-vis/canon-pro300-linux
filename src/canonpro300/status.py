# SPDX-License-Identifier: GPL-2.0-or-later
"""Turn PRO-300 status into CUPS printer-state-reasons and marker attributes."""

from __future__ import annotations

import re

from . import ivec

# Canon status summaries (status_detail_list/item/summary) -> CUPS reasons.
# Summaries not listed become vendor keywords: com.canon-<summary>-<severity>.
KNOWN = {
    "InkOut": "marker-supply-empty-warning",
    "InkOutWarning": "marker-supply-low-warning",
    "InkLow": "marker-supply-low-warning",
    "InkLowWarning": "marker-supply-low-warning",
    "NoInkTank": "marker-supply-missing-error",
    "PaperOut": "media-empty-error",
    "NoPaper": "media-empty-error",
    "MediaEmpty": "media-empty-error",
    "PaperJam": "media-jam-error",
    "MediaJam": "media-jam-error",
    "CoverOpen": "cover-open-error",
    "DoorOpen": "door-open-error",
    "InkAbsorberFull": "waste-receptacle-full-error",
    "InkAbsorberAlmostFull": "waste-receptacle-almost-full-warning",
    "PrintheadError": "other-error",
    "MarkerSupplyAttention": "marker-supply-low-warning",
}

# Severity numbers in status_detail_list: lower is worse.
def _suffix(severity: int) -> str:
    if severity <= 10:
        return "error"
    if severity <= 30:
        return "warning"
    return "report"


def _kebab(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower()


def reasons(r: ivec.Response) -> list[str]:
    out = []
    for item in r.root.iter(f"{{{ivec.NS_IVEC}}}item"):
        summary = item.findtext("ivec:summary", "", ivec.NS)
        if not summary:
            continue
        sev = int(item.findtext("ivec:severity", "50", ivec.NS) or 50)
        reason = KNOWN.get(summary) or f"com.canon-{_kebab(summary)}-{_suffix(sev)}"
        if reason not in out:
            out.append(reason)
    return out


def ink_report(st: ivec.Status) -> list[str]:
    """ATTR: lines for CUPS marker-* attributes."""
    inks = [i for i in st.inks if i.color]
    if not inks:
        return []
    colors = {"MBK": "#000000", "PBK": "#000000", "GY": "#808080", "C": "#00FFFF",
              "PC": "#80FFFF", "Y": "#FFFF00", "PM": "#FF80FF", "R": "#FF0000",
              "CO": "#E0E0E0", "M": "#FF00FF"}
    names = ",".join("%s (%s)" % (ivec.INK_NAMES.get(i.color, i.color), i.color) for i in inks)
    return [
        "ATTR: marker-colors=" + ",".join(colors.get(i.color, "none") for i in inks),
        "ATTR: marker-names=" + names,
        "ATTR: marker-levels=" + ",".join(str(max(i.level, -1)) for i in inks),
        "ATTR: marker-low-levels=" + ",".join("10" for _ in inks),
        "ATTR: marker-high-levels=" + ",".join("100" for _ in inks),
        "ATTR: marker-types=" + ",".join("ink-cartridge" for _ in inks),
    ]
