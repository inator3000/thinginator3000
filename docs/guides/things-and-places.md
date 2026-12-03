# Things and places

Everything you track in Thinginator is a **Thing**: a drill, a box of cables,
a shelf, the garage. A Thing can hold other Things, as deep as you like, so
you always see where something is as a path: `House › Garage › Rack › Box 3`.

![The Things page as a tree](/screenshots/desktop-things-tree.webp){.shot}

## Places

A **place** is a Thing marked **It is a place**: a room, a shelf, a box.
Places hold Things and other places.

Any Thing can hold others (a PC holds its drives), but only places appear in
the place pickers, the tree and the dashboard's **Places** card. To find
them, search `is:place`; `-is:place` finds everything else.

A place's page lists what is **Inside** it, as rows or cards. Its menu adds a
Thing inside it.

![A place and what is inside it](/screenshots/desktop-place.webp){.shot}

## Add a Thing

1. Press **Add thing**: in the Things page's header, on the dashboard, or in
   a place's menu.
2. Fill in what you know. Only a few things are asked first:
   - **Status**: owned, wanted (not bought yet) or gone (sold, given or
     thrown away).
   - **Name**. You can leave it empty when the Thing has a class with a
     [name template](../reference/name-templates.md): the class names it.
   - **Where it lives**: pick from the place tree, or search every Thing and
     place by its whole path.
   - Its classes, tags, photos and documents, and the fields of its classes.
3. Press **Add thing**.

The dialog stays open for the next one. The place, classes, status, **It is a
place**, tags and currency stay filled in; everything else starts empty.

::: tip Start from your search
On the Things page, the form starts from what your search pins down. With
`status:wanted` the new Thing is wanted; with one `tag:`, `class:` or place,
the new Thing gets it too.
:::

Every Thing gets a **label number** (`000-042`), in order, for its
[QR label](./labels.md).

## A Thing's page

![A Thing's page](/screenshots/desktop-thing.webp){.shot}

A Thing's page shows everything about it: details, what is inside it, where
it lives, the fields and slots of its classes, purchase and warranty, notes
and tags, photos, documents, maintenance and history.

- **Photos**: up to 20. The first one is the cover in lists and cards. JPEG,
  PNG, WebP or AVIF; phones convert HEIC to JPEG when they upload.
- **Documents**: up to 50 (PDF, images or plain text), each with a name and a
  kind (manual, receipt, warranty card…).
- **Purchase & warranty**: when and where it was bought, the price of one
  piece in any currency, and when the warranty ends ("N days left", amber when
  it ends soon). **Buy more** records another purchase and adds to the
  quantity; every purchase is kept.
- **History**: what happened to it: created, changed (which field, from what
  to what), moved, split, imported. A change of status can carry a short note
  saying why.

### Move, split, duplicate and delete

- **Move** puts the Thing somewhere else. For a Thing of several (quantity 3)
  it asks how many. Moving fewer than all **splits** it: the new Thing gets
  the next label number and a copy of everything recorded about it.
- **Duplicate** (in the **⋮** menu) makes a copy beside it, "name (copy)",
  with the next label number. The copy gets the details, purchase, notes,
  tags, classes and their values, photos and documents; not the maintenance,
  what is inside, or the history.
- **Delete** on a Thing that holds others asks what happens to them: move
  them up to its parent, or delete them too.

## Browse: tree, cards and table

The **Things** page shows what your search finds in one of three views:

- **Tree**: the matches inside their places, from the top level down.
  **Close all** and **Open all** fold and unfold every level.
- **Cards**: a tile per Thing with its cover photo (or its initials).
- **Table**: the columns you choose, class fields included, with pinned
  columns and sorting.

![The Things page as a table](/screenshots/desktop-things-table.webp){.shot}

The view is part of the search (`layout:tree`, `layout:cards`,
`layout:table`), so a saved list keeps it. See [Search](./search.md).

## Change many Things at once

Owners and editors can select several Things and act on all of them.

1. Select Things: press **Select** in the toolbar, shift-click, or long-press
   on a phone. **Select all** picks everything the search finds, loaded or
   not.
2. Use the bar at the bottom of the window to:
   - move them, set their status, give them a class, or delete them;
   - add them to a list, export them, or print their labels;
   - **Edit** what they share: name (from a template), status, fields, and
     tags added or removed. A preview shows each Thing before and after.
3. Changed your mind? The notification's **Undo** puts every Thing back.

## Money

Each workspace has a default currency (**Settings → General**). A price keeps
its own currency, and nothing is ever converted.

A price is what one piece cost. Totals, such as the dashboard's **What it
cost** or the value of what is inside a place, add each owned Thing's price
times its quantity, one currency at a time.
