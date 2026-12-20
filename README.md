# Canon imagePROGRAF PRO-300 driver for Linux

An unofficial, independent project. Not made, supported or endorsed by Canon.

A native CUPS driver for the Canon PRO-300. Canon publishes no Linux driver
for this printer, and the generic IPP Everywhere queue exposes almost none of
its paper and colour settings. This driver talks to the printer in Canon's own
protocol (IVEC), the same way Canon's Windows and macOS drivers do.

* All 25 Canon papers the printer knows, by name, with the right trays, quality
  levels and borderless support for each (from Canon's media database).
* Every paper size the printer supports, bordered and borderless, including
  13×19 (A3+), 10×12, 12×12, panorama 210×594 mm, Fine Art sizes with 25 mm
  margins, and custom sizes.
* Printable areas exactly as the printer reports them (all 44 checked).
* Colour, black-and-white with neutral, warm or cool tone, Canon Pro colour or
  no colour correction (for application-managed ICC workflows), and the
  printer's colour, brightness, contrast and B&W tone adjustments.
* Borderless overhang, paper gap, drying time between pages and Chroma
  Optimizer settings.
* Ink levels and printer errors in CUPS (`lpstat`, desktop print dialogs).
* Nozzle check and print head cleaning from CUPS or `pro300-maint`.
* Canon's ICC profiles for each paper, for soft-proofing and printing from
  GIMP, darktable, RawTherapee and other colour-managed applications.

## Install

Requirements: CUPS with libcups headers, cups-filters (for PDF/image
rasterizing), Python 3, a C compiler, 7z and cabextract. Optional: avahi
(discovery).

You also need **Canon's PRO-300 Windows driver installer**
(`pd__-win-pro_300-1_02-ea34_2.exe` or newer, free from Canon's support site;
it is only unpacked, never run). Canon's paper list and ICC profiles are taken
from it during the build, so none of Canon's files are distributed here.

```bash
./install.sh --canon-exe ~/Downloads/pd__-win-pro_300-1_02-ea34_2.exe
```

This extracts the paper list and ICC profiles from Canon's installer, builds
the driver, installs it with `sudo`, finds the printer on the network and
creates a queue named `Canon_PRO-300`. Use `--host ADDRESS` if discovery
does not find it.

On Arch and CachyOS: put the Canon installer in `packaging/`, run
`cd packaging && makepkg -si`, then add the queue:

```bash
sudo lpadmin -p Canon_PRO-300 -E -v canonpro300://PRINTER-ADDRESS -P /usr/share/ppd/canon-pro300/canon-pro300.ppd
```

## Printing

From any application's print dialog, pick the paper type, size and quality.
For borderless prints, crop the image to the paper's shape first (4x6 is 2:3):
an image of another shape, fitted to the page, leaves white bands.
From the command line:

```bash
lp -d Canon_PRO-300 -o PageSize=4x6.Fullbleed -o MediaType=PhotoPaperProLuster photo.jpg
lp -d Canon_PRO-300 -o PageSize=A3 -o MediaType=PremiumFineArtSmooth -o InputSlot=ManualFeed print.pdf
lp -d Canon_PRO-300 -o ColorModel=Gray -o CNMonoTone=Warm -o MediaType=PhotoPaperProLuster bw.tif
lpoptions -p Canon_PRO-300 -l     # every option and its values
```

### Colour management

* **Printer-managed (default):** send sRGB; the printer applies Canon's own
  colour processing for the selected paper. `CNColorProcessing=pro` selects
  Canon's "Pro" colour mode.
* **Application-managed:** soft-proof and convert in your editor with the
  profile for your paper from `/usr/share/color/icc/canon-pro300/`, and print
  with `CNColorProcessing=none` so the printer does not correct colour again.

## Maintenance

```bash
pro300-maint status          # state, loaded paper, ink levels
pro300-maint nozzle-check    # needs plain A4 or Letter in the rear tray
pro300-maint clean           # regular cleaning;  --deep for deep cleaning
pro300-maint capability DIR  # save your printer's capability (see below)
```

The same nozzle check and cleaning are in CUPS' printer maintenance menu
("Print Self-Test Page", "Clean Print Heads").

## Other firmware

The PPD is generated from the printer's own capability report. If your printer
has different firmware and something is missing, regenerate it from yours:

```bash
pro300-maint -H PRINTER capability research/
make ppd && sudo make install
```

## How it works

```
PDF/image ─► CUPS (pdftoraster / imagetoraster)
          ─► rastertocanonpro300   CUPS raster → IVEC job: settings + PWG raster pages
          ─► canonpro300 backend   TCP 9100 to the printer; status over HTTP port 80
```

Details, and where each part of the protocol was learned, are in
[docs/PROTOCOL.md](docs/PROTOCOL.md).

## Development

```bash
make canon-data CANON_EXE=/path/to/pd__-win-pro_300-1_02-ea34_2.exe   # once
make            # build the filter and the PPD
make test       # offline tests: PPD, printable areas, jobs through real CUPS rasterizers
tools/parse_job.py JOB.bin --save DIR   # decode a job stream and save its pages as PNG
```

| Path | |
|---|---|
| `src/filter/rastertocanonpro300.c` | Raster filter (C, libcups) |
| `src/filter/commandtocanonpro300` | CUPS maintenance commands |
| `src/backend/canonpro300` | Backend: discovery, sending, status |
| `src/canonpro300/` | Shared Python: IVEC commands, control channel, status mapping |
| `src/pro300-maint` | Status and maintenance tool |
| `ppd/gen_ppd.py` | PPD generator (printer capability + media database) |
| `tools/` | Extraction from Canon's installer, job decoder, probes |
| `research/` | The printer's print capability and installed-media reports |
| `data/` | `media.json`, generated by `make canon-data` (not in git) |

## Status

Tested on one PRO-300 (firmware 2.000), 2026-12-18 to 20. Confirmed on
paper: plain Letter (standard, draft, colour, mono, colour adjustments,
multi-page), borderless 4x6 photo paper, black-and-white photo with warm and
cool tone, application-managed colour with Canon's ICC profile (4x6 glossy),
and printing from desktop applications. Status, ink levels,
discovery, nozzle check and cleaning work.

Not yet confirmed on paper: fine-art papers and the manual feed, the
magenta/green tone axis, paper gap and drying time other than auto, custom
sizes, and sizes other than Letter and 4x6. The largest borderless overhang
is left out because the printer ejects a blank sheet with it.
[docs/PROTOCOL.md](docs/PROTOCOL.md) tracks exactly what is confirmed.
**Testers wanted:** [docs/TESTING.md](docs/TESTING.md) lists which paper,
size and colour combinations still need a real print, has a standard test
chart (`tools/testchart.py`), and says what to report. Reports from owners of
other recent Canon photo printers are welcome too.

Yes, this was entirely vibe coded.  I am a hobby photographer and material damages estimator by trade, not a coder.  With that said, the colour is bang on and no visible banding in real photos, unlike the driverless process.

## Licence

GPL-2.0-or-later (see `COPYING`). Canon's ICC profiles and media database
are extracted from Canon's own installer on your machine and are not
distributed with this driver. Canon, imagePROGRAF and PIXMA are trademarks of
Canon Inc.; they are used here only to say which printer this driver is for.
