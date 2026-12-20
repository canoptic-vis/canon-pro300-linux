# Testing the driver: what is still needed

Ink and paper are expensive, so this page says exactly which combinations
still need a real print, which test image to use, and what to report. One
sheet of a combination that is still open is worth more than ten of one that
is already confirmed.

The driver talks to the printer over the **network only** (Wi-Fi or
Ethernet). USB is not supported.

## The test chart

Everyone prints the same chart, so results can be compared. Make it at the
size of the paper you are testing:

```bash
python3 tools/testchart.py 4x6 chart-4x6.pdf       # also 5x7, 8x10, 13x19, Letter, A4, A3+, or e.g. 3.5x5
```

It has the paper's shape, so print it with "fit to page". It contains colour
patches including six skin tones, a grey wedge, fine shadow (0–60) and
highlight (195–255) steps, smooth gradients for banding, and 1 mm red/white
edge bands to check borderless overhang and alignment.

Print it, for example on 4x6 Pro Luster, borderless:

```bash
lp -d Canon_PRO-300 -o PageSize=4x6.Fullbleed -o MediaType=PhotoPaperProLuster -o fit-to-page chart-4x6.pdf
```

`lpoptions -p Canon_PRO-300 -l` lists every option and its values.

## Matrix

✅ confirmed on paper · ⬜ still needed (★ = most wanted)

### Paper and size

| Paper | Sizes | Bordered | Borderless | Notes |
|---|---|---|---|---|
| Plain paper | Letter | ✅ | n/a | standard, draft, colour, mono, multi-page |
| Plain paper | A4 | ⬜ | n/a | |
| Photo Paper Plus Glossy II | 4x6 | ✅ | ✅ | |
| Photo Paper Plus Glossy II | 5x7, 8x10, Letter/A4 | ⬜ | ⬜ | |
| Pro Luster / Pro Platinum / Plus Semi-gloss | any | ⬜ ★ | ⬜ ★ | |
| Matte Photo / Premium Matte | any | ⬜ | ⬜ | |
| Fine art (Premium Fine Art Smooth/Rough and others) | Letter/A4 FineArt, A3 | ⬜ ★ | n/a | manual feed tray, 25 mm margins |
| Canvas, Baryta, Washi and other specialty papers | any | ⬜ | ⬜ | |
| any photo paper | 13x19 (A3+), A3 | ⬜ ★ | ⬜ ★ | largest sizes |
| any | custom size | ⬜ | n/a | `-o PageSize=Custom.WIDTHxHEIGHTin` |

### Colour and black-and-white

| Mode | Option | Status |
|---|---|---|
| Colour, printer-managed (default) | `CNColorProcessing=Default` | ✅ on glossy and plain |
| Colour adjustments (cyan, magenta, yellow, brightness, contrast) | `CNCyan=-10` etc. | ✅ on plain |
| Application-managed colour with Canon's ICC profile | `CNColorProcessing=none` | ✅ on Glossy II A 4x6; other papers ⬜ ★ (see below) |
| B&W neutral | `ColorModel=Gray` | ✅ on glossy |
| B&W warm / cool | `ColorModel=Gray CNMonoTone=Warm` | ✅ on glossy |
| B&W on matte or fine art | | ⬜ |
| B&W tone magenta/green axis | `CNToneY=30` | ⬜ (which way is green?) |

### Other settings

| Setting | Status |
|---|---|
| Borderless overhang None / Small / Medium | Medium ✅ on 4x6; None and Small ⬜ |
| Paper gap, drying time other than auto | ⬜ |
| Printing from desktop apps (GIMP, darktable, Gwenview, LibreOffice…) | ✅ Gwenview; others ⬜ |

## Application-managed colour (ICC)

1. In darktable, GIMP or RawTherapee, soft-proof with the profile for your
   paper from `/usr/share/color/icc/canon-pro300/` (for example
   `CN_PRO-300_G1_PhotoPaperProLuster.icc`), and print with that profile as
   the output profile.
2. Print with `-o CNColorProcessing=none` (in print dialogs: Color
   Processing → "No color correction").
3. Report whether the print matches the soft-proof, and whether it looks
   better or worse than the same image printed with the default
   (printer-managed) colour.

If you own a spectrophotometer (i1, ColorMunki, Spyder Print…), measured
results of either mode are especially welcome: so far colour has only been
judged by eye.

First result (2026-12-20, Photo Paper Plus Glossy II A, 4x6, Canon's profile,
relative colorimetric + black point compensation): side by side with the
printer-managed print, all colours looked visually identical except yellow,
which was slightly flatter (possibly a weak yellow cartridge, or the profile
clipping sRGB yellow to the paper's gamut), and a subtle shift in the
shadows. On glossy paper under room light the darkest shadow steps are hard
to tell apart in either mode.

## What to report

Open an issue with the "Test report" form, or include:

* **Driver version:** the release (for example v0.1.0) or `git rev-parse --short HEAD`
* **Distro and CUPS version:** for example "Fedora 41, CUPS 2.4.11" (`cups-config --version`)
* **Printer firmware:** on the printer's own web page (open its address in a
  browser) or its control panel
* **Paper, size, tray, borderless or not, colour mode:** and the exact command
  or the dialog settings (`lpoptions -p Canon_PRO-300` shows the queue's defaults)
* **Result:** ✅ fine, or what is wrong: shifted colours or skin tones,
  crushed shadows (shadow steps merging higher up than on
  a comparable print; the darkest few always merge), banding, white edges on borderless,
  misalignment, blank or rejected sheet
* **A photo or scan of the print** if anything looks off, taken in daylight,
  ideally next to the chart on screen

If a job fails or ejects a blank sheet, also attach the CUPS log for it:

```bash
sudo cupsctl --debug-logging     # then print again
sudo grep -A3 -i "rastertocanonpro300\|canonpro300" /var/log/cups/error_log | tail -100
sudo cupsctl --no-debug-logging
```

(Some distros log to the journal instead: `journalctl -u cups --since "10 min ago"`.)
