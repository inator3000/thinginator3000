# Printing labels on a Niimbot

Thinginator prints a Thing's label straight to a Niimbot label printer from
the browser, over Bluetooth. Nothing goes through the server or Home
Assistant: the page draws each label and sends it to the printer itself
(with [niimbluelib](https://github.com/MultiMote/niimbluelib), MIT).

Where: **Labels** in the menu (`/labels`) has three tabs. **Print** is the
label page (a Thing's ⋮ → QR / label → Print label, a place's ⋮ → Labels
for everything inside, or the Things selection bar's Print labels open it
with their Things), with **Print on Niimbot** next to Print; **Printer**
connects the printer, shows its battery, the labels left on its roll and
whether its cover is open, keeps this device's print settings and prints a
test label; **Templates** is below. The QR / label dialog has **Niimbot**
for a quick print with the same printer and templates.

## Requirements

- **Chrome or Edge** on a computer (Windows, macOS, Linux, ChromeOS) or on
  **Android**. They are the browsers with Web Bluetooth. iPhone and iPad
  (every browser there is Safari underneath), Firefox and Safari do not have
  it: the page says so instead of showing the button. Print the PDF there.
- **HTTPS.** Browsers allow Bluetooth only on a secure page (or `localhost`).
- **Close the NIIMBOT app** on the phone, or force-stop it. The printer takes
  one connection at a time, and the app keeps it while it is open: the
  printer then does not appear in the picker, or reports itself busy.
- Bluetooth on, and on Android the browser allowed to find nearby devices
  (Android asks the first time).
- Tested model: **D11_H** (300 dpi, 12 mm printhead). Other Niimbot models
  niimbluelib knows may work, untested.

## Printing

1. Open the labels: **Labels → Print**, with the Things picked on the
   Things page (Print labels; a whole search goes as the search), a place's
   ⋮ → Labels, or a link with `?q=` (a saved search); add more with its
   search (a place with **Add all inside**), take one off with ✕. Choose
   **Niimbot** (the QR / label dialog's **Niimbot** is the same, for one
   Thing).
2. **Connect**, pick the printer (`D11_H-…`) in the browser's list. It stays
   connected while the tab is open; the dialog shows its battery and a
   Disconnect.
3. Choose the labels (12 × 40 mm with gaps, T12×40, is the default; other
   12 mm rolls or a custom size), the density (1–5, 3 by default) and copies
   of each. These are kept on the device.
4. Choose the **template**: what the label holds (below). The device keeps
   the one it last printed each label size with.
5. Check the preview: it is the printer's dots, one for one.
6. **Print**. The labels go out in one print, with progress and a Cancel.
   When it stops part way (out of labels, the cover opened, Cancel) it says
   which labels did not print, and **Print the N not printed** sends just
   those. A label counts as printed once the printer said all its copies
   were out; one it did not say may have printed too.

Every QR code is the label page's (the Thing's link, error correction H
where the modules stay three printer dots or more, M otherwise; never
smaller than two dots).

## Templates

Built in, drawn to fit every label size (the QR code at the left end of a
long label, on top of a squarish one; text shrinks, then is cut with "…"):

- **QR + code** (the default): the QR code and the label number.
- **QR + name + code**: the name (two lines) above the label number.
- **QR + name + place**: the name and the place it is in.
- **Big code**: the label number alone, as large as it fits.
- **Name only**: the name, for boxes and drawers.

**Labels → Templates** (the print dialog's **Templates…** and Settings →
Workspace → Labels open it) lists them with the workspace's own. Owners and editors write their own in YAML,
with the label drawn beside it as it prints and a line saying whether it
fits or which line does not; **Duplicate** turns any template into one to
edit. A workspace template is drawn for one label size and is offered for
labels of that size. Each label size has a default for the workspace (the
dialog starts with it on a device that has not printed that size yet).

```yaml
name: Shelf label
size: 12x40          # across × along the tape, mm
items:
  - qrcode: {x: 0, y: 0, size: 12}
  - text: "{name}"
    x: 13
    y: 1
    font: 9          # pt
    lines: 2
  - text: "{code} · {place}"
    x: 13
    y: 8
    font: 7
```

Places are in mm from the label's top left as it reads: `x` along the tape,
`y` across it.

- `qrcode`: `x`, `y`, `size` (the square it is drawn in the middle of).
- `text`: `x`, `y`, and `width` (mm, to the label's end by default), `font`
  (pt, 8 by default), `lines` (1–5), `align` (left, center, right), `valign`
  (where fewer lines sit: top, middle, bottom), `bold`, `mono`, `shrink`
  (smaller, down to half, before it is cut).
- `line`: `x1`, `y1`, `x2`, `y2`, `width` (mm). `rect`: `x`, `y`, `w`, `h`,
  `width`, `fill`.
- Fields in text: `{code}`, `{name}`, `{place}`, `{class}`, `{bought}`,
  `{field:Field name}` (a class field, any case); `{{` and `}}` for a brace.
  A value the Thing does not have prints as nothing.

Comments are not kept: the template is saved as data. The API is
`/api/label-templates` (`definition` as JSON; a 422 lists every problem with
where it is) and `PUT /api/label-template-defaults`.

The PDF label page (Print) is not templated: it keeps its own layout.

## When it does not print

- *The printer is busy*: close the NIIMBOT app (or another tab printing).
- *The printer does not answer*: switch it on, bring it closer, close the
  NIIMBOT app, Disconnect and Connect again.
- *Cover open*, *out of labels*, *does not recognise these labels*: as said;
  check the roll sits in the printer with its RFID tag.
- Nothing in the picker: Bluetooth off, the browser not allowed nearby
  devices, or the NIIMBOT app holding the printer.
