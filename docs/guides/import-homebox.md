# Import from Homebox

Moving from [Homebox](https://homebox.software)? You can bring your whole
Homebox collection over in one go: locations, items, photos, documents, tags
and maintenance. You see a preview of what will come in before anything is
imported, and you can import the same export again safely.

::: info Who can import
Only the workspace's **owners** see **Import**. Imports are off in the
[public demo](../demo.md).
:::

## Export from Homebox

1. In Homebox (0.27), open **Tools → Export**.
2. Save the ZIP it gives you. It holds a `manifest.json` and your files.

## Upload and preview

1. In Thinginator, open **Settings → General → Contents** and press **Import**.
   On an empty **Things** page you can press **Import from a file** instead,
   or the upload icon beside the × in the **Add thing** dialog's header.
2. Choose **Homebox export (.zip)**.
3. Pick the ZIP or drop it into the dialog, then press **Upload and preview**.
   Keep the dialog open while it uploads (up to 1 GB by default).

The preview counts what the export holds: Things (its locations among them),
photos, documents, tags and maintenance entries. It also tells you about Things that an earlier
import already brought in, and lists any warnings. Nothing is imported yet;
**Discard** throws the upload away.

## Choose the options

- **Prices are in**: Homebox stores no currency, so pick the one its purchase
  and sale prices and maintenance costs are in. Your workspace's default
  currency is preselected.
- **Tag imported things**: tags every imported Thing gets next to its Homebox
  tags. It starts with `homebox`, so you can find everything the import
  brought in; clear it if you don't want that.
- **Skip existing (by asset id)**: shown only when some of the export's asset
  ids are already used as label numbers here.
  - Off (default): your Things keep their numbers, and the imported ones get
    the next free numbers.
  - On: an imported Thing whose number is taken is left out. What it holds
    goes to the nearest imported place above it.

## Run the import

1. Press **Import**. A progress bar shows how many Things are done.
2. You can close the dialog: the import keeps running on the server. Opening
   **Import** again takes you back to it.
3. When it finishes, the dialog lists what was imported and any warnings, for
   example files that were skipped.

::: tip Importing again is safe
Each imported Thing remembers its Homebox id, so importing the same export
again adds nothing new.

If the server restarts during an import, the import picks up where it
stopped by itself, within a few minutes. If it stops with an error, the Things
already imported stay: press **Carry on** to import the rest.
:::

## What comes over

| In Homebox | In Thinginator |
| --- | --- |
| Location | A Thing, inside its parent location, holding what it held |
| Item | A Thing in its location |
| Archived or sold item | A Thing with status **gone** |
| Labels | Tags, with Homebox's tree, the closest matching icons and the nearest colors |
| Photos and attachments | Photos and documents, checked and thumbnailed like any upload |
| Maintenance entries | The Thing's maintenance: done on the completed date, or planned for the scheduled date |
| Asset id | Label number |
| Description, warranty details, lifetime warranty, insured, sale, custom fields | Written into the Thing's notes |

A value that doesn't fit a Thing is shortened, with a warning, so every
imported Thing can be edited and saved as it is. A Thing holds up to a
quantity of 1,000,000, a 200-character name, 20,000 characters of notes and
32 tags. Homebox's own thumbnails are skipped: Thinginator makes its own.

## Large exports

If an export is too big, the upload is refused with a message that names the
limit it hit. You can then import the export in parts, or ask your server's
administrator to raise that limit.

For administrators, the main limits are:

| Setting | Default | What it limits |
| --- | --- | --- |
| `THING_IMPORT_MAX_BYTES` | 1 GiB | Size of the uploaded ZIP |
| `THING_IMPORT_MAX_THINGS` | 20,000 | Items and locations in one export |
| `THING_IMPORT_MAX_JSON_BYTES` | 16 MiB | Size of the export's data files (about 10,000 Homebox items) |

All import limits are in [Configuration](../install/configuration.md#import-and-export).
A [reverse proxy](../install/reverse-proxy.md) in front of Thinginator must
accept an upload of that size too.

::: details How the import works
The server reads the ZIP without unpacking it and imports one Thing at a
time, so a restart or a deploy leaves only whole Things behind. Tags get
Homebox's tree, icons and colors after the last Thing, and only where a tag
has none yet. The upload, the checks and the API are described in
[Import and export format](../reference/import-export.md#import-from-homebox).
:::
