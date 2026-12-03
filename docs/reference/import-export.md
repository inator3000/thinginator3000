# Import and export

Everything in a workspace can leave it as a ZIP or a CSV file and come back,
here or in another Thinginator3000. Homebox exports come in the same way.
Limits and rates are set in the environment
([Configuration](../install/configuration.md#import-and-export)).

Contents:

- [Import from Homebox](#import-from-homebox)
- [Export](#export) and [CSV for a spreadsheet](#csv-for-a-spreadsheet)
- [Import of a Thinginator export](#import-of-a-thinginator-export)

## Import from Homebox

Settings → General → Contents → Import → Homebox export (.zip) takes
Homebox's collection export (Homebox 0.27: Tools → Export, a ZIP with
`manifest.json` schema version 1); "Import from a file" on an empty Things
page and in the Add thing dialog (from Things, the dashboard, Places or a
label's page; not "Add inside") opens the same import. Only the workspace's
owners see Import. The import runs on the server: closing the dialog leaves
it running, and Import opens again on an import that is not finished. The upload is the ZIP itself as the request body
(`POST /api/imports/homebox`, `application/zip`), streamed to
`thing-files/.imports/<workspace id>/<import id>.zip` under the same disk
reserve as the files; at most `THING_IMPORT_MAX_BYTES` (1 GiB, 413 above).
The archive is never extracted: only the export's own entries are read, each
with a bounded read, other names (`../`, other folders) are ignored, and an
archive with more than `THING_IMPORT_MAX_ENTRIES` (20,000) entries or more
than `THING_IMPORT_MAX_UNCOMPRESSED_BYTES` (4 GiB) unpacked is refused (413).
The entries are counted in the ZIP's central directory before the archive is
indexed, so one of a million empty entries costs a read of its directory, not
the memory of indexing it.
The export's JSON files are parsed whole, which costs up to ~25 times their
size in memory, so together they may hold at most
`THING_IMPORT_MAX_JSON_BYTES` (16 MiB, some 10,000 Homebox items) and
`THING_IMPORT_MAX_JSON_CONTAINERS` (100,000 objects and arrays), counted
before parsing, and at most `THING_IMPORT_MAX_THINGS` (20,000) items and
locations (413 `import.export_too_complex`). Every such refusal names the
limit it passed in `params.limit` and says what to do: import the export in
parts, or raise that limit on the server. One export is read at a time
(the upload through its preview, the worker while it parses); a parse peaks
under ~200 MiB and what a run keeps of it is some tens of MiB. An upload that
waits more than 30 seconds for its turn is refused with 503 `import.busy` and
`Retry-After: 60` (its archive is removed; upload it again).

The upload answers a preview (places, things, photos, documents, tags,
maintenance entries, asset ids already taken, Things an earlier run already
imported, warnings); nothing is imported until the owner starts it. The app's
background worker then imports one Thing per transaction (the lease on the
import is extended before each of its files, so a slow Thing is not taken
over), with its tags, photos (through the upload pipeline's checks and
thumbnails), documents, history and the import's progress; a crash or a deploy
mid-run leaves whole Things only, and the next attempt carries on with the
Things no attempt has handled yet (imported or skipped), each counted once.
Each Thing records its Homebox id, so importing the same export
again adds nothing. After the last Thing the tags get Homebox's tree (each
under the tag Homebox put it under, `tag_children`), icons (the kit's icon
that draws the same thing; one with no match is left out with a warning) and
colors (the nearest of the app's named colors), only where a tag has none
yet; a tag no imported Thing carries and none sits under is not made. A file that is not what it claims is skipped with a
warning. An attachment listed more than once is imported once, with the first
Thing that lists it, and an import stores at most
`THING_IMPORT_MAX_UNCOMPRESSED_BYTES` (originals and thumbnails,
`result.stored_bytes`): a file beyond that is skipped with a warning. A Thing
whose asset id is taken gets the next free number above the export's own
(default) or is skipped (its contents go to the nearest imported place above).
Mapping: locations are places, the parent link is kept, archived or sold
Things are `gone`, prices are in the currency picked at the start (the
workspace's default when none is picked), and what Thinginator has no field for
(description, warranty details, lifetime warranty, insured, the sale, custom
fields) goes into the notes; maintenance entries become the Thing's
maintenance entries (done on their completed date, else planned for their
scheduled date; cost in the import's currency; at most 500 a Thing).
Values beyond a Thing's own bounds (quantity up to 1,000,000,
200-character names and details, 20,000-character notes, 32 tags) are clamped
to them with a warning, so every imported Thing can be edited and saved as it
is.

A reverse proxy in front must accept the upload's size: Nginx Proxy Manager's
default `client_max_body_size` is 2000m, enough for the 1 GiB limit.

## Export

⋮ → Export on a Thing's page exports it with everything inside it (or, with
"Without what's inside", alone: `GET /api/things/<id>/export?contents=false`);
Settings → General → Contents → Export, the whole workspace (`GET /api/export`);
Export in the Things page's selection bar, the Things picked (`POST
/api/things:export` with `{ids, contents, hide_outside_names}`, up to 200, no
lists; one the workspace does not have fails it, 404). For the
workspace's owners and editors, at most `THING_EXPORT_RATE_PER_MINUTE` (6) per
client (429 with `Retry-After`). The answer is a ZIP:

- `manifest.json`: `format` (`thinginator-export`), `version` (4), `export_id`,
  `exported_at`, `app_version`, `default_currency`.
- `things.json`: `classes` (those the exported Things carry, in the whole
  workspace's export those its lists name too, and those their slots accept: name, description, fields with type, unit, required, slot
  limits), `builtin` (the workspace's hidden built-in fields and custom fields)
  and `things`, parents before what they hold: status, quantity, maker, model,
  serial number, purchase, warranty, notes, tags, asset id, classes and values,
  slot and slot limits, which built-in blocks show, photos (the cover first),
  documents, repeating maintenance (`maintenance_series`, since version 3:
  each an `id` of the export's own (`s1`), title, notes, cost and currency,
  `every` with its `unit`, `anchor` and `starts_on`), maintenance entries
  (`maintenance`: title, notes, cost and currency, `scheduled_on`, `done_on`,
  since version 3 `skipped_on` and the `series` it belongs to; an export made
  before maintenance existed has none, one before version 3 only one-off
  entries, and both import as before), purchases (`purchases`: each time
  it was bought, in the order recorded, with `purchased_at`, `vendor`, `link`,
  `quantity`, `total` and `currency`, its receipt not named; the Thing's own
  purchase fields are the latest one, and an export without `purchases` makes
  them its one purchase; an import adds nothing to the quantity) and history.
  Since version 4, `tags`:
  the Things' tags and every tag above one, parents first, each with `name`
  and, when it has them, `parent` (the tag it sits under, by name), `icon` and
  `color`; an import fills them in only where a tag of that name here has
  none, and an older export's tags come in at the top as before.
- `lists.json` (the whole workspace's export only, since version 2): `lists`,
  by name, each with `name`, `kind`, `view`, `columns`, `sort` and, when set,
  `sort_field`, `direction` and `description` (plain text, at most 2000
  characters; an export without one imports as before). A dynamic list adds its search and filters as
  saved (`q`, `status`, `tag`, and `place`: the place's export id, `null` for a
  place deleted since, which finds nothing); a static one its `items` in its own
  order, each a `thing` (`t3`) with its `note`. Columns, sort fields and the
  search name class fields by their names as stored (`server.ram`).
- `files/`: each photo's and document's bytes as uploaded. Thumbnails are made
  again on import.
- `missing.json`, last and only when there is one: `files`, the entries
  `things.json` names that the ZIP does not hold, because the file was deleted
  while the export was being written. An import skips them with a warning.

Things, classes and fields name each other by ids that mean something in that
export only (`t1`, `c1`, `f1`). No row id, workspace, user, email or token is
in it; history entries keep their names and values without the ids.

### CSV for a spreadsheet

Export CSV in the Things page's list menu (the list's name at the head of
the results, while the list finds something) writes every Thing it finds,
with its search and order (`GET /api/things.csv`, the parameters of
`GET /api/things` without `limit` and `cursor`, plus `columns`); Export → Export
CSV in the selection bar, the Things picked in their order (`POST
/api/things.csv` with `{ids, columns}`, up to 200); ⋮ → Export inside as CSV on
a Thing that holds others, everything inside it at any depth with a last row per
currency of what the owned ones cost (`GET /api/things.csv?within=<id>&totals=true`,
404 for a Thing the workspace does not have; the bill of materials).

`columns` are the Things table's own, in its order (`name`, `class`, `place`,
`status`, `quantity`, `maker`, `model`, `serial`, `price`, `bought`, `warranty`,
`added`, or a class field as the search names it, `server.ram`; at most 40,
422 `thing.columns_invalid` otherwise); the app sends the ones the table shows.
Every row starts with its label number and also has its place (`Place`, the
places above it joined by an ASCII ` / `: `House / Rack`), status, quantity,
price with its total (price × quantity) and currency, purchase date and
warranty end; one of those the workspace hides only when asked for. A class
field's header names its class and unit (`Server · RAM (GB)`). Dates are ISO
(`2026-01-02`), prices plain numbers (`100.50`); a price that names no currency
is in the workspace's.

The file is UTF-8 with a byte order mark (Excel opens Cyrillic as it is),
RFC 4180 (commas, double quotes doubled, CRLF), and a cell that starts with
`=`, `+`, `-` or `@` and is not a plain number gets a leading `'`, so no
spreadsheet runs it as a formula. It is sent as it is read, 200 Things at a
time, each page in a transaction of its own closed before it is sent: the file
is no snapshot. A Thing is in it at most once; one whose place in the order
moves back past a page already sent while the file is read (renamed, under the
name sort) is left out, of the totals too. The same
owners and editors as the ZIP, at most `THING_EXPORT_RATE_PER_MINUTE` (6) per
client, counted apart from the ZIP's.

A Thing's export (`/api/things/<id>/export`) carries no lists: a list is the
workspace's, and a part of it would hold Things that are not in the export.

A list's public link and its reservations stay where they were made: neither
the link, nor who reserved what, nor whether the link takes reservations is
in the export. A static list comes in with reservations `off`; its owners
share it again, and turn reservations on, where it is imported.

The body is written as it is sent (a ZIP without seeking), a chunk of a file at
a time: a 64 MiB export of 310 Things and 40 photos adds about 3 MiB to the
server's memory. Only the JSON is read ahead, one export at a time (another one
waiting more than 30 seconds gets 503 `export.busy`), from one snapshot of the
database, and no transaction stays open while a client reads. That JSON is held
in memory until it is compressed, so it may be at most
`THING_EXPORT_MAX_JSON_BYTES` (64 MiB); more is
refused before the first byte with 413 `export.too_large`, whose message says to
export a part (a place with what it holds, or the Things picked) or raise the
limit. Files count for nothing there, and neither do the import's limits: a
backup of a workspace larger than one import takes is still written, and a
Thing whose files pass `THING_IMPORT_MAX_BYTES` still exports. Such an archive
is refused by an import with the limit it passes named (`params.limit`, e.g.
`THING_IMPORT_MAX_JSON_CONTAINERS`) and what to do: import it in parts, or raise
that limit on the server that imports it. The browser
collects the download before saving it, so a very large one on a phone may run
out of its memory: export it from a computer, or in parts.

## Import of a Thinginator export

Settings → General → Contents → Import → Thinginator export (.zip) takes what an Export made,
in this or another Thinginator, through the same pipeline as a Homebox export:
owners only, streamed upload (`POST /api/imports/thinginator`), never extracted,
the same limits (`THING_IMPORT_MAX_*`), a preview before anything happens, a
background run of one transaction per Thing that survives a restart and can be
closed. It may come from anyone, so everything in it is checked again: ids must
be this format's, texts lose NUL and lone surrogates and are cut to a Thing's
bounds, and each photo is decoded again through the upload pipeline. A file that
fails is skipped with a warning; a format `version` above 4 is refused with 422
`import.unsupported_version`. A version 1 export has no lists and imports as
before (a `lists.json` in one is not read).

The preview adds the classes: one with the same name and the same fields (name
and type in any case, unit to the letter, in any order) is used as it is, any other is created, with
a number after its name (`Server (2)`) when that name is taken by a class with
other fields, or by one whose name the search reads the same (`Node js box`
beside `Node.js box`). A unit counts because `32 GB` must not read `32 MB`, nor `5 mW` read
`5 MW`, so `gb` is not `GB` and a field with no unit is not one with a unit.

The built-in classes are the workspace's own, so a part of another one changes
little: into a workspace with Things, an export brings only the custom fields
its Things hold a value in, not required, and none of its hidden fields. A
workspace with no Things yet takes the fields it does not have as they are, and
the hidden fields too if it never changed that block, like a move. Custom fields
match per field, by the same rule, and the preview names what the import changes.

A slot keeps its Thing while the parent carries the class and the slot has room;
otherwise the Thing still comes, outside the slot, with a warning. Asset ids
already taken go to the next free numbers; a Thing that had none stays without
one.

`destination_id` on start (Put it in) is where the top-level Things go; the top
level by default. Their history comes as it was, on its dates, plus one
`imported` entry; its maintenance entries come as they were (at most 500 a
Thing; a cost whose currency cannot be read takes the export's default
currency, with a warning that a detail was left out). Every Thing records the export it came from
(`thinginator:<export_id>:<its id there>`), so importing the same export again
adds nothing and makes no new classes. Currency stays what the export says; run
tags work as for Homebox.

Lists come last, all in one transaction once every Thing is in; the preview
says how many (`counts.lists`), the result how many were made and found
(`lists_created`, `lists_matched`). A static list's Things are the ones this
import made, or an earlier import of the same export; an item whose Thing is
not in the archive is left out with a preview warning (`list_item_missing`),
and one whose Thing was not imported (skipped for its asset id) with a warning
of the run. A dynamic list's place filter points at the imported place; one
whose place is not here finds nothing, as it did there. A class the import
brings under another name (`Server (2)`) is named by that name in the lists'
searches, columns and sorts (`class:server_2`, `server_2.ram`), with a warning,
so a list finds the imported Things and not the workspace's own class of the
old name; a search that would no longer fit in 500 characters stays as it
was. Names follow the
classes' rule: a list of the same name (in any case) and the same settings —
for a static one the same Things in the same order with the same notes — is
that list and stays as it is; any other comes with a number after its name
(`Wishlist (2)`), so a run that carries on, or the same export imported again,
makes no list twice. A workspace holds at most 100 lists: past that a list is
left out with a warning. What is in `lists.json` is checked like the rest:
names, searches, tags and notes lose NUL and lone surrogates, become one line
and are cut to a list's bounds; a view, column, sort or status the API would
refuse is left out (a sort becomes the list's default) with a warning; unknown
fields are ignored; a list without a kind or a name, a second one of the same
name and those past 100 are left out, and so are items named twice or past 500
on a list.

A 64 MiB export of 310 Things with 40 photos took 0.4 s to upload and preview and
14 s to import (with thumbnails), the server's peak at 121 MiB.
