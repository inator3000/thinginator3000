# Export and move

Everything in a workspace can leave it as a ZIP or a CSV file, and a ZIP
comes back in, here or in another Thinginator install. Exports are for the
workspace's owners and editors.

## A ZIP of Things

- **One Thing:** its ⋮ → **Export**, with everything inside it, or alone
  ("Without what's inside").
- **A selection:** select Things on the Things page, then **Export** in the
  selection bar (up to 200 Things).
- **The whole workspace:** Settings → General → Contents → **Export**. This
  one also carries the workspace's lists.

The ZIP holds the Things with their details, classes and values, tags,
purchases, maintenance and history, and every photo and document as
uploaded. No account, email, token or internal id is in it. The format is in
the [Import and export format](../reference/import-export.md#export).

Not in it: public list links and reservations (an imported list is shared
again by hand).

## Bringing a ZIP back in

Settings → General → Contents → Import → **Thinginator export (.zip)**
(owners only) takes what an Export made, in this or another install. Like a
[Homebox import](./import-homebox.md), it shows a preview first and then
runs in the background; importing the same export again adds nothing.

- Classes with the same name and the same fields are reused; any other comes
  in as a new class, with a number after its name when the name is taken
  (`Server (2)`).
- **Put it in** chooses where the top-level Things go.
- Label numbers already taken go to the next free numbers.

To move a whole workspace to another install, export it here and import it
into an empty workspace there. To move a whole install (every workspace and
account), use [Backup and restore](../install/backup-and-restore.md) instead.

## CSV for a spreadsheet

- **Export CSV** in the Things page's list menu writes every Thing the search
  finds, with the table's columns, in its order.
- **Export → Export CSV** in the selection bar writes the Things picked.
- ⋮ → **Export inside as CSV** on a Thing that holds others writes
  everything inside it, with a last row per currency of what they cost: a bill
  of materials.

The file is UTF-8 with a byte order mark (Excel opens it as it is), dates
are ISO (`2026-01-02`) and prices plain numbers. A cell that starts with
`=`, `+`, `-` or `@` gets a leading `'`, so no spreadsheet runs it as a
formula. CSV is for reading; it is not imported back.

## Limits

Exports are limited to `THING_EXPORT_RATE_PER_MINUTE` (6) per client a
minute, and an export's JSON to `THING_EXPORT_MAX_JSON_BYTES` (64 MiB; photos
and documents do not count). A very large download may not fit in a phone
browser's memory: export it from a computer, or in parts.
