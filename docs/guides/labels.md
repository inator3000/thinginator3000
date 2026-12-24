# Labels, label templates, blank and custom labels, and Scan

Every Thing can carry a sticker with a QR code and its label number
(`000-042`). Scan the code with your phone and the Thing opens; type the
number and the search finds it. You can print labels on sheets, on a label
maker's roll, or straight to a Niimbot printer, even before the Things exist.

![The Labels page with a sheet to print](/screenshots/desktop-labels.webp){.shot}

## A Thing's QR code

Open a Thing's **⋮** menu and choose **QR / label**. You can download the code
as PNG or SVG, or print it.

The code holds only a link to the Thing's label number, which opens after you
sign in. Nothing else about the Thing is in it, and the code is made in your
browser, not by an outside service.

**Include workspace** (off by default) decides which workspace the link opens
in:

- **Off**: the code opens the label number in whichever workspace the person
  scanning has open. The code is smaller, with coarser squares, which suits
  small labels.
- **On**: the code names this workspace, so it opens there for any member of
  it.

The choice is kept on your device for each workspace, and applies wherever
you make codes: the QR / label dialog, the Labels page and the Niimbot
settings.

## Print labels

**Labels** in the menu (`/labels`) has two tabs: **Print** and **Templates**.

1. **Choose what to print.** The **To print** card fills in several ways:
   - search for Things and places in it (a place brings everything inside
     it);
   - on the Things page, select Things and press **Print labels**;
   - use **Labels** in a place's **⋮** menu, or a saved search.
2. **Choose where to print** in the **Print on** card:
   - **Sheets & PDF**: a label maker's roll or an A4 sheet; your browser's
     print dialog does the rest.
   - **Niimbot**: straight to a Niimbot label printer over Bluetooth, from
     Chrome or Edge. See [Printing on a Niimbot](niimbot.md).
3. **Pick a template** for the label size, and print.

The **To print** list is kept on your device for each workspace, so it is
still there when you come back. It holds up to 500 labels at a time. They
print in its order: drag a row to move it (on a phone, hold it first), or
press **Alt+↑** and **Alt+↓** on it.

**Sizes for Sheets & PDF:**

| Kind | Sizes |
| --- | --- |
| Label maker roll | 62 × 29, 29 × 90, 50 × 25 mm |
| A4 sheet | 3 × 8 (Avery L7159), 4 × 10 (Avery L7654) |
| Plain A4, cut by hand | Any label size from 15–190 × 10–280 mm, with light gray cut guides |

Text that doesn't fit shrinks, down to 5 pt, before it is cut off with "…".

## Label templates

![Label templates](/screenshots/desktop-label-templates.webp){.shot}

Each label is drawn from a template. The built-in ones fit every size:

- QR + code
- QR + name + code
- QR + name + place
- Big code
- Name only
- 3 per label · QR + code (for longer rolls)

The **Templates** tab holds your workspace's own templates. Owners and
editors write them; every member can print with them. The template you last
picked for a label size or sheet is remembered for the workspace.

### Write a template

Press **New template**. Templates are written in YAML, in millimetres, and a
new one starts like this:

```yaml
name: Shelf label
size: 12x40          # across × along the tape, in mm
items:
  - qrcode:
      x: 0
      y: 0
      size: 12
  - text: "{name}"
    x: 13
    y: 1
    font: 9
    lines: 2
  - text: "{code} · {place}"
    x: 13
    y: 8
    font: 7
```

The editor previews the label as it will print, and points out a problem at
its line, including a QR code too small to scan.

- **Items**: `qrcode`, `text`, `line` and `rect`. A text can also set
  `width`, `align`, `valign`, `bold`, `mono` and `shrink`.
- **Size**: 5 to 1000 mm across the tape, and 10 to 1000 mm along it.
- **Several Things on one label**: `repeat: N` (1–4) splits a label along its
  length into N slots, one Thing in each.

Texts can use the Thing's fields:

| Placeholder | What it prints |
| --- | --- |
| `{code}` | The label number |
| `{name}` | The name |
| `{place}` | The place it is in |
| `{path}` | Every place above it: `Garage › Shelf 2` |
| `{class}` | Its class |
| `{bought}` | When it was bought |
| `{field:Serial number}` | Any field, by its name |

Every item setting and placeholder is listed in the
[template reference](./niimbot.md#template-reference).

## Blank labels

Print labels before the Things exist, stick them on, and fill in the Things
later.

1. In **To print**, press **Add blank** and choose how many. Each blank label
   gets a code and `____` for the name. No Thing is made yet.
2. Print them and stick them on.
3. Add the Things. Each new Thing takes the next printed code, so its sticker
   is already on paper.

No code is printed twice. Add blank starts after every Thing's code and after
the highest blank label ever printed in the workspace, from any device. You
can type a first code yourself; codes that a Thing or the list already has
are skipped.

::: tip
Before printing, the app points out blank labels below the highest printed
code: they may already be on a sticker. After printing a sheet, it asks
whether the blank labels came out, before it counts them as printed.
:::

Viewers can't add blank labels.

## Custom labels

For something you print once, such as "Do not touch" or a jar's date, press
**Add custom** in **To print** and type the text. No Thing and no template is
made, and no label number is taken.

- The text fills the label, as large as fits. Choose the copies and the
  alignment, and see it at the size chosen in **Print on**.
- **Enter** adds a text of one line, and **Shift+Enter** starts a second one.
  With several lines, Enter starts another and **Ctrl+Enter** (**⌘+Enter** on a
  Mac) adds the label. On a phone, Enter always starts a line and the button
  adds it.
- It prints as typed: `{name}` stays `{name}`. There is no QR code.
- It uses only the size, not the template. With a template that puts several
  Things on one label, a custom label still gets a whole label to itself, in
  its place in the list, so the label before it may have empty slots.
- The pencil on its row changes it. On a Niimbot, **Copies of each** multiplies its
  own copies.

The text stays on your device, for this workspace, until you remove the row.
It isn't in the page's address, so a link to the list doesn't carry it to
someone else. Viewers can add custom labels too.

## Scan

**Scan** (in the Things page's header) reads codes with your camera. You can
always type a number instead.

Pick a mode in the first row:

- **Open**: Thinginator and Homebox labels open their Thing, a label number
  finds it, and anything else is searched for.
- **What's inside**: shows a card with a box's name and contents over its
  code.
- **Scan several**: collects each Thing you scan, once, for the selection bar
  (Move, Status, Add to list, …). Each new Thing buzzes, beeps and lights its
  row; a repeat plays a lower tone. The speaker button turns the beep off on
  that device.

::: tip Scan on the phone, act on the computer
The **Scan several** selection is kept on the server for your account and
workspace, so your phone's scans appear on an open computer within seconds.
:::

::: warning HTTPS needed
The camera works only when Thinginator is served over HTTPS.
:::

::: details What the QR code links to
The code holds a link to your server, written in capitals because that makes
the QR code a size smaller:

- `HTTPS://<host>/A/000-042` for a label number, or
  `HTTPS://<host>/A/<workspace>/000-042` with **Include workspace** on;
- `/things/<id>` for a Thing without a label number (with `?workspace=<id>`
  when Include workspace is on).

Labels printed with the older link, `/a/000-042?workspace=<id>`, still open
as before. Homebox's own `/a/…` labels open too.
:::
