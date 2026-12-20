# Canon PRO-300 protocol notes

How the printer is driven, and where each fact comes from. "Canon source"
means Canon's GPL Linux driver cnijfilter2 6.81 (available from Canon), which supports
other IVEC printers but not the PRO-300. "Disassembly" means its binary-only
`libcnbpcnclapicom2.so` / `libcnbpnet30.so`, read with objdump. "Printer"
means answers from the PRO-300 itself (firmware 2.000).

## Channels

| Port | Use | Source |
|---|---|---|
| 9100/tcp | Job data, write-only. The printer never answers here. | Disassembly (port-9100 path is `select()` + `send()`, no framing); printer |
| 80/tcp | Control ("CHMP"): status, capability, job state | Printer |
| 631/tcp | IPP Everywhere (the driverless queue); not used by this driver | Printer |

BJNP (8611) is closed on the PRO-300.

### CHMP

POST an IVEC command to `/canon/ij/command2/port1` with headers
`X-CHMP-Version: 1.0.0`, `Content-Type: application/octet-stream`,
`Connection: Keep-Alive`, `X-CHMP-Timeout: 10`. Then send `GET` to the same
URL **on the same connection**; the response XML comes back chunked. A GET on a
new connection returns 409, a POST without `X-CHMP-Version` returns 406. See
`ivec.Chmp`.

## IVEC

XML commands in two namespaces: `ivec` = `http://www.canon.com/ns/cmd/2008/07/common/`,
`vcn` = `http://www.canon.com/ns/cmd/2008/07/canon/`.

## Print job stream (port 9100)

Commands are complete XML documents written back to back, with no length
prefix or separator (Canon source + disassembly: the command builders only
`sprintf` into a buffer, which is written as is).

1. **StartJob** (servicetype `print`): jobID `00000002` (Canon's protocol-2
   ID), `bidi` 0, `forcepmdetection` OFF, empty jobname/username/computername,
   `job_description` = job UUID in CDATA, `host_environment` = `linux`.
   This is the template `CNCL_MakeCommand_StartJob3` selects (disassembly).
2. **SetJobConfiguration**: `mismatch_mode` none, `datetime` YYYYMMDDhhmmss
   (Canon source, `tocanonij/src/main.c`).
3. **SetConfiguration**: paper and print settings, below.
4. For each page: **VendorCmd** `SetPageConfiguration` with `nextpage` ON if
   another page follows and OFF on the last page (Canon source, `tocnpwg`), then
   **SendData** with `format` PWGRaster and `datasize` N, then N bytes: one
   complete single-page PWG raster stream.
5. **EndJob**, or **CancelJob** if the job was cancelled.

### SetConfiguration

| Element | Values | Source |
|---|---|---|
| `papersize` | Canon size id, e.g. `na_index-4x6_4x6in`, `custom_canon_210x297mm_blank25mm` | Printer capability |
| `papertype` + `custom_papertype` | `custom-media-type-canon-custom` + the medium's UUID | Printer's media list pairs them this way |
| `borderlessprint` | ON / OFF | Canon source (always sent) |
| `printcolormode` | color, monochrome (warmblack, coldblack accepted but unused by Canon) | Capability; Canon's driver sends color/monochrome |
| `printcolormode_intent` | none / pro (colour), mono | Capability |
| `printquality` | 2 (high), 3 (standard), 4 (draft), limited per medium | Capability + Canon media database |
| `inputbin` | auto, inputbin_p1 (rear tray), inputbin_p2 (manual feed), inputbin_p3 (disc) | Capability |
| `borderlessextension` | 0–3 | Capability; Canon's driver uses `printarea_*` instead |
| `color_adjustment` / `color_adjustment_item name=…` | cyan, magenta, yellow, brightness, contrast −50…50; tone_x −100…100; tone_y −50…50 | Capability |
| `papergap`, `dryingtime_between_pages`, `clearcoat` | see capability | Capability; sent only when not `auto` |

