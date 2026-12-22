# Things and places

Everything you track in Thinginator is a **Thing**: a drill, a box of cables,
a shelf, the garage. A Thing can hold other Things, as deep as you like, so
you always see where something is as a path: `House › Garage › Rack › Box 3`.

![The Things page as a tree](/screenshots/desktop-things-tree.webp){.shot}

## Places

A room, a shelf or a box is a Thing like any other, and any Thing can hold
Things: the garage holds a rack, the rack holds a PC, the PC holds its drives.
There is nothing to mark: a Thing becomes a place by having something in it.

- **Move to** and **Where it lives** offer every Thing. They list the Things
  you put something in lately first, then the tree of Things that already
  hold something; search to find any other Thing, an empty room too.
- The tree and the dashboard's **Places** card show the Things that hold
  Things. To find them, search `has:children`; `-has:children` finds the
  rest.
- A Thing's page lists what is **Inside** it, as rows or cards. Its **⋮**
  menu has **Add inside**, on any Thing.

A new Thing shows **Purchase & warranty**, a room as well. Nobody bought the
garage: remove the block from it as you would any class, and it no longer
counts as a Thing "without price" in the totals.

![A place and what is inside it](/screenshots/desktop-place.webp){.shot}

## Add a Thing

1. Press **Add thing**: in the Things page's header, on the dashboard, or in
   a place's menu.
2. Fill in what you know. Only a few things are asked first:
   - **Status**: owned, wanted (not bought yet) or gone (sold, given or
     thrown away).
   - **Name**. You can leave it empty when the Thing has a class with a
     [name template](../reference/name-templates.md): the class names it.
   - **Where it lives**: pick a Thing you used lately or one from the tree,
     or search every Thing by its whole path.
   - Its classes, tags, photos and documents, and the fields of its classes.
3. Press **Add thing**.

The dialog stays open for the next one. Where it lives, classes, status, tags
and currency stay filled in; everything else starts empty.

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
  the next label number and a copy of everything recorded about it. Its
  purchase is its share of the first one's, so the two together cost what the
  one did.
- **Duplicate** (in the **⋮** menu) makes a copy beside it, "name (copy)",
  with the next label number. The copy gets the details, purchase, notes,
  tags, classes and their values, photos and documents; not the maintenance,
  what is inside, or the history.
- **Delete** on a Thing that holds others asks what happens to them: move
  them up to its parent, or delete them too.

## Browse: tree, cards and table

The **Things** page shows what your search finds in one of three views:

- **Tree**: the matches inside the Things that hold them, from the top level
  down.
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
3. Changed your mind? The notification's **Undo** puts every Thing back, for
   24 hours. After that what the edit kept for it is deleted; each Thing's
   History still says what changed.

## Money

Each workspace has a default currency (**Settings → General**). A price keeps
its own currency, and nothing is ever converted.

A price is what one piece cost, at the latest purchase. **What a Thing cost**
is what was paid for it: all its purchases together. Ten batteries for €10 in
October and ten more for €50 in December cost €60, however many are left: using
some up, or correcting the quantity, takes nothing from what was paid. To
correct what was paid, edit the purchase.

These all count so, one currency at a time:

- the dashboard's **What it cost** and its spending charts, where each
  purchase is in the month (week, year) of its own day;
- the value of what is inside a Thing or a place;
- the **Price (sum)** column, `sum(price)` in a search, and **Total** in a CSV.

A purchase in another currency is in that currency's total. A Thing with a
price and no purchase recorded counts its price times its quantity.

The **Price** column and a sort by price are about what you have now: the
pieces there are, at the price of the latest purchase.
