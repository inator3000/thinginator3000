# Dashboard pages as text: YAML or JSON

In Customize, the open page's ⋮ has **Edit as text** and **Export** for
that page, then **Edit all pages as text** and **Export all pages** for all
of them; **Add page** has **Import…**, which takes a page's file or a file
of all pages, as YAML. Export writes YAML only; a JSON file, such as an older
`.dashboard.json` export, still imports, since YAML reads JSON. A
page is its name and its cards, and all pages are a list of pages (below,
[All pages in one file](#all-pages-in-one-file)). The file has no
`version`.

## YAML or JSON

The editor opens in **YAML**; the **YAML | JSON** switch above it writes the
same page in the other format (the switch is off while the text does not
read). The server takes and keeps JSON either way: the browser reads the
text, so the API, the checks and the problems they name are the same.

- **Comments are not kept.** A `#` comment is fine to write, but Save and
  Import keep the data, not the text: the page comes back without it, laid
  out anew. The editor says so under the field.
- **A word stays what it says.** Unquoted, only what JSON would write is a
  number, `true`, `false` or `null` (an empty value is `null`): `no`, `on`,
  `yes`, `~` and a date are text, and so is a number written another way
  than JSON writes it back (`1.10`, `012`, `1e3`). A title `1.10` or a
  search `on` is saved as written. When the editor writes YAML (opening, the
  switch, Export) it quotes such text (`title: '1.10'`), so another YAML
  reader agrees.
- **JSON reads where YAML is edited.** A JSON page pasted into the YAML
  editor, or an older `.dashboard.json` read with **Choose file…**, reads as
  JSON reads it. A JSON file opens laid out as JSON, the switch on JSON; a
  YAML file opens as it is.
- Anchors and aliases (`&a`, `*a`) and a key given twice are refused. Where
  the text does not read, the editor says the line and column ("Not YAML ·
  Line 4, column 3: bad indentation of a mapping entry") and sends nothing.

The editor colours keys, strings, numbers and `true`/`false`/`null` (YAML's
comments dim), keeps its line numbers, and folds each block from the gutter
(the chevron beside its first line, by indentation in YAML; Ctrl+Shift+[ at
the caret). **Format** (or Shift+Alt+F) lays the text out with two spaces.
In JSON it leaves the caret where it was and changes nothing it would have
to rewrite: a key given twice, a number past 2^53 or written another way
(`1.50`), an escape written another way. In YAML it writes the page anew,
the caret on its line, and leaves text with a comment as it is.

- **Export** downloads `<page name>.dashboard.yaml`. Any member who sees
  the page may export it, viewers too. For JSON, open **Edit as text** and
  flip the switch to JSON.

- **Edit as text** shows the page. **Save** replaces the page's
  name and all of its cards in one step. A card left out of the text is
  removed. If any part of it is wrong, nothing
  is saved. Owners and editors may edit shared pages; any member may edit
  their own pages. If someone else changed the page after the editor opened
  it, Save refuses to overwrite their change and offers to reload the page
  (`PUT /dashboards/{id}/definition` takes `{read_digest, definition}`, where
  `read_digest` is the `Definition-Digest` header of the `GET` that gave the
  editor the page; a page that is no longer what was read is a `409`
  `dashboard.definition_stale`). A Save takes a body as long as a page can be
  at every limit (`Definition-Max-Bytes` of that `GET`, at least 1 MiB);
  above it the editor says the page is too large to save and sends nothing.
- **Import** comes in two steps. **The file**: drop or choose a
  `.yaml`/`.yml` file, or paste the text; a line under the editor says what
  it reads as ("✓ 2 pages, 6 cards") or where it stops ("Line 9, col 16 ·
  bad indentation…"). **Review** lists each page of the file with what
  Import does with it: **Add** (a new page), **Replace** (the page of the
  same name takes the file's cards where it is; offered only when exactly
  one page the member may change has that name in that scope) or **Skip**,
  and who sees it: **Shared** with the workspace (owners and editors) or
  **Just me**. **Import N pages** does all of it at once, or nothing.

In YAML (as the editor opens it) a page reads:

```yaml
name: Garage
cards:
  - kind: query
    query: status:owned
    aggregate: due
    top_n: 8
    field: null
    title: Maintenance due
    column: narrow
    span: column
    click_through: true
    hidden: false
  - kind: group
    title: null
    column: wide
    span: row
    click_through: true
    hidden: false
    tiles:
      - label: Things
        query: '-is:place'
        aggregate: count
        field: null
        tone: null
        note: +{n} this week
        note_query: '-is:place added>-7d'
```

and in JSON:

```json
{
  "name": "Garage",
  "cards": [
    { "kind": "query", "query": "status:owned", "aggregate": "due", "top_n": 8, "field": null,
      "title": "Maintenance due", "column": "narrow", "span": "column", "click_through": true, "hidden": false },
    { "kind": "query", "query": "list:\"Tools\" sort:added:desc", "aggregate": "rows", "top_n": 8,
      "field": null, "title": "Tools", "column": "wide", "span": "column", "click_through": true, "hidden": false },
    { "kind": "group", "title": null, "column": "wide", "span": "row", "click_through": true, "hidden": false,
      "tiles": [
        { "label": "Things", "query": "-is:place", "aggregate": "count", "field": null,
          "tone": null, "note": "+{n} this week", "note_query": "-is:place added>-7d" }
      ] },
    { "kind": "chart", "query": "", "aggregate": "sum", "field": "price", "by": "bought", "step": "month",
      "steps": 12, "title": "Spend per month", "column": "wide", "span": "column", "click_through": true, "hidden": false }
  ]
}
```

- Cards appear in the order they are listed. `column` is `wide` or
  `narrow`. `span` is `column`, or `row` to take the whole row. `hidden` keeps
  a card on the page but does not show it.
- A card's keys and limits are those of `POST /dashboards/{id}/cards`,
  `…/groups` and `…/charts` (see the API). A page holds up to 24 cards, a group
  up to 8 tiles and a chart up to 60 steps.
- `icon`: a name from the app's icon set (`camera`, `maintenance`, `car`…) or
  one emoji (`"🔧"`). It is in the file only for a card that has one, so a
  page whose cards have none exports as it did before; unset, or a name the
  app no longer has, shows the card's usual icon. Anything else is refused at
  its place (`loc: ["body", "definition", "cards", 2, "query", "icon"]`).
- A query card's `aggregate` is `count`, `sum`, `avg`, `top` or `rows`, or a
  format, each of the first `top_n` Things of its search and without a
  `field`: `tiles` (photo tiles, as Recently added),
  `places` (places with a few of the Things inside and how many, as Places),
  `warranty` (each with its warranty's end, as Warranties ending), `due`
  (their maintenance due within 30 days or overdue, as Maintenance due),
  `missing` (those missing what their classes require, as Needs attention)
  and `classes` (the classes, most of its Things first, as Classes).
  A `warranty` card whose search has no `warranty:` term lists the
  workspace's own windows (Settings → Warranty ends soon).
- A key the format does not have is refused, at its place
  (`loc: ["body", "definition", "version"]`); the editor names it at its
  line, in YAML or JSON ("Line 2: Unknown field "version""). `version` is such a key: a file
  exported before it was dropped loses that one line and is read as it is.
  There is no built-in card (`"kind": "builtin"`): each is the query card a
  new Home has for it (Export of a new page shows them all), e.g.
  Maintenance due: `{ "kind": "query", "query": "status:owned", "aggregate":
  "due", "top_n": 8, "title": "Maintenance due" }`.
- Lists, classes and fields are written by **name** in the searches
  (`list:"Tools"`, `server.ram`), never by id. Nothing else about the
  workspace goes into the file, so it can be imported into another workspace
  that has lists and classes with the same names.
- Before anything is written, every search is read the way the Things page
  would run it. A search that does not read, names a list that does not
  exist, or gives an invalid date is refused. So is a `field` that is not the
  price or a number field. The answer is a `422` that lists every problem with
  its place (`loc: ["body", "definition", "cards", 2, "tiles", 0, "query"]`). The editor
  shows each one with its card ("Card 3 “Lab” · tile 1 · query: …").

## All pages in one file

**Export all pages** downloads `<workspace>.dashboard.yaml`: every page the member sees,
the shared ones in their order and then their own, each with its `scope`
(`shared` or `personal`) and as a page's file has it:

```json
{
  "pages": [
    { "name": "Home", "scope": "shared", "cards": [ … ] },
    { "name": "Garage", "scope": "shared", "cards": [ … ] },
    { "name": "Wishes", "scope": "personal", "cards": [ … ] }
  ]
}
```

- **Edit all pages as text** shows the pages the member may change, each
  with its `id`: an owner's or editor's shared pages and their own pages; a
  viewer's own pages only (shared pages are read-only for viewers and are
  not in it). **Save** writes all of it in one step, or nothing:
  - each page's `name` and `cards`, as Edit as text saves one page;
  - the order: pages are in the order listed, the shared ones and the own
    ones each in theirs;
  - a page written **without an `id`** is the page **of the same name** and
    scope, when only one page there has them (case and the spaces around
    the name aside) and no other page of the file names it by its `id`: it
    is updated where it is, its cards replaced by the file's. Otherwise it
    is a new page. So an exported file (which has no ids) pasted over the
    pages it came from updates them rather than deleting each and adding it
    anew. Where two pages there have the name, Save refuses at that page and
    asks for the `id` of the one it is;
  - a page made shared: `"scope": "shared"` on one's own page (owners and
    editors). A shared page stays shared;
  - a page **left out is deleted**, with its cards: one neither named by its
    `id` nor taken by its name. The workspace keeps one shared page.

  Before a Save that deletes a page or takes one by its name, the editor
  shows what it does, page by page ("Home · shared · updated (matched by
  name)", "Buy it · shared · new", "Garage · shared · deleted"); nothing is
  sent until the member confirms. A Save that does neither is sent at once.

  A page of the file that the member may not change is refused at that page:
  a viewer's shared page, by its `id` or as a new `"scope": "shared"` page
  ("Shared pages are read-only for viewers"). Each problem is named with its
  page and card ("Page 2 “Garage” · Card 3 “Lab” · tile 1 · query: …"); a
  page whose cards are as they were read is not checked again, so a card
  that stopped reading since (its list deleted) refuses only a Save that
  changes its own page. If
  someone else changed any of the pages after the editor opened them, Save
  refuses and offers to reload them, as Edit as text does. A Save takes every
  page and card at the limits, written in ASCII (about 12 MB; the
  `Definition-Max-Bytes` header of `GET /dashboards/definition?editable=true`);
  above it the editor says to edit a page at a time and sends nothing. A member's own pages
  are theirs only: another member's are never in the file, and a Save leaves
  them as they are.
- **Import…** reads a file of all pages too (it has `pages`); an `id` in
  the file is not read. Review starts each page in the file's `scope`, as
  **Replace** when one page the member may change has its name there (as
  Edit all pages matches them: case and the spaces around it aside), else
  as **Add**. A replaced page keeps where it is and gets the file's name and
  cards; no page is deleted, and the pages not in the file stay as they
  are. Two pages there of the name are refused at that page: rename one. A
  viewer's pages all come in as their own, and a viewer replaces only their
  own pages, never a shared one.

The API: `GET /dashboards/definition` (`?editable=true` for Edit all
pages), `PUT /dashboards/definition` with `{read, definition, delete}`
(`read` is what `GET …?editable=true` gave the editor, `delete` the ids of
the pages of `read` left out of `definition`, each once; anything else there
is a `422` at `loc: ["body", "delete"]`) and `POST /dashboards/import-pages`
with `{definition, pages: [{index, mode: "add" | "replace" | "skip", scope?:
"shared" | "personal"}]}`: each page of the file (`index`, from 0) once,
not all of them skipped, `scope` none for the file's; a page's own file goes
as a file of that one page. All of it is imported or none: a plan that does
not hold is a `422` at its entry (`["body", "pages", 1, "index"]`, or
`"mode"` for a replace with no page of the name in that scope). A skipped
page's searches are not checked against the workspace, but its shape is,
as the whole file is read; the dialog sends only the pages it imports, so a
page skipped there is not read at all. A problem's `loc` names its page: `["body", "definition", "pages", 1, "cards",
2, "query"]`; a name that more than one page has, its `name`
(`["body", "definition", "pages", 1, "name"]`). At most 20
shared pages and 20 of one's own.
