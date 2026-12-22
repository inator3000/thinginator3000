# Export and move

You can take everything out of a workspace as a ZIP file and bring it back
in, here or in another Thinginator install: as a backup, to move Things to
another workspace, or to start over somewhere else. A CSV export gives you a
spreadsheet. Owners and editors can export.

## Export a ZIP

| To export | Do this |
| --- | --- |
| One Thing | On its page, open **⋮ → Export**. It includes everything inside it; turn on **Without what's inside** for the Thing alone. |
| Some Things | Select them on the Things page, then press **Export** in the selection bar (up to 200 Things). |
| The whole workspace | Open **Settings → General → Contents** and press **Export**. Only this one includes the workspace's lists. |

The ZIP holds the Things with their details, classes and values, tags,
purchases, maintenance and history, and every photo and document as you
uploaded it. The whole workspace's export also has every class and tag, the
default classes for new things, the lists and the maintenance rules. No
account, email, token or internal id is in it.

::: warning Not included
These stay in the old workspace, so don't delete it before you have set them
up again:

- dashboards (export them [as text](../reference/dashboard-yaml.md)) and label
  templates;
- the workspace's settings: name and picture, currency, warranty days, default
  search, and the order of the built-in fields;
- members and invites, and who made which change;
- public list links and reservations: share an imported list again by hand;
- snoozed and ignored maintenance.

The [full list](../reference/import-export.md#what-stays-behind) is in the
reference.
:::

## Import a ZIP

Only owners can import.

1. Open **Settings → General → Contents** and press **Import**.
2. Choose **Thinginator export (.zip)**, pick the file and press **Upload and
   preview**.
3. Check the preview, and choose in **Put it in** where the top-level Things
   go.
4. Press **Import**. It runs in the background, like a
   [Homebox import](./import-homebox.md), and you can close the dialog.

What happens to what's already there:

- A class you already have, by its name, is used as it is, and the fields it
  lacks are **added to it**. Classes you don't have are made.
- The preview lists every class and field it would add. For each one choose
  **Add**, **Skip** (its values are left out) or **Imported extras** (kept apart
  in a class of that name). A field you have with another type or unit goes to
  Imported extras.
- Your own classes keep their default values and links between fields.
- Label numbers already taken go to the next free numbers.
- Importing the same export again adds nothing.

## Move a workspace or a whole install

- **One workspace** to another install: export it here, and import it into a new
  workspace there, before you add things to it. Classes keep their default
  values and links, and new things get the same default classes. Look through
  what is [not included](#export-a-zip) before you delete the old one.
- **A whole install** (every workspace and account): use
  [Backup and restore](../install/backup-and-restore.md) instead.

## Export a CSV for a spreadsheet

| To export | Do this |
| --- | --- |
| What a search finds | **Export CSV** in the Things page's list menu: every Thing the search finds, with the table's columns, in its order |
| Some Things | **Export → Export CSV** in the selection bar |
| What is inside a Thing | **⋮ → Export inside as CSV** on a Thing that holds others: everything inside it, with a last row per currency of what they cost (a bill of materials) |

The file opens directly in Excel (UTF-8 with a byte order mark). Dates are
ISO (`2026-01-02`) and prices plain numbers. A cell that starts with `=`,
`+`, `-` or `@` gets a leading `'`, so no spreadsheet runs it as a formula.

::: warning CSV is one-way
A CSV file can't be imported back. Use a ZIP export to move Things.
:::

## Large exports

::: tip On a phone
The browser keeps the whole download in memory before saving it, so a very
large export may fail on a phone. Export from a computer, or in parts.
:::

For administrators: one client may start up to 6 exports a minute
(`THING_EXPORT_RATE_PER_MINUTE`), and an export's data may be up to 64 MiB
(`THING_EXPORT_MAX_JSON_BYTES`; photos and documents don't count). See
[Configuration](../install/configuration.md#import-and-export) and the
[Import and export format](../reference/import-export.md#export).
