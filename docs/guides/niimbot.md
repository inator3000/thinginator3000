# Printing labels on a Niimbot

Print your Things' labels straight to a Niimbot label printer from the
browser, over Bluetooth. Nothing goes through the server or Home Assistant:
the page draws each label and sends it to the printer itself.

Everything happens on the **Labels** page (`/labels`), in the **Print on**
card with **Niimbot** chosen: connecting the printer, its settings, the
template, a preview, and the **Print** button.

## What you need

- **Chrome or Edge** on a computer (Windows, macOS, Linux, ChromeOS) or on
  **Android**. These are the browsers with Web Bluetooth.
- **HTTPS**: browsers allow Bluetooth only on a secure page (or
  `localhost`).
- **Bluetooth on**. On Android, allow the browser to find nearby devices when
  it asks the first time.
- **The NIIMBOT app closed** on your phone (or force-stopped). The printer
  takes one connection at a time, and the app holds it while it is open.

::: warning iPhone, iPad, Firefox and Safari
These have no Web Bluetooth (every browser on iPhone and iPad is Safari
underneath). The page says so instead of showing the Niimbot option. Print a
PDF on **Sheets & PDF** there instead.
:::

::: info Tested printer
Tested with the **D11_H** (300 dpi, 12 mm printhead). Other Niimbot models
that [niimbluelib](https://github.com/MultiMote/niimbluelib) (MIT) knows may
work, but are untested.
:::

## Print labels

1. **Pick the Things.** Open **Labels → Print** with the Things you want:
   - select them on the Things page and press **Print labels** (a whole
     search goes as the search);
   - use **Labels** in a place's **⋮** menu, for everything inside it;
   - use **⋮ → QR / label → Print label** on a Thing's page;
   - or open a link with `?q=` (a saved search).

   Add more with the search in **To print** (for a place, **Add all
   inside**), and remove one with **✕**.
2. **Choose Niimbot** in the **Print on** card.
3. **Connect** and pick your printer (`D11_H-…`) in the browser's list. It
   stays connected while the tab is open. The card then shows the model and
   name, its battery, the labels left on the roll, whether the cover is open,
   and **Disconnect**.
4. **Check the printer settings** (see below) and the number of **Copies of
   each**.
5. **Choose a template**: what the label shows (see [Templates](#templates)).
6. **Check the preview.** It shows the printer's dots one for one.
7. **Print.** The labels go out in one print, with progress and a **Cancel**
   button.

If printing stops partway (out of labels, the cover opened, or you pressed
Cancel), the page tells you which labels did not print, and **Print the N not
printed** sends just those.

::: tip
A label counts as printed once the printer confirms all its copies are out.
One it didn't confirm may have printed too, so check the last label before
reprinting.
:::

**Print label** in a Thing's **QR / label** dialog opens this page for that
Thing, printing the way it did last time.

### Printer settings

**Printer settings** appears once a printer is connected. These settings are
kept on your device:

| Setting | Default | What it does |
| --- | --- | --- |
| **Labels** | 12 × 40 mm with gaps (T12×40) | The roll: other 12 mm rolls, or a **Custom size** |
| **Density** | 3 | 1–5; darker print at higher numbers |
| **Print offset** | 0 and 0 | Moves every print by whole printer dots ([calibrate it](#calibrating-the-print-offset)) |
| **Include workspace** | Off | Whether the QR code's link names the workspace ([see Labels](./labels.md#a-thing-s-qr-code)) |

The template you last picked for a label size is remembered for the
workspace: the next print of that size starts with it, for every member on
any device. A viewer's pick lasts only for the visit.

## When it does not print

| What you see | What to do |
| --- | --- |
| The printer is busy | Close the NIIMBOT app, or another tab that is printing |
| The printer does not answer | Switch it on, bring it closer, close the NIIMBOT app, then **Disconnect** and **Connect** again |
| Cover open, out of labels, or "does not recognise these labels" | Fix what it says; check the roll sits in the printer with its RFID tag |
| Nothing in the browser's list of printers | Turn Bluetooth on, allow the browser to find nearby devices, or close the NIIMBOT app |

## Test label

The **Test label** button in the printer's row shows a calibration label for
the chosen label size, drawn at the printer's own dots (300 dpi on the
D11_H), enlarged and at about its real size. **Print test label** prints one
at the chosen density.

Each part of the test label answers one question:

| Part | What it tells you |
| --- | --- |
| A one-dot **frame** at the label's edge | Whether the print starts and ends on the label. A side missing means the label sits off the printhead or the feed is short; see the print offset below |
| A filled **square in each corner**, all the same distance in | Unequal gaps show how far the print is off, and which way |
| A millimetre **ruler** along the top (every fifth tick longer) | The label's length as it printed |
| **Lines** 1, 2, 3 and 4 dots wide, down and across | The thinnest line a print keeps |
| A **checker** of single dots over two-dot squares | The density: even grey when right, blotted when too dark, white streaks when too light or when a printhead dot no longer prints |
| **Text** from 4 pt up, each saying its size | The smallest text that reads |
| A line along the bottom | The size, resolution and density used |

### Calibrating the print offset

Some printers print a few dots off the middle of the label: the frame misses
a side, and the corner squares sit nearer one edge than the other.
**Printer settings → Print offset** moves every print (the labels, the test
label, and its preview) by whole printer dots, up to 10 either way. At
300 dpi a dot is about 0.085 mm, so about 12 dots make a millimetre.

Directions are as the test label reads, with the ruler at the top:

- **Across** (the 12 mm side, along the printhead): `+` moves the print down,
  `−` moves it up.
- **Along** (the label's length, along the feed): `+` moves the print right,
  `−` moves it left.

To calibrate:

1. Print the test label.
2. Measure a corner square's gap to the top edge and to the bottom edge.
3. Add half of (bottom gap − top gap), in dots, to **Across**. The step is
   negative when the print sits low.
4. Do the same for **Along** with half of (right gap − left gap).
5. Print again, and repeat until all four squares sit the same distance in
   and the frame shows on every side.

What the offset moves off the label is cut off; what it uncovers stays blank.
0 and 0 print as drawn.

## Templates

A template decides what a label shows. The built-in ones fit every label
size: the QR code sits at the left end of a long label and on top of a
squarish one, and text shrinks, then is cut with "…".

| Template | What it prints |
| --- | --- |
| **QR + code** (default) | The QR code and the label number |
| **QR + name + code** | The name (two lines) above the label number |
| **QR + name + place** | The name and the place it is in |
| **Big code** | The label number alone, as large as it fits |
| **Name only** | The name, for boxes and drawers |
| **3 per label · QR + code** | Three Things on one label, each with its QR code (about 9 mm on 12 × 40) and label number. Offered for labels 30 mm long or more |

**Labels → Templates** lists them together with your workspace's own. The
print card's **Templates…** and **Settings → General → Labels** open it too.

Owners and editors can write templates in YAML. The editor draws the label
beside it as it prints, and says whether it fits or which line doesn't.
**Duplicate** turns any template into one you can edit. A workspace template
is drawn for one label size and is offered for labels of that size.

### Template reference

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

Positions are in mm from the label's top left as it reads: `x` along the
tape, `y` across it.

| Item | Settings |
| --- | --- |
| `qrcode` | `x`, `y`, `size` (the square it is drawn in the middle of) |
| `text` | `x`, `y`; `width` (mm, to the label's end by default), `font` (pt, 8 by default), `lines` (1–5), `align` (left, center, right), `valign` (where fewer lines sit: top, middle, bottom), `bold`, `mono`, `shrink` (smaller, down to half, before it is cut) |
| `line` | `x1`, `y1`, `x2`, `y2`, `width` (mm) |
| `rect` | `x`, `y`, `w`, `h`, `width`, `fill` |

Fields in a text:

- `{code}`, `{name}`, `{place}` (the place it is in), `{path}` (every place
  it is in, outermost first: `Garage › Shelf 2`), `{class}`, `{bought}`;
- `{field:Field name}`: a class field, in any case;
- <code v-pre>{{</code> and <code v-pre>}}</code> for a literal brace.

A value the Thing doesn't have prints as nothing. Comments are not kept: the
template is saved as data.

**Several Things on one label.** `repeat: N` (1–4, default 1) splits the label
along its length into N equal slots. Items are placed within a slot (`x` from
the slot's start, `width` to its end), with the next Thing in each. A dashed
one-dot line marks the cut after each Thing, except where it would touch what
a slot holds.

- Seven Things print on 3 labels with `repeat: 3` (**Print 7 labels on 3**).
- **Copies of each** gives each copy a slot of its own.
- The last label's spare slots stay blank.
- What did not print is still reported by Thing.
- On **Sheets & PDF**, each sheet label holds N Things the same way.

**Label size.** A `size` can be 5 to 1000 mm across and 10 to 1000 mm along,
whatever the printer. A printer prints across only as wide as its printhead:
with one connected, the previews show what it will print, and the editor and
the print card say what it leaves blank of a wider label. With none
connected, they draw the whole label (at 300 dpi), up to the widest printhead
the app can drive (the ET10's, 200 mm). A model niimbluelib doesn't know is
printed for as a D11_H (12 mm across), and a warning says so.

::: details Technical notes
- The label is drawn in the browser at the printer's dots. A canvas holds at
  most 32,767 dots a side, so 1000 mm works up to about 830 dpi.
- Every QR code holds the Thing's link (the same as on the Labels page), with
  error correction H where its modules stay three printer dots or more, M
  otherwise, and never smaller than two dots.
- The API is `/api/label-templates` (`definition` as JSON; a 422 lists every
  problem with where it is) and `PUT /api/label-template-defaults`.
:::

## Sheets & PDF

**Sheets & PDF** draws labels with a template too: any built-in one, drawn
for the sheet's label (the code beside the text), or a workspace template at
its own size, scaled to the label and centred. The labels are drawn, not
printed dot by dot, so they are sharp on any printer.

- Each label stock starts with the template last picked for it, kept for the
  workspace; **QR + name + code** until you choose one.
- Whether a label shows where its Thing lives depends on the template
  (`{place}` or `{path}` in its text): **QR + name + place** shows the place.
- Words shrink where they don't fit, down to 5 pt as printed, before they are
  cut with "…". On a short label, a built-in template's QR code gets a little
  smaller (never under 12 mm) so the text beside it stays whole and readable.

**A4 sheet, cut yourself** prints on plain paper or a whole-page sticker:

1. Type the label's **Width** and **Height** (15–190 × 10–280 mm). These are
   kept on your device. A workspace template brings its own size; otherwise
   it starts at 50 × 25 mm.
2. Print. The labels fill the page edge to edge inside an 8 mm margin
   (50 × 25 mm gives 3 × 11 to a page), with a light grey hairline along
   every cut, in the labels' blank edge.
