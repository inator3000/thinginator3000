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
uploaded it. No account, email, token or internal id is in it.

::: info Not included
Public list links and reservations stay behind. An imported list has to be
shared again by hand.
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

- A class with the same name and the same fields is reused. Any other comes
  in as a new class, with a number after its name when the name is taken
  (`Server (2)`).
- Label numbers already taken go to the next free numbers.
- Importing the same export again adds nothing.

## Move a workspace or a whole install

- **One workspace** to another install: export it here, and import it into an
  empty workspace there.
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