Canon's Linux library sends only papersize, papertype, borderlessprint,
printcolormode and duplexprint (`CNCL_P_SETTINGS`). The other elements use the
names and values the printer's capability report declares; their exact
placement has not yet been confirmed by a printed page.

### Page data

PWG raster (`RaS2`), one page per stream, 8 bits per colour, sRGB (colour
space 19) or sGray (18). Size is the printer's `printarea_border` for the
paper (bordered), or the paper plus the borderless overhang for the chosen
`borderlessextension` (the printer reports `printarea_borderless` for
overhang 3). The driver computes both from the margins in the capability and
checks them against every printarea the printer reports
(`tests/check_areas.py`: 44 of 44 match).

Resolution is 600 dpi, except draft quality on plain paper (300 dpi), as
Canon's media database specifies per medium and quality.

Header: `cupsInteger[0]` (TotalPageCount) 1, `[3..6]` ImageBox
0,0,width,height, `[7]` AlternatePrimary 0xFFFFFF.

## Maintenance job (port 9100)

StartJob (servicetype `maintenance`), SetJobConfiguration (jobID + datetime),
then one of:

* `Cleaning`: `inkgroup` all/group1/group2, `type` regular/deep
* `TestPrint`: `type` nozzle_check (rear tray, A4 or Letter plain paper)

then EndJob (servicetype `maintenance`). Canon source: `cmdtocanonij3`;
templates from the disassembly; values from the maintenance capability.

## Status

`GetStatus` (servicetype print) on CHMP returns `status`
(idle/processing/notready/…), `status_detail`, `status_detail_list` items with
summary, severity and error code, per-bin loaded paper
(`currentpapertype`, `current_custom_papertype`, `currentpapersize`),
`marker_info` with per-ink level and icon, and `jobinfo` for the active job.

## Paper database

Canon's Windows driver ships the PRO-300 media database as HMI files in
`PrnCm.cab` → `cnmhmgb.cab`: `.hmn` (names in 34 languages) and `.hmi1`
(category, trays, colour modes, borderless, quality levels with bit depth,
resolution and ICC profile). `tools/extract_canon.sh` extracts them and
`tools/hmi_table.py` turns them into `data/media.json`.

## Confirmed on paper

2026-12-18, firmware 2.000: a Letter plain-paper page (`tests/make_testpage.py`)
printed correctly, with margins, colour, grey wedge and fine detail as
expected. That confirms:

* the job stream on 9100 exactly as described above, with `bidi` 0
* `papersize`, `papertype` custom + `custom_papertype` UUID, `borderlessprint`,
  `printcolormode` color, `printquality` 3, `inputbin` inputbin_p1
* 8-bit sRGB PWG pages at 600 dpi, sized to `printarea_border`
* job progress in `GetStatus` jobinfo (feeding, fed, ejecting, paperout)

Same day, more plain-paper pages confirmed:

* `printquality` 4 (draft) with 300 dpi pages: visibly draft, faster
* multi-page jobs: `nextpage` ON/ON/OFF, three sheets in order
* `printcolormode` monochrome and `printcolormode_intent` mono, pro
* `color_adjustment` works: cyan −50 / brightness +50 is strong and obvious;
  steps of 10–20 are subtle on plain paper
* On plain paper the printer **ignores** `warmblack` and `tone_x` (−80 and
  +80 print identically). Its capability offers only color/monochrome for
  stationery, so the driver disables B&W tone for plain paper.

4x6 Photo Paper Plus Glossy II A, quality 2, rear tray, four sheets confirmed:

* Borderless printing (`borderlessprint` ON, `borderlessextension` 3) with
  2532x3765 pages at 600 dpi: no white edges, good alignment.
* Photo media by `custom_papertype` UUID, `printquality` 2.
* `warmblack` and `coldblack` apply on photo paper: warm is mild, cool is
  close to neutral.
* `tone_x` positive = warmer; +80 gives a strongly warm black-and-white.
* A smooth 8-bit test gradient shows light banding.
* A 16-bit PWG page (borderless 4x6, High) ejected about 25 s after feeding,
  instead of 2.5 minutes, so it was most likely not printed properly.

