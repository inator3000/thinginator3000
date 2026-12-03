# Labels, label templates, blank labels and Scan

Every Thing can carry a label with a QR code and its label number
(`000-042`). Scanning the code opens the Thing; the number alone finds it.

![The Labels page with a sheet to print](/screenshots/desktop-labels.webp){.shot}

## QR codes

A Thing's ⋮ → **QR / label** shows its code, to download as PNG or SVG or to
print. The code is made in the browser (no QR service) and holds only a link
to the label number's page in its workspace, `/a/000-042?workspace=<id>`
(`/things/<id>` for a Thing without a number), which opens after sign-in.
Nothing else about the Thing is in it.

## The Labels page

**Labels** in the menu (`/labels`) has two tabs.

**Print** holds what to print on the left: Things and places added with its
search (a place brings everything inside it), or what arrived from the Things
page's selection (Print labels), a place's ⋮ → Labels or a saved search. Each
Thing opens from its row. The list is kept on the device for each workspace,
so Labels from the menu shows it again; at most 500 labels at a time.

Beside it, the **Print on** card says where they go:

- **Sheets & PDF:** a label maker's roll (62 × 29, 29 × 90, 50 × 25 mm) or an
  A4 sheet (3 × 8, Avery L7159; 4 × 10, Avery L7654; or plain A4 cut by hand,
  at a label size you type, 15–190 × 10–280 mm, with light gray cut guides).
  The browser's print dialog does the rest.
- **Niimbot:** straight to a Niimbot label printer over Bluetooth from Chrome
  or Edge, with its battery, the labels left on the roll, density, copies, a
  test label and a print offset. See [Printing on a Niimbot](niimbot.md).

A label's words shrink, down to 5 pt, before they are cut with "…".

## Label templates

![Label templates](/screenshots/desktop-label-templates.webp){.shot}

Each label is drawn from a template. The built-in ones (QR + code,
QR + name + code, QR + name + place, Big code, Name only, and
"3 per label · QR + code" for longer rolls) fit every size. **Templates**, the
page's second tab, holds the workspace's own, written in YAML in millimetres:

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

This is what **New template** starts with. Items are `qrcode`, `text`, `line`
and `rect`; a text may also set `width`, `align`, `valign`, `bold`, `mono` and
`shrink`. Texts take the Thing's fields: `{code}` (its label number),
`{name}`, `{place}` (the place it is in), `{path}` (every place above it,
`Garage › Shelf 2`), `{class}`, `{bought}` and `{field:Serial number}`. The editor previews the label as it prints
and names a problem at its line, a QR code too small to scan included.
`repeat: N` (1–4) splits a label along its length into N slots, a Thing in
each. A label may be any size from 5 to 1000 mm across the tape and 10 to
1000 mm along it.

Owners and editors write templates; every member prints with them. The
template last picked for a label size or sheet is kept for the workspace.

## Blank labels

Print labels before the Things exist, stick them on, and fill in the Thing
later. **Add blank** in To print adds N labels, each with a code and `____`
for the name; no Thing is made. Each new Thing then takes the next printed
code, so its sticker is already on paper.

Add blank starts past every Thing's code and past the highest blank label
printed in the workspace, from any device, so no sticker is printed twice.
You may type a first code; codes a Thing or the list already has are skipped.
Printing raises that mark and never lowers it. Before printing, labels below
the mark are pointed out (they may already be on a sticker), and after a
sheet print the app asks whether the blank labels came out before it moves
the mark. Viewers have no Add blank.

## Scan

**Scan** (in the Things page's header) reads codes with the camera; the page
needs HTTPS for it, and a number can always be typed instead. Its first row
is the mode:

- **Open:** our labels and Homebox labels open their Thing, a label number
  finds it, anything else is searched for.
- **What's inside:** a card with a box's name and contents over its code.
- **Scan several:** gathers each Thing scanned once for the selection bar
  (Move, Status, Add to list, …). The selection is kept on the server per
  account and workspace, so a phone's scans appear on an open computer within
  seconds. Each new Thing buzzes, beeps and lights its row; a repeat plays a
  lower tone. The speaker button turns the beep off on that device.
