# A dashboard page as JSON

In Customize, the open page's ⋮ has **Edit JSON** and **Export**, and
**Add page** has **Import from JSON…**. All three use one format, version 1.

- **Export** downloads `<page name>.dashboard.json`. Any member who sees the
  page may export it, viewers too.
- **Edit JSON** shows the page in that format. **Save** replaces the page's
  name and all of its cards in one step. A card left out of the JSON is
  removed, built-in cards included. If any part of the JSON is wrong, nothing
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
    { "kind": "builtin", "builtin_key": "maintenance_due", "column": "narrow", "span": "column", "hidden": false },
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
  up to 8 tiles and a chart up to 60 steps. A built-in card can be on a page
  only once. If its `column` is left out, it uses the column it has on Home.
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
