# Import and export

A workspace's Things, with everything recorded on them, its classes, tags,
lists and maintenance rules can leave it as a ZIP and come back, here or in
another Thinginator3000. [What stays behind](#what-stays-behind) lists the
rest. A CSV file is for a spreadsheet and goes one way. Homebox exports come
in the same way as a ZIP.

This page is the technical reference: what the files hold, what the server
checks and which API calls are behind the buttons. For the steps in the app,
see the guides [Import from Homebox](../guides/import-homebox.md) and
[Export and move](../guides/export.md).

Contents:

- [Import from Homebox](#import-from-homebox)
- [Export](#export) and [CSV for a spreadsheet](#csv-for-a-spreadsheet)
- [Import of a Thinginator export](#import-of-a-thinginator-export)
- [Server limits](#server-limits)

## Import from Homebox

Thinginator takes Homebox's collection export: in Homebox 0.27,
**Tools → Export**, a ZIP with a `manifest.json` of schema version 1.

### Where it starts

- **Settings → General → Contents → Import → Homebox export (.zip)**.
- **Import from a file** on an empty Things page.
- The upload icon beside the × in the **Add thing** dialog's header, when the
  dialog opens from Things, the dashboard, Places or a label's page (not from
  **Add inside**).

Only the workspace's owners see Import. The import runs on the server:
closing the dialog leaves it running, and Import opens again on an import
that is not finished.

### Upload and preview

The upload is the ZIP itself as the request body: `POST /api/imports/homebox`
with `application/zip`. It is streamed to
`thing-files/.imports/<workspace id>/<import id>.zip`, under the same
[disk reserve](../install/configuration.md#files) as photos and documents.

The archive is never unpacked. Only the export's own entries are read, each
with a bounded read; other names (`../`, other folders) are ignored. The
upload is refused when it passes one of the [server limits](#server-limits),
and the refusal names the limit it passed in `params.limit`.

The upload answers a preview, and nothing is imported until an owner starts
the import. The preview counts:

- Things, photos, documents, tags and maintenance entries;
- asset ids already taken in the workspace;
- Things an earlier run already imported;
- warnings.

### The run

The app's background worker imports **one Thing per transaction**: the Thing
with its tags, photos, documents, history and the import's progress.

- Photos go through the same checks and thumbnails as an upload. A file that
  is not what it claims is skipped with a warning.
- An attachment listed more than once is imported once, with the first Thing
  that lists it.
- One import stores at most `THING_IMPORT_MAX_UNCOMPRESSED_BYTES` of files
  (originals and thumbnails, `result.stored_bytes`). A file beyond that is
  skipped with a warning.
- A crash or a deploy mid-run leaves whole Things only. The next attempt
  carries on with the Things no attempt has handled yet (imported or skipped),
  each counted once.
- Each Thing records its Homebox id, so importing the same export again adds
  nothing.

**Asset ids.** A Thing whose asset id is already taken gets the next free
number above the export's own (default). With **Skip existing (by asset id)**
it is skipped instead, and what it holds goes to the nearest imported place
above it.

**Tags.** After the last Thing, the tags get Homebox's tree, icons and colors,
only where a tag has none yet:

- tree: each tag goes under the tag Homebox put it under (`tag_children`);
- icon: the kit's icon that draws the same thing; one with no match is left
  out with a warning;
- color: the nearest of the app's named colors.

A tag that no imported Thing carries and no other tag sits under is not made.

### Mapping

| Homebox | Thinginator |
| --- | --- |
| Location | A Thing like any other; the parent link is kept |
| Item | A Thing in its location |
| Archived or sold item | Status `gone` |
| Prices | In the currency picked at the start (the workspace's default when none is picked) |
| Maintenance entries | The Thing's maintenance entries: done on their completed date, else planned for their scheduled date; cost in the import's currency; at most 500 a Thing |
| Description, warranty details, lifetime warranty, insured, the sale, custom fields | Written into the notes |

Values beyond a Thing's own bounds are clamped to them with a warning, so
every imported Thing can be edited and saved as it is:

| Value | Bound |
| --- | --- |
| Quantity | 1,000,000 |
| Name and other details | 200 characters |
| Notes | 20,000 characters |
| Tags | 32 |

::: tip Reverse proxy
A reverse proxy in front must accept the upload's size. Nginx Proxy Manager's
default `client_max_body_size` is 2000m, enough for the 1 GiB default limit.
See [Reverse proxy](../install/reverse-proxy.md).
:::

## Export

| Where | What it exports | API |
| --- | --- | --- |
| **⋮ → Export** on a Thing's page | The Thing with everything inside it; with **Without what's inside**, the Thing alone | `GET /api/things/<id>/export` (`?contents=false` for the Thing alone) |
| **Settings → General → Contents → Export** | The whole workspace | `GET /api/export` |
| **Export** in the Things page's selection bar | The Things picked | `POST /api/things:export` with `{ids, contents, hide_outside_names}` |

- The workspace's owners and editors can export.
- A client may start at most `THING_EXPORT_RATE_PER_MINUTE` (6) exports a
  minute; past it the answer is 429 with `Retry-After`.
- The Things picked: up to 200, no lists. One the workspace does not have
  fails the export with 404.
- A part of a workspace (a Thing, the Things picked) carries what its Things
  need and nothing else: see [What stays behind](#what-stays-behind).

### What the ZIP holds

**`manifest.json`**: `format` (`thinginator-export`), `version` (5),
`export_id`, `exported_at`, `app_version`, `default_currency`.

**`things.json`**:

- `classes`: every class of the workspace. In the export of a part, the ones
  its Things carry, those they extend, those their slots accept and those
  whose fields theirs follow. Each has its `name`, `description`,
  `name_template`, `counted`, the class it `extends` and its `fields`: type,
  unit, required, a choice's options, a slot's limits and what it accepts, and
  since version 5:
  - `default`: the value a new Thing gets;
  - `follows`: `{"field": "f3"}` for a field of the export, or
    `{"column": "price"}` for one of a Thing's own.
- `builtin`: the workspace's hidden built-in fields and its custom fields.
- `default_classes` (the whole workspace's export only, since version 5): the
  classes a new Thing gets, in order.
- `things`, parents before what they hold. Each has status, quantity, maker,
  model, serial number, purchase, warranty, notes, tags, asset id, classes and
  values, slot and slot limits, which built-in blocks show, photos (the cover
  first), documents, history, `created_at` and, since version 5, `updated_at`.
  Each photo and document has its `added_at` (since version 5). Plus:
  - `unfollowed` (since version 5): the fields that follow another but were
    changed by hand on this Thing, and follow no more there.
  - `maintenance_series` (since version 3): repeating maintenance. Each has an
    `id` of the export's own (`s1`), title, notes, cost and currency, `every`
    with its `unit`, `anchor` and `starts_on`.
  - `maintenance`: maintenance entries with title, notes, cost and currency,
    `scheduled_on`, `done_on`, and since version 3 `skipped_on` and the
    `series` it belongs to.
  - `purchases`: each time the Thing was bought, in the order recorded, with
    `purchased_at`, `vendor`, `link`, `quantity`, `total` and `currency`. Since
    version 5 the one the Thing's own purchase fields show is `shown`, and
    `receipt` names the document that is its receipt, by its `file`.
- `tags` (since version 4): every tag of the workspace, parents first. In the
  export of a part, its Things' tags and every tag above one. Each has `name` and, when it has them, `parent` (the tag it sits
  under, by name), `icon` and `color`.

**`lists.json`** (the whole workspace's export only, since version 2): `lists`,
by name. Each has `name`, `kind`, `view`, `columns`, `sort` and, when set,
`pins` (the columns held at the table's left edge, two at most), `sort_field`,
`direction` and `description` (plain text, at most 2000 characters).

- A dynamic list adds its search and filters as saved: `q`, `status`, `tag`,
  and `place` (the place's export id, or `null` for a place deleted since,
  which finds nothing).
- A static list adds its `items` in its own order, each a `thing` (`t3`) with
  its `note`.
- Columns, sort fields and the search name class fields by their names as
  stored (`server.ram`).

The same file has `maintenance_rules` when the workspace has any: each rule's
`name`, its search `q`, and `muted` when it is.

**`files/`**: each photo's and document's bytes as uploaded. Thumbnails are
made again on import.

**`missing.json`**, last and only when needed: `files`, the entries
`things.json` names that the ZIP does not hold, because the file was deleted
while the export was being written. An import skips them with a warning.

Things, classes and fields name each other by ids that mean something in that
export only (`t1`, `c1`, `f1`). No row id, workspace, user, email or token is
in it; history entries keep their names and values without the ids.

### What stays behind

An export of the whole workspace does not hold:

- **Who**: members, accounts, invites and API tokens; who added or changed
  something (after an import, history names whoever ran it).
- **Dashboards.** They have [an export of their own](./dashboard-yaml.md).
- **Label templates**, and the highest number printed on a blank label.
- **The workspace's settings**: its name and picture, default currency, the
  days a warranty counts as ending soon or ended, and the default search.
- **The order of the built-in fields** in Details and Purchase & warranty.
- **Public list links and reservations**: neither the link, nor who reserved
  what, nor whether the link takes reservations. A static list comes in with
  reservations off; its owners share it again where it is imported.
- **Snoozes and ignores** of maintenance rules, and each account's
  notification settings and devices.
- **The dates** of classes, tags and lists themselves.
- **What only the old workspace can use**: the undo of a bulk edit, a scan in
  progress, notifications, and the record of earlier imports. So the same
  Homebox export imported again after the move comes in a second time.
- **What was deleted**: deleted Things and their history.

An export of a part also leaves out the lists, the maintenance rules, the
default classes, the classes and tags its Things do not need, and where the
part stood: its top-level Things come in at the top level, or where the import
puts them.

To move everything, accounts and settings included, use
[Backup and restore](../install/backup-and-restore.md).

### Older exports

An import reads every earlier version:

- an export made before maintenance existed has no maintenance; one before
  version 3 has only one-off entries;
- an export without `purchases` makes the Thing's purchase fields its one
  purchase; an import adds nothing to the quantity;
- an export before version 4 has no `tags`: its tags come in at the top level;
- an export before version 5 says nothing of default values, of what a field
  follows or of default classes, and the preview says so. Set them here by
  hand, on the classes before the import or after it. A value that differs
  from the one its field follows here is kept, as if it was changed by hand.
  Its Things show the purchase their own fields agree with, their purchases
  have no receipts, and the dates changed and added are the day of the import;
- a list without a `description` imports without one.

### Size

The export is written as it is sent, a chunk of a file at a time, so files
add little to the server's memory and count for nothing against any limit.
The JSON is prepared first, from one snapshot of the database, and held in
memory until it is compressed:

- It may be at most `THING_EXPORT_MAX_JSON_BYTES` (64 MiB). More is refused
  before the first byte with 413 `export.too_large`; the message says to
  export a part (a place with what it holds, or the Things picked) or to raise
  the limit.
- One export prepares its JSON at a time. Another one that waits more than 30
  seconds gets 503 `export.busy`.

With the default limits, the export of a workspace of 20,000 Things can be
imported in one go. The import's limits do not apply to an export: a backup of a workspace larger
than one import takes is still written. Such an archive is refused by an
import with the limit it passes named, and can be imported in parts or after
raising that limit on the importing server.

::: warning Large downloads on a phone
The browser collects the whole download before saving it, so a very large
export on a phone may run out of memory. Export it from a computer, or in
parts.
:::

### CSV for a spreadsheet

| Where | What it writes | API |
| --- | --- | --- |
| **Export CSV** in the Things page's list menu (the list's name at the head of the results) | Every Thing the list finds, with its search and order | `GET /api/things.csv`: the parameters of `GET /api/things` without `limit` and `cursor`, plus `columns` |
| **Export → Export CSV** in the selection bar | The Things picked, in their order (up to 200) | `POST /api/things.csv` with `{ids, columns}` |
| **⋮ → Export inside as CSV** on a Thing that holds others | Everything inside it at any depth, with a last row per currency of what the owned ones cost (a bill of materials) | `GET /api/things.csv?within=<id>&totals=true` (404 for a Thing the workspace does not have) |

**Columns.** `columns` are the Things table's own, in its order: `name`,
`class`, `place`, `status`, `quantity`, `maker`, `model`, `serial`, `price`,
`bought`, `warranty`, `added`, `changed`, or a class field as the search names
it (`server.ram`), alone or summed over what is inside (`sum(server.ram)`). At
most 40; otherwise 422 `thing.columns_invalid`. The app
sends the ones the table shows.

**Rows.** Every row starts with its label number and also has:

- its place (`Place`, the places above it joined by ` / `: `House / Rack`);
- status and quantity;
- price (of one, at the latest purchase), total (what was paid for all of it,
  its purchases together) and currency. The total is in the row's currency; a
  purchase in another one is only in the last rows, which have a row per
  currency;
- purchase date and warranty end.

A column the workspace hides is in the file only when asked for. A class
field's header names its class and unit (`Server · RAM (GB)`). Dates are ISO
(`2026-01-02`), prices plain numbers (`100.50`); a price that names no currency
is in the workspace's.

**Format.** UTF-8 with a byte order mark (Excel opens Cyrillic as it is), RFC
4180 (commas, double quotes doubled, CRLF). A cell that starts with `=`, `+`,
`-` or `@` and is not a plain number gets a leading `'`, so no spreadsheet runs
it as a formula.

**Consistency.** The file is sent as it is read, 1000 Things at a time, each
page in a transaction of its own: it is not a snapshot. A Thing is in it at
most once; one that moves back past a page already sent (renamed, under the
name sort) is left out, of the totals too.

The same owners and editors can export CSV, at most
`THING_EXPORT_RATE_PER_MINUTE` (6) a minute per client, counted apart from the
ZIP's.

## Import of a Thinginator export

**Settings → General → Contents → Import → Thinginator export (.zip)** takes
what an Export made, in this or another Thinginator. It works like the
[Homebox import](#import-from-homebox):

- owners only;
- a streamed upload (`POST /api/imports/thinginator`), never unpacked;
- the same [server limits](#server-limits);
- a preview before anything happens;
- a background run of one transaction per Thing that survives a restart and
  can be closed.

### Checks

The export may come from anyone, so everything in it is checked again:

- ids must be this format's;
- texts lose NUL and lone surrogates and are cut to a Thing's bounds;
- each photo is decoded again through the upload pipeline; a file that fails
  is skipped with a warning;
- a format `version` above 5 is refused with 422 `import.unsupported_version`;
- a version 1 export has no lists and imports as before (a `lists.json` in one
  is not read).

### Classes and fields

**A class is matched by its name alone**, in any case. The preview lists each
class of the export and says whether the workspace has it.

| Here | What the import does |
| --- | --- |
| No class of that name | Makes the class, as it is in the export |
| A class of that name | Uses it. Its name, description, name template and fields stay as they are; fields of the export's class that it lacks are **added to it**, not required |
| A class whose name the search reads the same (`Node js box` beside `Node.js box`), or a built-in section's name | Makes the class with a number after its name: `Details (2)` |

In a class that is here already, a field is the same field when the search
reads its name the same and it has the same type and the same unit, to the
letter. A choice must also have every option of the export's. The preview
lists everything the import would add, with how many values and Things it
carries. For each class and field you choose:

- **Add** (the default): the class is made, or the field is added to the class
  that is here.
- **Skip**: it is left out, with its values. The Things still come.
- **Imported extras**: it goes to one class of that name, made for what you
  want to keep apart. Its fields are named after where they came from
  (`Server · RAM`), and each Thing with a value in one gets the class. They
  have no default and follow nothing.

Some fields cannot be added: one whose name is taken here by a field of
another type or unit, or by a field of a class it extends or that extends it,
a choice here without all of the options, and one past
the 64 fields a class may have. They go to Imported extras unless you skip
them.

In the API, the preview's `additions` list these rows, each with its `ref`, and
the start takes `choices`: `{"classes": {"c2": "skip"}, "fields": {"f7":
"extras"}}`, each `add`, `skip` or `extras`. One not named is added.

::: info Why units must match exactly
`32 GB` must not read `32 MB`, nor `5 mW` read `5 MW`. So `gb` is not `GB`,
and a field with no unit is not the same as one with a unit.
:::

**Default values and links.** A class or field the import makes has the
default value it had, and follows what it followed. A field that is here
already keeps its own; the preview says when the export's is another. A field
whose source is not added follows nothing, with a warning.

**The built-in classes** are the workspace's own. Custom fields match one by
one by name, type and unit; one of another kind gets a number after its name.

- Into a workspace with Things, an export brings only the custom fields its
  Things hold a value in, not required, and none of its hidden fields.
- A workspace with no Things yet takes the fields it does not have as they
  are, and the hidden fields too if it never changed that block, like a move.

**A workspace with no Things yet** also gets:

- the export's default classes for new Things, if it has none;
- the export's class in the place of a starter class of the same name (Phone,
  Server and the others a new workspace has) that nobody changed. A starter
  class stays when something in the workspace depends on it: a class that
  extends it, a field that follows one of its fields, or a list, a maintenance
  rule, a dashboard card or the default search that names it. Those without a
  class of their name in the export stay too.

### Things

- **Put it in** (`destination_id` on start) is where the top-level Things go;
  the top level by default.
- A slot keeps its Thing while the parent carries the class and the slot has
  room. Otherwise the Thing still comes, outside the slot, with a warning.
- Asset ids already taken go to the next free numbers; a Thing that had none
  stays without one.
- History comes as it was, on its dates, plus one `imported` entry.
- Maintenance entries come as they were, at most 500 a Thing. A cost whose
  currency cannot be read takes the export's default currency, with a warning.
- Currency stays what the export says. **Tag imported things** works as for
  Homebox.
- Every Thing records the export it came from
  (`thinginator:<export_id>:<its id there>`), so importing the same export
  again adds nothing and makes no new classes.

### Lists

Lists come last, all in one transaction once every Thing is in. The preview
says how many (`counts.lists`); the result says how many were made and found
(`lists_created`, `lists_matched`).

- **Matching.** A list of the same name (in any case) and the same settings is
  that list and stays as it is. For a static list, the same settings means the
  same Things in the same order with the same notes. Any other list comes with
  a number after its name (`Wishlist (2)`), so a run that carries on, or the
  same export imported again, makes no list twice.
- **Static lists** hold the Things this import made, or an earlier import of
  the same export. An item whose Thing is not in the archive is left out with
  a preview warning (`list_item_missing`); one whose Thing was skipped for its
  asset id, with a warning of the run.
- **Dynamic lists.** The place filter points at the imported place; one whose
  place is not here finds nothing, as it did there.
- **Renamed classes.** A class the import brings under another name
  (`Details (2)`) is named by that name in the lists' searches, columns and
  sorts (`class:details_2`, `details_2.ram`), and a field that went to Imported
  extras by its name there, with a warning. A search that
  would no longer fit in 500 characters stays as it was.
- **Limits.** A workspace holds at most 100 lists; past that a list is left
  out with a warning.

**Maintenance rules** come with the lists. A rule of the same name and search is
that rule; any other is made, muted if it was, up to 50 a workspace. Renamed
classes and moved fields are named in their searches as in a list's.

What is in `lists.json` is checked like the rest:

- names, searches, tags and notes lose NUL and lone surrogates, become one
  line and are cut to a list's bounds;
- a view, column, sort or status the API would refuse is left out with a
  warning (a sort becomes the list's default);
- unknown fields are ignored;
- left out: a list without a kind or a name, a second one of the same name,
  those past 100, and items named twice or past 500 on a list.

## Server limits

Limits are set in the environment
([Configuration](../install/configuration.md#import-and-export)). Every
refusal names the limit it passed (`params.limit`) and says what to do:
import the export in parts, or raise that limit on the server.

| Setting | Default | What it limits | Refusal |
| --- | --- | --- | --- |
| `THING_IMPORT_MAX_BYTES` | 1 GiB | Size of the uploaded ZIP | 413 |
| `THING_IMPORT_MAX_ENTRIES` | 50,000 | Entries in the ZIP | 413 |
| `THING_IMPORT_MAX_UNCOMPRESSED_BYTES` | 4 GiB | What the ZIP unpacks to, and the files one import stores | 413; a file past it during the run is skipped with a warning |
| `THING_IMPORT_MAX_JSON_BYTES` | 32 MiB | The export's JSON files together (20,000 Things take some 20 MiB) | 413 `import.export_too_complex` |
| `THING_IMPORT_MAX_JSON_CONTAINERS` | 750,000 | JSON objects and arrays in the export (some 22 a Thing) | 413 `import.export_too_complex` |
| `THING_IMPORT_MAX_THINGS` | 20,000 | Things and places (Homebox items and locations) in one import | 413 `import.export_too_complex` |
| `THING_EXPORT_MAX_JSON_BYTES` | 64 MiB | JSON one export prepares in memory; files do not count | 413 `export.too_large` |
| `THING_EXPORT_RATE_PER_MINUTE` | 6 | Exports one client may start a minute (ZIP and CSV counted apart) | 429 with `Retry-After` |

The JSON limits exist because the export's JSON is parsed whole in memory.
Reading an export of 20,000 Things takes about 250 MiB, and the worst file the
defaults let in about 430 MiB, of the app container's 1 GiB. Give the container
more (`mem_limit`) before you raise them.

::: details One import or export at a time
The server reads one import's export at a time: the upload through its
preview, and the worker while it parses. An upload that waits more than 30
seconds for its turn is refused with 503 `import.busy` and `Retry-After: 60`;
its archive is removed, so upload it again. Exports prepare their JSON one at
a time in the same way (503 `export.busy`).
:::
