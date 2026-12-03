# Things and places

Everything in Thinginator is a **Thing**: a drill, a box of cables, a shelf,
the garage. A Thing can hold other Things, without a depth limit, so where
something is reads as a path: `House › Garage › Rack › Box 3`.

![The Things page as a tree](/screenshots/desktop-things-tree.webp){.shot}

## Places

A Thing marked **It is a place** is a place: a room, a shelf, a box. Places
hold Things and other places. Any Thing can hold others too (a PC holds its
drives), but places are what the place pickers, the tree and the dashboard's
Places card show. The search `is:place` finds the places; `-is:place` the
rest.

A place's page lists what is **Inside**, as rows or cards; its menu adds a
Thing inside it.

![A place and what is inside it](/screenshots/desktop-place.webp){.shot}

## Adding a Thing

**Add thing** (in the Things page's header, the dashboard and a place's menu)
opens the form. Only a few things are asked first:

- **Status:** owned, wanted (not bought yet) or gone (sold, given or thrown
  away). A change of status can say why in a short note, kept in the Thing's
  history.
- **Name.** It may be left empty when the Thing has a class with a
  [name template](../reference/name-templates.md): the class names it.
- **Where it lives:** the place tree, or a search over every Thing and place
  showing its whole path.
- Its classes, tags, photos and documents, and the fields of its classes.

The dialog stays open after **Add thing** for the next one: the place,
classes, status, "It is a place", tags and currency stay, everything else
starts empty. On the Things page it starts from what the search pins down:
with `status:wanted` the new Thing is wanted, with one `tag:`, `class:` or
place the new Thing gets it too.

Every Thing gets a **label number** (`000-042`), in order, for its
[QR label](./labels.md).

## A Thing's page

![A Thing's page](/screenshots/desktop-thing.webp){.shot}

A Thing's page shows its details, what is inside it, where it lives, the
fields and slots of its classes, purchase and warranty, notes and tags,
photos, documents, maintenance and history.

- **Move** puts it somewhere else. A Thing of several (quantity 3) asks how
  many: fewer than all **splits** it, and the new Thing of that many gets the
  next label number and copies of everything recorded about it.
- **Duplicate** (⋮) makes a copy beside it, «name (copy)», with the next
  label number, its details, purchase, notes, tags, classes and their values,
  photos and documents; not its maintenance, what is inside or its history.
- **Photos:** up to 20; the first is its cover in lists and cards. JPEG, PNG,
  WebP or AVIF; phones convert HEIC to JPEG when they upload.
- **Documents:** up to 50 (PDF, images or plain text), each with a name and
  a kind (manual, receipt, warranty card…).
- **Purchase & warranty:** when and where it was bought, the price of one
  piece in any currency, and the warranty's end ("N days left", amber when it
  ends soon). **Buy more** records another purchase and adds to the
  quantity; each purchase is kept.
- **History** lists what happened to it: created, changed (which field, from
  what to what), moved, split, imported.

Deleting a Thing that holds others asks whether to move what it holds up to
its parent or to delete the whole subtree.

## Browsing: tree, cards and table

The **Things** page shows what the search finds in one of three views:

- **Tree:** the matches in the places they are in, from the top level down.
  "Close all" and "Open all" fold and unfold every level.
- **Cards:** a tile per Thing with its cover photo (or its initials).
- **Table:** columns you choose, class fields included, with pinned columns
  and sorting.

![The Things page as a table](/screenshots/desktop-things-table.webp){.shot}

The view is part of the search (`layout:tree`, `layout:cards`,
`layout:table`), so a saved list keeps it. See [Search](./search.md).

## Many Things at once

Owners and editors can **Select** Things (the toolbar's Select, a
shift-click, or a long press on a phone), or **Select all** that a search
finds, loaded or not. The bar at the foot of the window then:

- moves them, sets their status, gives them a class or deletes them;
- adds them to a list, exports them, or prints their labels;
- **Edit**s what they share: name (from a template), status, fields, tags
  added or removed. A preview shows each Thing before and after, and the
  toast's **Undo** puts every one back.

## Money

Each workspace has a default currency (Settings → General); a price keeps
its own currency and nothing is ever converted. A price is what one piece
cost: totals (the dashboard's "What it cost", what is inside a place) add
each owned Thing's price times its quantity, one currency at a time.