## Canon's Windows driver (captured 2026-12-19)

43 jobs from Canon's driver 3.75.1.20 (IJ v3), printed to a FILE: port and
decoded with `tools/parse_job.py`. The captured jobs themselves are not
published.

* Same IVEC framing; Canon's page data is `SGRaster` (a PCL-like stream),
  always **8-bit RGB**, 600 dpi (300 for plain Fast). No 16-bit option exists,
  so the driver no longer offers 16-bit (`PRO300_ALLOW16=1` still passes 16-bit
  input through, for experiments).
* The raster is identical whatever the colour, mono or tone settings. The
  printer does all colour processing from the XML.
* SetConfiguration order: inputbin, papertype, custom_papertype, printquality,
  printcolormode, printcolormode_intent, color_adjustment (always all seven:
  cyan, magenta, yellow, brightness, contrast, tone_x, tone_y; slider values
  unchanged), papersize, printarea_left/top/width/height, borderlessprint,
  dryingtime_between_pages, papergap, clearcoat, then Canon-internal extras
  (grayscale_through_mode, driverinfo, manualduplexprint, impression_num).
* Overhang: Canon sends no `borderlessextension`, only `printarea_*`
  (1/100 mm, negative = overhang). Level 2 (−180, −130, 10520, 15704 on 4x6)
  is Canon's default. Level 3 (Maximum: −280, −200, 10720, 15940, 2532×3765
  px) makes the printer eject a blank sheet: tested twice on 4x6 Glossy II A
  with a job identical to Canon's G03d capture. The driver offers levels 0–2
  only and lowers 3 to 2.
* B&W Warm/Cool presets: `monochrome` + `tone_x` +30/−30. Canon never sends
  warmblack/coldblack. Custom X −100…100, Y −50…50, with +Y = green per
  Canon's dialog.
* `printcolormode_intent`: `pro` for colour by default, `none` for no colour
  correction (and ICM), `mono` for B&W.
* `inputbin` is never `auto`: rear tray `inputbin_p1`, manual feed
  `inputbin_p2`. Heavy fine-art media are forced to manual feed.
* Paper gap and drying time are always `auto`; there is no job option for them.

Since then the driver sends Canon's SetConfiguration exactly (same fields,
values and order in 22 matched cases), except for Canon's internal extras.

2026-12-19, the Canon-style job (all settings in Canon's order, overhang via
`printarea_*`, seven adjustments, named trays, intent `pro`):

* Borderless 4x6 Glossy II A at Medium overhang (level 2) and plain Letter:
  correct, margins and colour as expected.
* Printing from a desktop application (Gwenview, PDF from Qt) through the
  installed queue: correct.
* **Level 3 (Maximum) overhang via `printarea_*` ejects a blank sheet**, twice,
  although the job matches Canon's own level-3 job. The older
  `borderlessextension` 3 form printed fine on 2026-12-18 (above). The driver
  offers levels 0–2.
* The 16-bit sheet above used the `borderlessextension` 3 form that printed
  fine in 8-bit, so 16-bit pages themselves are the likely problem. The driver
  sends 8-bit, as Canon's does.

2026-12-20, application-managed colour: the test chart converted on the
computer with Canon's `CN_PRO-300_G1_PhotoPaperPlusGlossyIIA.icc` (relative
colorimetric + black point compensation) and sent with
`printcolormode_intent` none matches the printer-managed (`pro`) print by eye,
apart from slightly flatter yellow and a subtle shadow shift. Offline, CUPS
and the filter pass the converted pixel values to the printer unchanged.
Canon's own driver also sends `none` for its ICM mode.

## Not yet confirmed on paper

* `tone_y` direction on paper.
* Fine-art media and the manual feed tray.
* Paper gap and drying time other than auto (Canon never sends them).
* `UserDefinitionSize` with `papersize_custom_width/height` for custom sizes.
* Paper sizes other than Letter and 4x6.
