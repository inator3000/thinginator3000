# Dashboard

The dashboard is the first page you see: an overview of your workspace made
of cards, such as what you spent per month, warranties ending soon or
maintenance that is due. Each card is built from a search, so you can make
cards for anything you can search for.

![The dashboard](/screenshots/desktop-dashboard.webp){.shot}

## Pages

The dashboard can have several pages:

- **Shared** pages: every member sees them; owners and editors change them.
- **Just for me** pages: your own, which every member can make (viewers
  too).

You can have up to 20 of each. A new workspace starts with one shared page,
**Home**. The dashboard opens on the page you looked at last, and a link to
the dashboard names its page (`?page=`).

## Arrange pages and cards

1. Press **Customize** (the sliders in the header).
2. Use the page strip to **Add page**, **Rename**, **Make shared** or delete a
   page, and drag pages to reorder them.
3. Drag cards by their handle into the wide or the narrow column, or across
   the row. Hide cards you don't need and show them again later.

Everything is saved at once. On a phone the cards stack in one column.

## Add a card

A page holds up to 24 cards. Press **Add card** and choose a preset or build
your own.

**Presets:** Spend per month, Added per week, Recently changed, Recently
added, Places, What it cost, Warranties ending, Maintenance due, Needs
attention, Classes.

**Your own card** starts from a search and shows its Things in one of these
ways:

- **A figure**: counted, listed, added up or averaged by price or a number
  field (`drive.capacity`), or the top 1–20 by it.
- **A format**: photo **tiles**, **places** with what is in them,
  **warranty** ends, maintenance **due** with a quick **Done**, what their
  classes **miss**, or the **classes** they are in.
- **A group**: 1–8 tiles, each a figure from a search of its own.
- **A chart**: how many, or what they cost, per week, month or year, by when
  they were bought or added. What they cost, by when they were bought, is what
  you spent: each purchase counts in the period of its own day, in its own
  currency, and one with no day in none. Using stock up changes no past month.

A card can have its own icon or emoji, and can open its search on the Things
page. Prices add up per currency and are never converted; a sum is what was
paid, all purchases together ([Money](./things-and-places.md#money)).

::: tip Warranty windows
How early a warranty counts as "ending soon" (30 days by default) and how
long an ended one stays on the dashboard (7 days) are set per workspace in
**Settings → General**: **Warranty ends soon** and **Keep ended warranties on
the dashboard**.
:::

## Pages as text

In **Customize**, a page's **⋮** menu has **Edit as text** (YAML),
**Export** and **Import…**, for one page or all pages at once.

Lists, classes and fields are named, not numbered, so a page works in another
workspace that has the same names. The format is described in
[Dashboard pages as YAML](../reference/dashboard-yaml.md).
