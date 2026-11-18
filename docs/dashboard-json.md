# A dashboard page as JSON

In Customize, the open page's ⋮ has **Edit JSON** and **Export**, and
**Add page** has **Import from JSON…**. All three use one format, version 1.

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
  "version": 1,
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
- A query card's `aggregate` is `count`, `sum`, `avg`, `top` or `rows`, or one
  of the built-in cards' formats, each of the first `top_n` Things of its
  search and without a `field`: `tiles` (photo tiles, as Recently added),
  `places` (places with a few of the Things inside and how many, as Places),
  `warranty` (each with its warranty's end, as Warranties ending), `due`
  (their maintenance due within 30 days or overdue, as Maintenance due),
  `missing` (those missing what their classes require, as Needs attention)
  and `classes` (the classes, most of its Things first, as Classes).
- A file written before formats may hold built-in cards,
  `{ "kind": "builtin", "builtin_key": "maintenance_due", "column": "narrow" }`
  (each at most once). They are still read, each as the query card a new Home
  has for it (Maintenance due: `status:owned` as `due`, 8 of them;
  Warranties ending: `status:owned sort:warranty` as `warranty`, which lists
  the workspace's own windows while its search has no `warranty:` term); a `column`
  left out is the one it has on Home. An export writes every card as a
  query, group or chart card, never a built-in one.
- A key the format does not have is refused, and so is any `version` other
  than 1.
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
