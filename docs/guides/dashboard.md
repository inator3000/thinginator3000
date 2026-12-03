# Dashboard

The dashboard is the app's first page: pages of cards, each card built from a
search in the [query language](../reference/query-language.md).

![The dashboard](/screenshots/desktop-dashboard.webp){.shot}

## Pages

A workspace has **shared** pages, which owners and editors change and every
member sees, and each member's own pages (**just for me**, viewers too), up
to 20 of each. A new workspace starts with a shared page, Home. The page a
member opened last opens next time, and a link names its page (`?page=`).

**Customize** (the sliders in the header) shows the page strip (Add page,
Rename, Make shared, Delete, drag to reorder) and lets you drag cards by
their handle into the wide or the narrow column or across the row, hide and
show them. Everything saves at once; on a phone the cards stack in one
column.

## Cards

A page holds up to 24 cards. **Add card** offers presets (Spend per month,
Added per week, Recently changed, Recently added, Places, What it cost,
Warranties ending, Maintenance due, Needs attention, Classes), or a card of
your own: a search whose Things are

- **counted, listed, added up or averaged** by price or a number field
  (`server.ram`), or the top 1–20 by it;
- shown in a format: photo **tiles**, **places** with what is in them,
  **warranty** ends, maintenance **due** with a quick Done, what their
  classes **miss**, or the **classes** they are in;
- a **group** of 1–8 tiles, each a figure of its own search;
- a **chart**: counted or their price added up per week, month or year, by
  when they were bought or added.

Prices add up per currency, never converted. A card may have an icon or an
emoji of its own, and can open its search on the Things page.

Warranty windows ("Warranty ends soon", 30 days, and "Keep ended warranties
on the dashboard", 7 days) are per workspace in Settings → Workspace.

## Pages as text

In Customize, a page's ⋮ has **Edit as text** (YAML), **Export**, and
**Import…**, for one page or all pages at once. Lists, classes and fields are
named, not numbered, so a page moves to another workspace with the same
names. The format is in [Dashboard pages as YAML](../reference/dashboard-yaml.md).
