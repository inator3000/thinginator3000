# Printing labels on a Niimbot

Thinginator prints a Thing's label straight to a Niimbot label printer from
the browser, over Bluetooth. Nothing goes through the server or Home
Assistant: the page draws each label and sends it to the printer itself
(with [niimbluelib](https://github.com/MultiMote/niimbluelib), MIT).

Where: **Labels** in the menu (`/labels`) has two tabs. **Print** is the
label page (a Thing's ⋮ → QR / label → Print label, a place's ⋮ → Labels
for everything inside, or the Things selection bar's Print labels open it
with their Things): what to print on the left, and beside it one **Print
on** card with **Niimbot** or **Sheets & PDF**. For the Niimbot the card
holds everything: the printer (Connect, Disconnect, which printer it is,
its battery, the labels left on its roll and whether its cover is open, and
**Test label…**), this device's print settings, the template, the preview
and the one **Print N labels**. **Templates** is below. **Print label** in
a Thing's QR / label dialog opens this page for that Thing, printing the
way it last did.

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
   **Niimbot**.
2. **Connect**, pick the printer (`D11_H-…`) in the browser's list. It stays
   connected while the tab is open; the card shows its model and name, its
   battery and the labels left, and a Disconnect.
3. **Printer settings** (once a printer is connected) holds the labels
   (12 × 40 mm with gaps, T12×40, is the default; other 12 mm rolls or a
   custom size), the density (1–5, 3 by default), the **print offset**
   (below, under Test label) and Include workspace; the card holds the
   copies of each. These are kept on the device.
4. Choose the **template**: what the label holds (below). The template
   last picked for a label size is kept for the workspace: the next print of
   that size starts with it, for every member on any device (a viewer's pick
   lasts for the visit only).
5. Check the preview: it is the printer's dots, one for one.
6. **Print**. The labels go out in one print, with progress and a Cancel.
   When it stops part way (out of labels, the cover opened, Cancel) it says
   which labels did not print, and **Print the N not printed** sends just
   those. A label counts as printed once the printer said all its copies
   were out; one it did not say may have printed too.

## Test label

**Test label…** in the printer's row shows a calibration label for the
label size chosen, drawn at the printer's own dots (300 dpi on the D11_H)
the same way as the labels, enlarged and at about its real size, and
**Print test label** prints one with the density chosen. It borrows the idea
of printers' own self-test pages; each part answers one question:

- a one-dot **frame** at the label's very edge: the print starts and ends on
  the label (a side missing: the label sits off the printhead, or the feed
  is short; see the print offset below);
- a filled **square in each corner**, all four the same distance in: unequal
  gaps on the print say how far it is off, and which way;
- a millimetre **ruler** along the top, every fifth tick longer: the label's
  length as it printed;
- **lines** 1, 2, 3 and 4 dots wide, down the label and across it: the
  thinnest line a print keeps;
- a **checker** of single dots over one of two-dot squares: the density
  (even grey at the right one, blotted when too dark, white streaks when too
  light or when a printhead dot no longer prints);
- **text** at 4 pt and up, each saying its size: the smallest that reads;
- the size, resolution and density along the bottom.

### Calibrating the print offset

A printer may print a few dots off the middle of the label: the frame
misses a side and the corner squares sit nearer one edge than the
opposite one. **Printer settings → Print offset** moves every print (the
labels and the test label, and the test label's preview with them) by
whole printer dots, up to 10 either way (a dot is about 0.085 mm at
300 dpi). What it moves off the label is cut off; what it uncovers stays
blank. The directions are as the test label reads, the ruler at the top:

- **Across** (along the printhead, the 12 mm side): `+` moves the print
  down, `−` up. Frame cut off at the top, or the top squares nearer the top
  edge than the bottom squares are to the bottom edge? Increase it. The
  bottom line missing, or the bottom squares nearer their edge? Decrease it.
- **Along** (along the feed, the label's length): `+` moves the print to
  the right, `−` to the left, the same way by the left and right sides.

To calibrate: print the test label and compare a corner square's gap to
the top edge with its gap to the bottom edge. Change Across by half the
difference, in dots (about 12 to a millimetre at 300 dpi): add half of
the bottom gap less the top gap to what is set, a negative step when the
print sits low. Print again and repeat until all four squares sit the
same distance in and the frame shows on every side. Along the same way,
adding half the right gap less the left gap. 0 and 0 print as drawn.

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
- **3 per label · QR + code**: three Things on one label, each a third of
  it: its QR code (about 9 mm on 12 × 40) with the label number under it.
  Offered for labels 30 mm long or more.

**Labels → Templates** (the print dialog's **Templates…** and Settings →
Workspace → Labels open it) lists them with the workspace's own. Owners and editors write their own in YAML,
with the label drawn beside it as it prints and a line saying whether it
fits or which line does not; **Duplicate** turns any template into one to
edit. A workspace template is drawn for one label size and is offered for
labels of that size. The template last picked for a label size, or for a
sheet stock, is kept for the workspace, and the next print starts with it
(a viewer's pick lasts for the visit only).

```yaml
name: Shelf label
size: 12x40          # across × along the tape, mm
items:
  - qrcode:
      x: 0
      y: 0
      size: 12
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
`y` across it. A `size` may be 5 to 1000 mm across and 10 to 1000 along,
whatever the printer: the label is drawn in the browser at the printer's
dots, and a canvas holds 32,767 a side (1000 mm up to about 830 dpi). A
printer prints across only as wide as its printhead; with one connected,
the previews are what it prints, and the editor and the print card say what
it leaves blank of a wider label. With none connected, they draw the whole
label (at 300 dpi), up to the widest printhead of a printer the app can
drive (the ET10's, 200 mm), and the built-in templates are laid out across
all of it. A model niimbluelib does not know is printed for as a D11_H (12 mm
across), and the warning says so.

`repeat: N` (1–4, 1 when left out) prints N Things on one label: the label
is split along its length into N equal slots and the items are placed in a
slot (`x` from the slot's start, `width` to its end), drawn for the next
Thing in each. A dashed line of one dot marks the cut after each Thing,
left out where it would touch what a slot holds. Seven Things print on 3
labels with `repeat: 3` (**Print 7 labels on 3**); **Copies of each** gives
each copy a slot of its own; the last label's spare slots stay blank. What
did not print is still said by Thing. On **Sheets & PDF** each sheet label
holds N Things the same way.

- `qrcode`: `x`, `y`, `size` (the square it is drawn in the middle of).
- `text`: `x`, `y`, and `width` (mm, to the label's end by default), `font`
  (pt, 8 by default), `lines` (1–5), `align` (left, center, right), `valign`
  (where fewer lines sit: top, middle, bottom), `bold`, `mono`, `shrink`
  (smaller, down to half, before it is cut).
- `line`: `x1`, `y1`, `x2`, `y2`, `width` (mm). `rect`: `x`, `y`, `w`, `h`,
  `width`, `fill`.
- Fields in text: `{code}`, `{name}`, `{place}` (the place it is in),
  `{path}` (every place it is in, outermost first: `Garage › Shelf 2`),
  `{class}`, `{bought}`, `{field:Field name}` (a class field, any case); <code v-pre>{{</code> and <code v-pre>}}</code> for a brace.
  A value the Thing does not have prints as nothing.

Comments are not kept: the template is saved as data. The API is
`/api/label-templates` (`definition` as JSON; a 422 lists every problem with
where it is) and `PUT /api/label-template-defaults`.

**Sheets & PDF** draws its labels with a template too: any of them, the
built-in ones drawn for the sheet's label (the code beside the text), a
workspace's at its own size scaled to the label, in the label's middle. They
are drawn, not printed dot by dot: sharp on any printer. Each label stock
starts with the template last picked for it, kept for the workspace
(`sheet:<stock>`); QR + name + code until one is chosen.
Whether a label shows where its Thing lives is its template's (`{place}` or
`{path}` in its text): QR + name + place shows the place.

Its words get smaller where they do not fit, down to 5 pt as printed, before
they are cut with "…"; on a short label a built-in template's QR code gives
way a little (not under 12 mm) so the code beside it stays whole and readable.

**A4 sheet, cut yourself** prints on plain paper or a whole-page sticker:
type the label's **Width** and **Height** (15–190 × 10–280 mm; kept on the
device; a workspace template picked brings its own size, else 50 × 25 mm).
The labels fill the page edge to edge inside an 8 mm margin (50 × 25 mm: 3 ×
11 to a page), with a light grey hairline printed along every cut, on the
line two labels share, in their blank edge.

## When it does not print

- *The printer is busy*: close the NIIMBOT app (or another tab printing).
- *The printer does not answer*: switch it on, bring it closer, close the
  NIIMBOT app, Disconnect and Connect again.
- *Cover open*, *out of labels*, *does not recognise these labels*: as said;
  check the roll sits in the printer with its RFID tag.
- Nothing in the picker: Bluetooth off, the browser not allowed nearby
  devices, or the NIIMBOT app holding the printer.
