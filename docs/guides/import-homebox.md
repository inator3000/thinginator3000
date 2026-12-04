# Import from Homebox

Moving from [Homebox](https://homebox.software)? Thinginator imports its
collection export: locations, items, photos, documents, tags and maintenance.

## 1. Export from Homebox

In Homebox 0.27: **Tools → Export**. You get a ZIP with a `manifest.json`
(schema version 1).

## 2. Start the import

Only the workspace's **owners** see Import. Open it from:

- **Settings → General → Contents → Import → Homebox export (.zip)**, or
- **Import from a file** on an empty Things page, or the upload icon
  beside the × in the Add thing dialog's header.

Pick the ZIP. It is uploaded and read on the server (up to 1 GiB by default),
and a **preview** says what would come in: places, things, photos,
documents, tags, maintenance entries, label numbers already taken, Things an
earlier import already brought in, and warnings. Nothing is imported yet.

Choose:

- the **currency** Homebox's prices and maintenance costs are in (the
  workspace's default when none is picked);
- when some label numbers are taken here, **Skip existing (by asset id)**:
  off, such a Thing gets the next free number above the export's own; on, it
  is skipped (what it holds goes to the nearest imported place above);
- **Tag imported things**: tags every imported Thing gets (`homebox` to
  start with).

## 3. Let it run

Start it. The import runs in the background with its progress shown: you can
close the dialog, and Import opens again on an import that is not finished.
A restart or a deploy in the middle leaves whole Things only, and the next
attempt carries on where it stopped.

Importing the **same export again adds nothing**: each Thing remembers its
Homebox id.

## How Homebox maps

| Homebox | Thinginator |
| --- | --- |
| Location | a place, inside its parent location |
| Item | a Thing in its location |
| Archived or sold item | status **gone** |
| Labels (tags) | tags, with Homebox's tree, icons (the closest of the app's) and colors (the nearest of the app's) |
| Photos and attachments | photos and documents, checked and thumbnailed as uploads are |
| Maintenance entries | the Thing's maintenance: done on their completed date, else planned for their scheduled date |
| Asset id | label number |
| Description, warranty details, lifetime warranty, insured, the sale, custom fields | written into the Thing's notes |

Values beyond a Thing's bounds (quantity up to 1,000,000, 200-character
names, 20,000-character notes, 32 tags) are cut to fit, with a warning.

## Large exports

The server's limits are in [Configuration](../install/configuration.md#import-and-export):
`THING_IMPORT_MAX_BYTES` (1 GiB upload), `THING_IMPORT_MAX_THINGS` (20,000
items and locations) and others. A refusal names the limit it passed: import
the export in parts, or raise that limit. A [reverse proxy](../install/reverse-proxy.md)
in front must accept the upload's size.

Every detail of the import (what is read, the limits, how a run resumes) is
in the [Import and export format](../reference/import-export.md#import-from-homebox).
