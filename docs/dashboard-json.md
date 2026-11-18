# Dashboard pages as JSON

In Customize, the open page's ⋮ has **Edit JSON** and **Export** for that
page, then **Edit all pages as JSON** and **Export all pages** for all of
them; **Add page** has **Import from JSON…**, which takes either file. A
page has one format, version 2, and all pages are a list of pages in it
(below, [All pages in one file](#all-pages-in-one-file)).

The editor colours keys, strings, numbers and `true`/`false`/`null`, keeps
its line numbers, and folds each object and array from the gutter (the
chevron beside its first line; Ctrl+Shift+[ at the caret). **Format** (or
Shift+Alt+F) lays the JSON out with two spaces and leaves the caret where it
was; a page opens laid out, and so does a file read with **Choose file…**.
Format changes nothing it would have to rewrite: a key given twice, a number
past 2^53 or written another way (`1.50`), an escape written another way.

- **Export** downloads `<page name>.dashboard.json`. Any member who sees the
  page may export it, viewers too.
- **Edit JSON** shows the page in that format. **Save** replaces the page's
  name and all of its cards in one step. A card left out of the JSON is
  removed. If any part of the JSON is wrong, nothing
  is saved. Owners and editors may edit shared pages; any member may edit
  their own pages. If someone else changed the page after the editor opened
  it, Save refuses to overwrite their change and offers to reload the page
  (`PUT /dashboards/{id}/definition` takes `{read, definition}`, where `read`
  is what `GET` gave the editor; a page that is no longer `read` is a `409`
  `dashboard.definition_stale`).
- **Import** always makes a **new** page and never changes an existing one. It
  can be shared with the workspace (owners and editors) or **just for me**
  (any member).

```json
{
  "version": 2,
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
- A key the format does not have is refused, and so is any `version` other
  than 2. Version 1 also had built-in cards
  (`{ "kind": "builtin", "builtin_key": … }`); version 2 has none, and a
  version 1 file is refused whole. To bring one in, write `"version": 2` and
  replace each built-in card with the query card a new Home has for it
  (Export of a new page shows them all), e.g. Maintenance due:
  `{ "kind": "query", "query": "status:owned", "aggregate": "due", "top_n": 8,
  "title": "Maintenance due" }`.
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

**Export all pages** downloads `<workspace>.dashboard.json`: every page the
member sees, the shared ones in their order and then their own, each with
its `scope` (`shared` or `personal`) and as a page's file has it, without
`version`, which the file has once:

```json
{
  "version": 2,
  "pages": [
    { "name": "Home", "scope": "shared", "cards": [ … ] },
    { "name": "Garage", "scope": "shared", "cards": [ … ] },
    { "name": "Wishes", "scope": "personal", "cards": [ … ] }
  ]
}
```

- **Edit all pages as JSON** shows the pages the member may change, each
  with its `id`: an owner's or editor's shared pages and their own pages; a
  viewer's own pages only (shared pages are read-only for viewers and are
  not in it). **Save** writes all of it in one step, or nothing:
  - each page's `name` and `cards`, as Edit JSON saves one page;
  - the order: pages are in the order listed, the shared ones and the own
    ones each in theirs;
  - a page written **without an `id`** is a new page;
  - a page made shared: `"scope": "shared"` on one's own page (owners and
    editors). A shared page stays shared;
  - a page **left out is deleted**, with its cards. Before saving, the editor
    asks, naming each page it would delete; nothing is sent until the member
    confirms. The workspace keeps one shared page.

  A page of the file that the member may not change is refused at that page:
  a viewer's shared page, by its `id` or as a new `"scope": "shared"` page
  ("Shared pages are read-only for viewers"). Each problem is named with its
  page and card ("Page 2 “Garage” · Card 3 “Lab” · tile 1 · query: …"). If
  someone else changed any of the pages after the editor opened them, Save
  refuses and offers to reload them, as Edit JSON does. A member's own pages
  are theirs only: another member's are never in the file, and a Save leaves
  them as they are.
- **Import from JSON…** reads a file of all pages too (it has `pages`). Each
  page becomes a **new** page; no page that is there changes, and an `id` in
  the file is not read. Owners and editors choose **As in the file** (each
  page in its `scope`) or **All just for me**; a viewer's pages all come in as
  their own.

The API: `GET /dashboards/definition` (`?editable=true` for Edit all
pages), `PUT /dashboards/definition` with `{read, definition, delete}`
(`read` is what `GET …?editable=true` gave the editor, `delete` the ids of
the pages of `read` left out of `definition`, each once; anything else there
is a `422` at `loc: ["body", "delete"]`) and `POST /dashboards/import-pages`
with `{scope: "file" | "personal", definition}`. A problem's `loc` names its
page: `["body", "definition", "pages", 1, "cards", 2, "query"]`. At most 20
shared pages and 20 of one's own.
