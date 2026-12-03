# Changes before 1.0.0

The notes kept while Thinginator3000 ran as one private installation, before
its first public release. They describe the app as it grew, including states
only that installation had (migrations, earlier formats, "for a while"
notes), and are kept for reference. Releases from 1.0.0 on are in
[CHANGELOG.md](../../CHANGELOG.md); the current behavior is described in
[the docs](../README.md).

## Before 1.0.0

The notes for the first release, written before it was tagged. Until then
the managed deployment reported `0.1.0+<commits>.g<sha>` (`/api/version`); a
source build reports `0.0.0+local` unless `APP_VERSION` is set.

### What Thinginator3000 is

- **Things inside things, without limit.** Rooms, shelves and boxes are
  Things marked "It is a place". A Thing has a status (owned, wanted, gone:
  sold, given or thrown away; a change of status can say why in a short note,
  kept in its history, `status_note` on `PATCH /things/{id}`), a quantity, a
  maker, model and serial number,
  tags, notes and a label number (`000-001`, from Homebox or given in
  order). A move that would make a loop is refused; deleting a Thing that
  holds others moves them up to its parent or deletes the whole subtree,
  whatever its size.
- **Finding things.** Search matches a name, maker, model, serial number,
  label number or a class field's value in any case and any alphabet
  («кабель» finds «Кабель USB-C», «strasse» finds «Straße»); each word must
  match. The search is also a query language, read by the server
  ([`docs/thing-query.md`](docs/thing-query.md)): `class:server`,
  `status:owned|wanted`, `tag:x`, `place:garage`, `is:place` (the places;
  `-is:place` the rest), `in:"Gaming PC"` (anywhere inside any Thing of that
  name), `parent:rack` (directly inside; `!parent` the top level),
  `is:incomplete` (what Needs attention counts; its header opens it),
  `has:photo`, `has:children`, `maintenance:due` and `maintenance:overdue`
  (as Maintenance due counts them, from the account's day; `maintenance:*`
  any planned),
  `layout:tree|cards|table` (how the Things page shows them, by the view
  switcher's words: the switcher writes it in the search, a default search
  or saved search may hold one, an older `?view=` opens as it; the view last
  picked shows where nothing names one; a list with no tree shows
  `layout:tree` as rows). `layout:rows`, which the term took for a while, is
  refused now; migration `0038_layout_tree_term` rewrites it as
  `layout:tree` in every stored search (default searches, dynamic lists,
  dashboard cards and tiles), and an own export made before it imports its
  lists' `layout:rows` as `layout:tree`,
  `server.motherboard:asus`,
  `gpu.vram>=12`, `!server.motherboard` (empty), `server.gpu:*` (a filled
  slot), `OR`, parentheses, `-` to leave out, `"quoted text"`; spaces and
  punctuation in a class or field name are written `_` (`node_js_box.size_in`).
  Details and Purchase & warranty are named the same way, their own fields
  and those a workspace adds to them: `details.manufacturer:"AMD"` (the same
  as `maker:AMD`), `details.firmware:*`, `purchase.currency:eur`, `shop:aliexpress`
  (`purchase.shop:`, `!shop` none, `sort:shop`), `qty>1` (`quantity:`), `added:2026-11`
  (a UTC day), `link:aliexpress`, `currency:eur`, `notes:spare`, `asset:000-123`
  (whole; `sort:asset`); `price>1000`
  (or `price:>1000`, any currency, the amount alone), `bought:2025`,
  `bought>2025-06` and `warranty<2026-01` (a year or month is all of its
  days), `!warranty` or `!warranty:*` (none), dates counted from today:
  `sim.expiry<today` (passed), `<=today`, `sim.expiry<+60d`, `bought>-1y`,
  `warranty:today..+30d` (days, weeks, months or years, `d` `w` `m` `y`; a
  month is a calendar month). Today is the account's day: the time zone
  chosen in Preferences, else the one its browser reported, else UTC; a
  shared link counts from the day of whoever shared it. `-7d` on `added` and
  `changed` is that moment. `sort:purchase.price:desc` is `sort:price:desc`. `details` and `purchase` are reserved: a class cannot
  be called so (any case or punctuation the search reads the same, 422
  `class.name_reserved`), and an import brings one in as `Details (2)`.
  Ranges `price:100..500`, `bought:2025-01..2025-06` (and a class number
  field's, `gpu.vram:8..16`); a currency after a price, `price>1000eur`,
  keeps that currency alone. A number is compared as written, whatever the
  price or field keeps (`price>9.999` finds 10.00, `price>=1e-99999` leaves
  out the free Things). A field added to Details or Purchase is a table
  column (Columns) and says its value on cards and rows sorted by it.
  The place picker looks for what is typed as one quoted phrase, so a
  `19" rack` is found by its name. The field
  colours the query, suggests keys, classes, fields and values in a panel
  exactly as wide as the field (a long hint is cut short), and underlines
  what it cannot read and says why in the same panel, under the
  suggestions, while the field is focused or pointed at, so neither the
  toolbar nor the header moves. Until a query it reads comes back, the
  results show only that: no Things of an earlier search, no count and no
  "Nothing matches", in Rows, Cards and Table ("· default search" stays
  when the query is over it); the results' head
  keeps its height while the list loads or fails. `GET /things?q=` answers such a query
  with 422 `thing.query_invalid` and the span (`params.start`, `params.end`,
  in code points) it is about. A query is at most 500 characters, 40 terms
  and 8 levels of parentheses. The Things list filters by class (writing
  `class:x` into the query), status, place and tag
  (a tag on a Thing's page opens it filtered by that tag) and whether places
  show (`-is:place`, `is:place`); the Filters panel also has Incomplete,
  Photo (any, with one `has:photo`, without one `-has:photo`), Maintenance
  (planned, due, overdue, none), and From/To for Price, Bought, Warranty,
  Added and Changed (the kit's date fields with their calendar), each the
  query's own term and kept in step with the field both ways. On a desktop
  the panel is two columns (what narrows the list down, then its numbers
  and dates); a phone's sheet is one. Every key takes `any`, no filter on it
  (`status:any`, `is:any`, `server.gpu:any`; `key:"any"` is the value "any",
  `-key:any` is refused), which also lets go of the terms before it about
  that key. The page opens with its search box empty on the workspace's
  **default search** (Settings → General, set by owners and editors,
  `PUT /api/workspaces/{id}/default-search`, read in `GET /api/settings`;
  `status:owned -is:place` until set, '' for everything): a typed term about
  a key replaces the default's (`status:wanted`, `is:place`, `status:any`),
  the count says "· default search" with the query in its tooltip, a typed
  search the default filters to nothing names what it hides ("3 Wanted or
  Gone · Show them", "1 place · Show it", "Search without defaults"), each
  link putting the `key:any` terms into the box, and an
  address with a query of its own, a list or All things (`?q=`) searches by
  that alone. **`sort:` in the query** orders what it finds:
  `sort:server.ram:desc` by a class field (a number as a number, text in any
  case), `sort:price` by one of name, added, bought, price, warranty, status,
  quantity, maker, model, serial, class or place, ascending unless it says
  `:desc`; more `sort:` terms break ties in the order written, Things
  without the value last either way, then by name. **`sum(...)`** (also
  written `total(...)`, the same key: searches and lists saved with it keep
  working) is what a Thing and everything inside it add up to, however deep,
  each value once per piece and over the Things of its own status:
  `sum(price)>2000`, `sort:sum(price):desc`, `sum(qty)`,
  `sum(server.ram)>=128GB`, `!sum(price)`. Currencies are never added
  together: a subtree priced in several has no one sum, and
  `sum(price)>50eur` compares its euro part. Anything that is no number is
  refused with a message. The search box offers `sum(price)` and each number
  field's sum after `sort:` and beside the field's key ("Price incl.
  everything inside"). The table and the cards offer **Price (sum)** as a
  column (`?cols=…,sum(price)`; CSV too; `GET /things?fields=sum(price)`
  answers `107.00 EUR + 30.00 USD`).
  `sort:` stands on its own
  (not in `( )`, beside OR or after `-`), comes before `sort=` beside it,
  may sit in the default search (a typed `sort:` replaces it, `sort:any`
  drops it), and is offered, coloured and listed in the search help. The
  Sort menu and its arrow show the search's first `sort:` term (the
  default search's while the box says none) and write it in the box, as
  the filters write theirs; picking the default order takes it out. A
  sort the Things menu does not offer (`sort:server.ram`) shows as
  *Custom*, its term in a tip beside it (hover, tap or keyboard). A hidden built-in field's `sort:` term
  (`sort:warranty`) still sorts. Sorted by what a card or row does not
  show (a class field, when added, maker), each card and row says its
  value in place of where it lives (`Cores · 16`, `RAM · 64 GB`; a Thing
  without one keeps its place), and the table shows each sorted-by
  column right after Name for as long as the sort lasts, without adding it
  to the chosen columns; with several `sort:` terms each sorted column's
  header shows its arrow, the first one the sort, the later ones fainter.
  It shows rows,
  cards or a **table**. The table's columns are Name (with its picture),
  Class, Place, Status and Qty to begin with; Columns adds, removes and
  reorders them, among them maker, model, serial, price, bought, warranty,
  added (when the Thing was added, off until chosen, newest first on the
  first press) and any class field (`server.ram`, grouped by class, found by a search);
  an empty cell shows "—". In Columns a shown column is dragged to its
  place by its grip (⋮⋮, a mouse or a finger), ↑ and ↓ staying the
  keyboard's way. A search for one class (`class:server`) adds that
  class's first four value fields as columns on its own, after the chosen
  ones and marked "auto" in Columns; turned off or moved there, they stay
  so for that class (in the browser, per workspace), and they go when the
  class leaves the search. A column the search fixes to one value is left
  out while it does: Class under `class:server`, Status under
  `status:owned` (the default search's too), noted in Columns ("Hidden:
  all Owned") and shown again, remembered, when turned on there. A header sorts the list by its column on the
  server (a class field's header writes `sort:server.ram` into the search;
  `GET /things?sort=field&sort_field=server.ram` still sorts by one, and
  `status`, `quantity`, `maker`, `model`, `serial`, `bought`, `class`,
  `place` are the built-in columns'): a
  number field as a number, text in any case, Things without the value last
  either way, equal ones by name. `fields=server.ram` (repeated, at most 40)
  puts each Thing's values of those fields in `fields`. Wider than the
  screen, the table scrolls sideways inside its card with the name held at
  the left, on a phone as on a desktop; the edge beside the held columns
  shows once it is scrolled, and a fade on the right says more columns are
  there. The table is its own scroll box, so its header stays in sight as
  the rows scroll under it, and a row the keys or a Tab bring into view
  stops below that header (UI kit 2.26.1). The box ends inside the window,
  above a phone's tab bar, so its sideways scrollbar is on screen without
  scrolling the page first; only a window too short to leave the table
  240px still scrolls the page to it (UI kit 2.44.0). Under the table's
  card there is only the usual gap between cards, on a phone above the tab
  bar, not an empty band; on a phone the last rows scroll out from under
  the + button inside the table (UI kit 2.45.2). The table loads its next page of
  Things as you scroll its rows near their end, and says "Loading more…" in
  a last row inside the table, not under its card; opening the page loads
  one page, not all of them (UI kit 2.46.0).
  Columns pins up to two
  more columns (a pin toggle on each, a 44px target on a touch screen):
  pinned ones are listed first there, after Name, and stay at the left
  with Name as the table scrolls; on a phone where they do not fit, Name
  alone stays. The address keeps the view, columns, pins
  and sort (`?view=table&cols=name,server.ram&pin=server.ram&q=sort:server.ram`), so a link
  opens the same table; an older link's `?sort=server.ram` or
  `?sort=price&direction=desc` opens as that `sort:` term. The Sort menu offers Name, Recently added, Bought
(the last bought first), Price and Warranty ends; a class field sorts by
`sort:`, and a dynamic list saved sorted by one opens with it in its
search. **Lists** (`/lists`, a Lists page in the menu), for
  the whole workspace: owners and editors make, rename and delete them,
  viewers use them. A *dynamic* list is a saved search: it keeps a name, the
  search, filters, view, columns (with their pins, `pins` beside `columns`
  on `/lists`, two at most, never `name`, only among the columns it shows (its `columns`, or the default ones) — one they lack is left out; a list saved before has none) and
  sort, and finds its Things anew each
  time; the switcher at the head of the Things results (beside the count)
  applies one, checked while the page shows exactly it (it reads All things
  while the search box is empty, unless a list opened there was changed,
  and Custom search for any other search), and the page is saved
  as one ("Save as list…") or into the one picked ("Update"). A list's
  view and columns are its own: opening one leaves the view and columns
  chosen for the Things page as they were, and they come back once it is
  left (All things, its search cleared, the menu's Things, Back); a view or
  column changed while it is open changes the list, as an edited search
  does, until "Update" saves it there. One opened from the Lists page is applied before the
  page asks for a Thing, so the list never shows every Thing first. The
  browser tab names the dynamic list shown ("<list> - Thinginator3000"), and
  says Things while the lists load or none is shown. A *static* list holds Things put in by hand (from its
  page, or "Add to list…" on a Thing's page, which also names the lists it
  is in), each once with a short note, in an order of its own that owners
  and editors drag or move up and down (`PUT /lists/{id}/order`, refused as
  `list.order_stale` when the list changed meanwhile); it shows them as
  rows, cards or a table with a Note column, in that order or any Things
  sort (`GET /lists/{id}/items`, a viewer's other sort with `?sort=` saves
  nothing). Taking a Thing out of a list asks first, from the list or from
  "Add to list…": its note, its place and any reservations of it go with it.
  Deleting a Thing takes it out of every list. Saved views made
  before became dynamic lists of the same name and state (migration
  `0021_lists`); `/saved-views` is gone. A card says more than one of a Thing as «×2» on its picture, however
  the list is sorted; its chips (status, quantity, label number) stand on a
  dark ground of their own, readable over a white photo. Where a Thing lives
  is its path from the top; on a narrow screen the outer places give way
  first and the nearest one stays readable («Кварт… › Коробка 3»), the
  whole path on hover. The line under a card's or row's name says where the
  Thing lives and nothing else, never its maker or model; a Thing with no
  place leaves it empty, and a card keeps the line's height so a grid of
  cards stays even. A row says more than one of a Thing as «×2» beside it.
  On a Thing's page its Inside card and class slots leave the place out (the
  page says it), and every row of a list is as tall as the rest, whether its
  second line has words, a chip or nothing.
  A Thing page's Inside card shows its one sort pill in its header, beside
  the Rows / Cards switch (its icons alone on a phone), whenever the card's
  header holds it with the title whole, and on a row of its own under the
  header only when it does not, by the card's own width and the pill's
  label (a 390px phone holds any sort, a 360px one Name but not Bought,
  320px none). It stays put while a Thing is dragged over the card.
- **Selecting on the Things page** (owners and editors): Select in the
  toolbar, a shift-click or a long press on a phone turns rows, cards or the
  table's names into picks, a shift-click picks a run; Done or Esc leaves.
  "Select all 312" picks every Thing the search finds, loaded or not; one
  clicked then is let go of and left out. Move, Status, Add class and
  Delete then change them all on the server, together: the search is found
  again as it is applied, and when it finds another count than the bar said
  (a Thing added or deleted meanwhile) nothing changes and the bar asks
  again with the count now; one Thing refused (a move into itself) changes
  none. Add to list, the exports and the labels take Things picked one by
  one. A bar at the foot of the window puts them all in a
  static list (one picked, or a new one named there), gives them a class
  (one that has it already is said), moves them, sets their status,
  exports them in one ZIP (with what they hold, or without) or deletes them
  (one question naming how many and up to five of them; what they hold
  moves up). A toast says how it went Thing by Thing
  ("Moved 4 of 5 to Garage; 1 failed: “Rack”: …"), and what failed stays
  picked. A viewer has no Select. Every picked card has the brand border,
  including the one the keys are on after a click elsewhere; the pointer and
  the keys add their look without taking the border away.
- **Edit N things** (the selection bar's Edit, for the picked or "Select all
  312"): one form of what they share. A field they hold alike shows its value;
  one that differs says Mixed · keep and stays as each Thing has it unless it
  is set or cleared. The form covers the name (a template: `{n}` its place,
  `{name}`, `{asset}`), status, the Thing's own fields, tags added or removed,
  and the text, number and url fields of the classes all of them carry. A
  preview shows each Thing was → will be and the ones it cannot be applied to.
  Apply changes them all at once or none, each with its own History. The
  toast's Undo puts every one back, and the toast stays until dismissed.
- **Keys over the lists.** The Things page's cards, table and rows, the
  Lists page and a list's rows, cards and table are one Tab stop each: the
  arrows move from Thing to Thing (on the cards by the columns the width
  lays out, ↓ to the card under), Home and End to the ends, Enter opens,
  Space picks while selecting; a ring shows where the keys are.
  On the Things page the arrows work from anywhere outside a field (no
  menu or dialog open), on the cards, the table and the tree alike: the
  first puts the focus on the Thing worked on last if it is in view (Back
  from its page comes back to it), else on the first Thing in view, with no
  scroll, and the next moves. Page Up and Page Down go a screen at a time;
  in the tree → opens and goes in, ← closes and goes up. ↓ from the
  search goes into the list, ↑ from the first Thing and Esc back to it.
  Space picks a Thing (starting selection), Shift with an arrow the run
  (UI kit 2.23.0). "/" opens the global search here too, as on every
  page; the page's own search is a click away (UI kit 2.49.2).
- **Links to a setting.** `/settings/general#default-search` opens Settings
  on General scrolled to the Default search, marked a moment, its field
  focused; the Things page's "default search" (and "default search
  unreadable") note links there. Settings' search finds a setting by its
  name (Default currency, Warranty ends soon, Default search…) and links to
  it.
- **A Thing's page:** details, what is inside, where it lives (Move), purchase
  and warranty (its row reads "N days left", amber when it ends soon (30 days
  before its end unless the workspace says otherwise), "expired N
  days ago" once over, and "until <day>" under it), notes and tags, photos,
  documents and history. ⋮ → Add class is there in edit mode and out of it.
  ⋮ → Duplicate makes a copy beside it, «<name> (copy)»,
  with the next label number and everything recorded about it (details, purchase
  and warranty, notes, tags, classes and their values), its photos (in their
  order, the same cover) and its documents (their names, kinds and order), each
  photo and document a file of its own: deleting or renaming one Thing's leaves
  the other's; but not its maintenance, what is inside, its slot or its
  history. Move of a
  Thing of several asks How many (all of them to start with): fewer than all
  splits it, a new Thing of that many going there with the next label number,
  everything recorded about it and copies of its photos and documents, while the
  rest stay; History on each says "Split 3 into / from …", a link to the other
  (`quantity` on `POST /things/{id}/move`). With fewer than all of them where
  it is now is a choice too, "Split 3 here": the new Thing stands beside the
  rest (`parent_id` its own place; more than it has now is a 409
  `thing.move_quantity`). Filling a slot from a Thing of several takes one of
  them; moving many at once from the selection bar still moves whole Things. Saving any of
  it keeps the page where it is, and an answer that arrives after you moved on
  to another Thing or class stays out of it. "Inside" and the Things in a
  class's slots sort like the Things list (name, added, price, warranty; each
  browser remembers one choice for every page, its own) and show as rows or
  cards, all by one control on the first card that lists Things; the slots
  themselves keep their order. Gone Things inside wait behind «Show N gone» at
  the end; the heading still counts them.
- **Where a Thing goes**, in Move and in the Add form's "Where it lives": the
  place tree, or a search over every Thing and place showing its whole path
  («Гараж › Стійка»). Neither the Thing nor anything inside it is offered.
- **Editing** happens in a dialog: a centred card on a desktop, a bottom sheet
  on a phone. A form with changes asks «Discard changes?» before Escape, a
  click outside, the ×, a swipe or Cancel throws them away, and the browser
  asks before a reload or a closed tab. The class editor asks «Leave without
  saving?» before another page or another class replaces its changes.
  A window resized past a phone's width and back while a dialog is open
  keeps it open with everything typed in it: only the card turns into a
  sheet and back.
- **Things as a tree:** the Things page's first view (Tree, Cards, Table)
  shows the matches in the places they are in, from the top level down: only
  the branches that lead to a match, a chain of single places folded into one
  row ("Office › Rack", "Show each level" in its menu unfolds it), and what is
  inside each opened a level at a time. With no search or filter a node
  opened shows all it holds at once; under one, a place on the way shows its
  matches and how many more it holds that the search leaves out ("+3 not
  matching", a click shows them; "+3 more inside" while a page more
  of matches is still to come). The view switch draws Tree with a tree
  glyph (UI kit 2.50.0). Every search (none typed too) first
  shows every level open: the way to the matches, the matches and what is
  inside them, what each level holds loading together, a request per
  hundred. "Close all" closes every level, "Open all" opens them again, down
  to the last part; neither is remembered, and a new search is all open
  again. A sort and a page more keep what is open, the nodes opened or
  closed by hand too, and what a Thing holds comes in the order the search
  sorts by (`q` on `GET /things/children` reads its `sort:` terms; by name
  without). A search for `is:place` (over the default search's `-is:place`
  too) draws the places alone: every place the search finds, the empty ones
  too, as nested as they are, each with how many Things it holds (its own
  page lists them), and the count says places; `-is:place`, or an
  `is:place` under OR or in a group, is a search like any other. The old
  Places page (`/places`) and the dashboard's Places card open it on every
  place, the wanted and gone ones too, as the dashboard counts them:
  `is:place layout:tree` searched by alone, the workspace's default search
  not under it. So does an older link with `places=all`, or, with a search
  of its own, on the places that search finds. A place's menu adds a Thing
  inside it. A view saved as rows opens as the tree; a list's own page and
  its public link keep rows.
  "N inside" counts what the Thing's Inside lists, gone Things left out.
- **Dashboard:** how many Things (places are counted as places, not as
  Things), places, wanted and gone; recently added; places; warranties ending
  soon or ended lately (by default in the next 30 days or in the last 7; each
  workspace sets both in Settings → Workspaces, "Warranty ends soon" and "Keep
  ended warranties on the dashboard", 0–365 days: `warranty_soon_days`,
  `warranty_ended_days` on `PATCH /workspaces/{id}` and `/settings`); maintenance due in the next 30
  days or overdue (owned Things; the card is hidden when nothing is due),
  counted on the reader's own calendar day, so just after local midnight the
  "N overdue" header and each row's "overdue 1 day" agree; Things that need attention
  (a required field empty, a slot short of its minimum); classes; what it all
  cost, one total per currency.
- **Dashboard pages and cards.** A workspace has dashboard pages: shared
  ones, which owners and editors change and every member sees, and each
  member's own ("just for me", any member, viewers too), up to 20 of each.
  Customize (the sliders in the header) shows the page strip: Add page,
  Rename, Make shared, Delete (the last shared page stays) and the tabs
  dragged into another order. The page a member opened last opens next time,
  and a link names its page (`?page=`). A page holds up to 24 cards, in a
  wide and a narrow column or across the row, dragged by their handle,
  hidden or shown; on a phone they stack in one column. Everything in
  Customize saves at once, a card's place too (moved, hidden or shown, across
  the row or in a column), one save after another so the last change wins;
  one the server refuses puts the page back as it has it. Done only leaves
  Customize, so it has no Cancel; leaving the dashboard waits for a save on
  its way. A card is made from a
  search in the query language: its Things counted, listed, added up or
  averaged by the price or a number field (`server.ram`), the top 1–20 of
  them by it, or the first 1–20 of them in one of the formats the built-in
  cards had: photo tiles (`tiles`), places with what is in them (`places`),
  each with its warranty's end (`warranty`; without a `warranty:` term of
  its own, those in the workspace's Settings windows, read each time), their maintenance due within 30
  days or overdue with a quick Done (`due`), what their classes miss
  (`missing`), or the classes they are in (`classes`); a group of 1–8 tiles, each a figure of its own search,
  with a note that may count another search (`{n}`); or a chart, the search's
  Things counted or their price added up per week, month or year by when they
  were bought or added, over the last 1–60 of them (money one currency at a
  time, picked on the card). A card may have an icon of its own in its
  header: one of the app's icons (a car, tools, a laptop, a wrench…, found
  by name in Edit card's Icon; since UI kit 2.20.0 the card, chart and group
  pickers also offer kitchen and household ones: recipes, coffee, a timer, a
  journal, shopping, beans, water, milk, a phone…) or any one emoji; Default goes back to the
  card's usual one (`icon` on a card, a name or one emoji of up to 32, the
  server checking its shape only; a name the app no longer has draws the
  usual icon; migration `0033_dashboard_card_icons`, nothing written). Every card opens Edit card. Add card offers
  presets (Spend per month, Added per week, Recently changed and every
  built-in card: Recently added, Places, What it cost, Warranties ending,
  Maintenance due, Needs attention, Classes, each its search in its format);
  a new workspace's Home has those cards, some with an icon of their own:
  What it cost `price` (the picker's Price, a wallet), Places `storage` and
  Classes `categories` (the menu's), Needs attention `warning`; a Home made before keeps
  its cards as they are. Migration
  `0031_dashboard_card_formats` makes every built-in card already on a page
  that query card, in its place, column and span, hidden or not, and drops
  the built-in kind (`builtin_key`); its downgrade turns them back. A
  card can open its search
  on the Things page. A price adds up per currency, never converted, the
  default currency first ("€1,240 · $320 total, of 9 things · 2 without a
  price"). Migration `0030_dashboards_v2` gives every workspace a shared
  page, Home, with the cards it had: a list card becomes a card of
  `list:"<its list's name>"` (exactly the list's Things), the counts a group
  of four tiles.
- **A dashboard page as JSON.** In Customize the page's ⋮ has Edit JSON and
  Export (`<page>.dashboard.json`), and Add page has Import from JSON…
  ([`docs/dashboard-json.md`](docs/dashboard-json.md)). The file holds the
  page's name and its cards in order (and no `version`: a key it does not
  have, such as `version`, is refused and named at its line, "Line 2:
  Unknown field "version""), with lists, classes and
  fields by name and no ids, so a page moves to another workspace that has
  lists and classes of the same names. Edit JSON saves the name and every
  card at once, or nothing: each problem is named with its card, and a page
  someone changed after it was opened is not overwritten. Import always makes
  a new page, shared or just for me. **All pages in one file:** the ⋮ also
  has Edit all pages as JSON and Export all pages
  (`<workspace>.dashboard.json`, `{pages: [{name, scope, cards}]}`,
  each page as its own file has it). Edit all pages saves every page's
  name, order and cards, takes a page written without an `id` to be the
  page of the same name and scope where only one is (an exported file
  pasted back updates its pages instead of deleting and adding them) or
  else adds it, and deletes a page left out; a Save that deletes a page or
  takes one by its name first shows what it does to each page, all at once
  or nothing; viewers edit their own pages there, shared ones stay
  read-only. **Import…** takes a page's file or a file of all pages in two
  steps: the file (dropped, chosen or pasted YAML, a line saying what it
  reads as or the line and column where it stops), then **Review**, where
  each page gets **Add**, **Replace** (the page of its name takes the
  file's cards where it is; offered only where one page has that name) or
  **Skip**, and **Shared** or **Just me**; all of it is imported at once, or
  nothing, and no page is deleted. The JSON editor colours the syntax, folds each
  object and array from the gutter and lays pasted JSON out with Format.
- **Dashboard pages as YAML.** Edit JSON is now **Edit as text** (and Edit
  all pages as text): the page opens in YAML, the one format the editor
  offers (it had a YAML | JSON switch at first). **Export** and **Export all
  pages** download `<page>.dashboard.yaml` (or `<workspace>.dashboard.yaml`)
  and nothing else: the menu no longer has Export as JSON or Export all
  pages as JSON. **Import…**
  asks for YAML; YAML reads JSON, so older `.dashboard.json` exports and
  pasted JSON keep working. The server and
  the API still take JSON; the browser reads the text. Unquoted, only what
  JSON writes is a number, `true`, `false` or `null`: `no`, `on` and `1.10`
  stay text. Comments are not kept after Save (the editor says so), and a
  line that does not read is named with its line and column
  ([`docs/dashboard-json.md`](docs/dashboard-json.md)).
- **List descriptions.** A list has a description of its own: plain text
  of up to 2000 characters that keeps its lines (a delivery address, a
  date), its `http(s)` addresses shown as links (new tab, `nofollow`),
  never HTML. Owners and editors add and change it on the list's page
  (its ⋮ → Add/Edit description, or the pencil on it;
  `description` on `POST`/`PATCH /lists`, `null` or blank takes it away);
  it shows as one row with its first line that opens in place to the whole
  text and stays open or closed per list on that device;
  every member reads it, its public link shows it, and the workspace's
  export carries it (`lists.json`). Migration `0026_list_description`: a
  new nullable column, no list has one until someone writes it.
- **Public list links.** An owner or editor turns on a list's public link
  (its ⋮ → Share link…): anyone holding `/l/<token>` sees the list's name
  and, for each Thing, its name, status, cover thumbnail and the list's
  note, and, while the Thing shows its Purchase & warranty block, its price
  and its Link as "Where to buy" (`link`, an `http(s)` address only, unless
  the workspace hides the Link field), without an account; never where a Thing is, its tags, fields, notes, other photos or
  originals, or anything else in the workspace. In cards each Thing is the
  app's tile and opens in a dialog (a sheet on a phone): its photo larger
  (`photo_large_url`, up to 1280px, upright and without metadata, made from
  the original the first time a link shows it and kept beside it as the
  photo's `preview`; never the original), its name in full, the price, the
  note and "Buy at <site> ↗" for its Link. A
  saved search's link shows what it finds now. The link can be copied again, replaced (the old one
  stops working at once) or turned off; every link that opens nothing is
  the same 404. The Lists page marks a shared list for every member; a
  viewer cannot read the link. Links are not exported, so an imported list
  is not shared (migration `0025_list_shares`, a new table: no list is
  shared until someone turns it on). The token is an HMAC under
  `JWT_SECRET`: a new `JWT_SECRET` ends every link. The link's page names
  the list, and only its name, in the tab and, for link previews that run no
  script (Telegram, Slack), in the served HTML's `<title>` and `og:title`;
  a link that opens nothing gets the app's page unchanged.
- **Reservations on a public list.** A static list's link can take
  reservations (`reservations` on `PATCH /lists/{id}`: `off`, the default,
  `shown` or `surprise`; a dynamic list's stay `off`, 422
  `list.reservations_static`): a visitor reserves some of a wanted Thing
  (all of its quantity at most, beside everyone else's) under an optional
  name, without an account, and the link shows it Reserved ("2 of 4
  reserved") to everyone. The visitor's browser keeps a key per list, its
  recovery code (ten Crockford base32 characters), sent as `X-Visitor-Key`
  and never as a cookie; the server keeps only an HMAC of it under
  `JWT_SECRET` bound to the list (no key, IP address or user agent), so only
  that key takes its reservation back, and a code restores it on another
  browser. The list's members see each reservation and its name in `shown`
  mode and only how many in `surprise` mode (every member alike), and
  remove one or all. A Thing that leaves wanted, a lower quantity, a link
  turned off or replaced, or reservations turned off delete nothing
  (migration `0027_list_reservations`: a new table and `lists.reservations`
  `off` for every list). Exports leave reservations out. A new
  `JWT_SECRET` leaves reservations to the list's members. In the app, the
  list's Share link… dialog has Off / Show me / Keep it a surprise, how many
  are reserved and Clear all; in Show me, each Thing reads "Reserved ·
  Anna" ("Over-reserved" past its quantity) and its ⋮ removes one. On the
  link, a Thing's dialog has Reserve (a name and how many, as the mode
  asks) and "Reserved by you · Undo"; after the first reservation it shows
  the code for this list, to copy or as a link carrying it in its fragment
  (`#r=…`, read and taken out of the address on load), and "I reserved
  something — enter code" restores it on another browser.
- **Date, Choice and Yes/No fields.** A class field may be a `date` (a day,
  `2026-11-29`, no time), a `choice` (one of the field's `options`: 1–100 of
  them, each at most 64 characters, one line, once in any case; kept in
  order, which a sort follows) or a `boolean` (Yes/No: `true`/`false`, `yes`/`no`
  read the same; left empty it is unanswered, and a required one needs
  attention until it is answered, No included). A value the field cannot
  hold is refused with 422 `thing.invalid_field_value` (`params.field`,
  `params.field_id`, `params.type`), and a default must be one too. A field
  in use (not a slot) may change to any other type of value when every
  value reads as the new one (text `2026-11-29` becomes a date, `5` a
  number, a Yes the text Yes); otherwise 409 `class.field_type_in_use` says
  how many of how many things hold a value that does not
  (`params.unconverted_count`). An option Things
  hold stays in the list unless renamed (`option_renames`, old to new,
  carries their values along; 409 `class.option_in_use` otherwise). A date
  field may follow a date field or Bought on / Warranty until; a choice field
  copies another's values (those its list holds) but follows none. The
  search reads them as `lens.serviced>2025-01-01` (dates as `bought` takes
  them), `lens.mount:rf` (an option it does not have is refused, naming
  them) and `lens.stabilised:yes`/`:no`; a yes/no answer is no word of a
  plain-word search (migration `0056_date_choice_boolean_fields`). A classes
  file carries all three (`default: true` reads as Yes); one with a choice is
  `version: 3`, with its `options` (a Thinginator that reads 1 and 2 names the
  version instead of refusing the key), and one without stays 1 or 2. On
  Classes → Import a built-in class's choice of the file's name is the same
  field only when it has every option of the file's. A Thinginator export
  carries a choice's `options`, and its import brings the three types with
  their values, each read as a Thing's form reads it: a day that is no date,
  an answer that is no yes/no, or an option the field does not have is left
  out and counted in the import's warnings, and a choice without one usable
  option is left out with its values. Imported into a class of the same name,
  a choice is its field only when that one has every option of the export's
  (in any case: the values take its spelling); otherwise it goes, with its
  own list, to Imported extras. A list's CSV has a date as `2026-11-29`, a
  yes/no as Yes or No, a choice as its option. A value a class save changes (a
  renamed option, a new type) is in the Thing's history. The
  class editor offers them as Date, Choice and Yes/No: a choice's options are
  typed one per line, moved with ↑ ↓ and removed, a renamed one keeps its
  things (and the default), and a default is picked (a calendar, an option,
  Yes or No); a field in use offers every type but a slot.
  The Thing form picks a date, an option (or none), and Yes, No or Not set
  (Not set only while the field is optional); pages, tables, cards, bulk
  edit and History show a date in the account's date format and a yes/no
  as Yes or No (a History entry carries its field's `type`), and the
  search offers a choice's options and yes/no after `lens.mount:`.
- **Classes and slots.** A class (Server, Phone, Camera; a workspace being
  created starts with Desktop PC, Laptop, Server, Phone, Display, Memory
  module and Drive, their RAM and storage slots accepting the last two,
  unless `THING_STARTER_CLASSES=0`; an existing workspace keeps the classes
  it has) gives its Things text, number, link and item fields, and a
  description of several lines. A link field (`url`) takes an `http://` or
  `https://` address of at most 2000 characters (422 `thing.invalid_url`
  naming the field otherwise, by name and by id: `params.field`,
  `params.field_id`, as `thing.invalid_number` does for a number field; the
  Thing form says it under that field and focuses it, and checks a number
  field's text itself before Save) and opens in a new tab; export and import keep
  it, and an import leaves out a link that is no such address (migration
  `0016_url_fields`). Item fields are slots the Things inside fill (a server's
  RAM or PSU), with a required minimum, an optional maximum the server
  enforces, the classes it accepts (Storage: HDD, SSD, NVMe; a soft rule:
  anything else is flagged; `accepts_class_ids` in, `accepts_classes` out,
  and in an export `accepts` is a list, while an older export's single class
  still imports; migration `0022_slot_accepts_list`, whose downgrade keeps
  each slot's first class) and limits per Thing. A class's fields keep the
  order the editor gives them, dragged by a handle (a mouse or a finger) or
  moved with ↑ ↓ on it; the Thing page, its form and the table's columns
  follow it. A Thing carries several classes; adding, filling and
  removing them is part of its Edit form, saved in one go. Slots are filled
  from the Thing's page (Things of an accepted class first; a new Thing
  becomes one of them; "will move" when one is taken out of somewhere else).
  The Classes page has no example classes (they confused people): a new
  workspace starts with a few classes of its own instead, and an old
  `/classes/examples/<name>` address opens Classes. Its header has Import
  and Export in one ⋮ beside New class. The new-class editor offers no
  templates to start from. A class's "Things with this class"
  card names their number in its header ("30 things"), a link to Things
  searched by the class (`class:server`), and a list cut short ends with
  "Show all 30 →". An item slot's row keeps a value field's Required switch
  in its place, shut ("Slots are optional": a slot is required by its
  count), so a field turned into a slot keeps its height. The fields' ⋮
  menus are frameless at rest, as a row's icon action is.
  A class editor saves over the class it opened and nothing newer: one
  changed meanwhile, in another tab or by another member, is not saved over
  (it would delete a field added there, with every value Things hold in
  it); the editor says the changes were not saved and shows the class as it
  is now. A built-in class's page works the same way, and an import that
  adds fields to a built-in class counts as such a change.
- **Archived fields.** A value is no longer lost when its field goes from a
  Thing: removing a class from it, deleting the class, deleting the field,
  or changing the field's type (or a choice's options) to one the value
  does not read as keeps it on the Thing as an archived value. The Thing's
  page lists them in a folded "Archived fields (N)" section, name → value
  with when and why ("class HDD removed", "field Capacity deleted", "type
  changed"), each with Delete, and Restore where a field of the Thing of
  that name takes it. Applying the same class again (or one of its name
  once it was deleted), or a field of the same name (in any case) added or
  given back a type the value reads as, brings it back where the Thing
  leaves that field empty, before defaults; one bulk Class action does the
  same. History says what was archived and restored; the search never finds
  an archived value; a Thinginator export carries them (`archived_values`
  per Thing) and an import keeps them. A type change some values do not fit
  (text, number and link included: `abc` is no number) asks to archive
  those, saying how many (`archive_unconverted` on `PUT /classes/{id}`;
  without it 409 `class.field_type_in_use` / `class.option_in_use` with
  `params.archivable` and `params.unconverted_count`, every left-out
  option's values counted). The confirmations of a field or class delete offer
  "Delete archived values" (`discard_values` on the class `PUT`, and on
  `DELETE /classes/{id}`), which drops them instead, with those kept from it
  before. `POST /things/{id}/archived-values/{archived_id}/restore` (409
  `thing.archived_value_no_field`) and `DELETE …/archived-values/{archived_id}`;
  `archived_values` on a Thing. Hiding a built-in block still clears its
  custom fields, as before. Migration `0057_archived_values`.
- **Classes that extend a class.** A class of your own may extend one
  other (SSD extends Storage; `parent_id` on `POST`/`PUT /classes`, left
  out of a `PUT`: kept). Its Things get the parent's fields first, marked
  "from Storage" (`from_class` on a Thing's class fields; `parent` and
  `inherited_fields` on a class), and count as Storage wherever a class is
  matched: `class:storage`, a slot accepting Storage, needs attention
  (`is:incomplete`), a field following or copying a Storage field, the
  dashboard's class counts. A class without a name template names its
  Things with its parent's. One parent, no loops (409 `class.parent_loop`),
  at most 5 classes in a chain (409 `class.parent_too_deep`), and no field
  named like one of a class it extends or that extends it (409
  `class.field_inherited`); a parent of another workspace is 404
  `class.parent_not_found`. A Thing given both SSD and Storage keeps SSD,
  Storage under it; Storage cannot be removed on its own (409
  `thing.class_inherited`, "comes with SSD") and goes with SSD, its values
  archived. Changing what a class extends changes its Things: the save
  first answers 409 `class.parent_change_unconfirmed` with their count
  (`params.things`), and with `confirm_parent_change` they get the new
  chain's fields, the values of fields they lose archived (back if the
  parent is set back). Deleting a class in the middle of a chain puts the
  classes extending it under its parent. The classes page lists classes as
  a tree; the class editor picks what it extends. Class files are version 4
  with `extends` (a class of the file, in any order, or the workspace's);
  a Thinginator export carries `extends` and an import gives the classes it
  makes their parents (never a class already here). Migration
  `0058_class_inheritance`.
- **Names from the class.** A Thing's name may be left empty: its class's
  name template names it (`{class} {maker} {model} {Capacity}`, any class
  field by its name; a number with its unit, `HDD WD Red 4 TB`) and keeps
  the name up to date as its values, the class's name or the template
  change. A typed name stays as typed; clearing it names the Thing from the
  template again. A class with no template uses `{class} {maker} {model}`;
  with nothing filled in, the Thing is `Untitled HDD`
  ([`docs/name-templates.md`](docs/name-templates.md)). The API: `name` is
  optional on `POST /things` and `PATCH /things/{id}` (`null` or blank: named
  by the template), every Thing has `name_is_auto`, and a class has
  `name_template` and `name_template_unknown` (422
  `class.name_template_unknown` for a token naming nothing the class has).
  Exports and class files carry the templates; an imported Thing without a
  name is named by its template. The Thing form's Name is optional: left
  empty, its placeholder is the name the Thing will get, kept up to date as
  the form changes ("Auto"); so is the Name of a new thing made in a slot's
  Fill dialog. The class editor has a Name template field: a
  `{` lists the tokens, a token naming no field is said at once, a renamed
  field is followed, and an example shows the name it gives one of the
  class's things (or sample values). Undoing an Edit N things rename names
  a thing its template named before by the template again.
- **Built-in classes.** Details (quantity, manufacturer, model, serial
  number) and Purchase & warranty (bought on, warranty until, shop, link,
  price) work like classes (the link, `link` on a Thing, is where it was bought
  online: an `http(s)` address, as a link field takes; typed or pasted while
  Shop is empty, it fills Shop with the Shop this workspace's Things on that
  site name most often, else the site's own name, its registrable domain by
  the Public Suffix List without the suffix (`s.click.aliexpress.com` →
  Aliexpress, `rozetka.com.ua` → Rozetka), and never over a shop typed by
  hand, saved, or hidden): a Thing can drop either, and a workspace can hide their
  fields (quantity and price stay) or add fields of its own, and put its own
  and the built-in fields in one order of its own (Classes → Details →
  Order; Quantity first until it moves it), which every thing's page and
  edit form follow. The Order card is the one place that order is set:
  dragged by a handle, ↑ ↓ on it, Alt+↑ / Alt+↓ anywhere in a field's row,
  or Move up / Move down in its ⋮; the Custom fields card above moves
  nothing. The edit form lays both out two to a row, one on a
  phone, in that order: by default Purchase & warranty reads Bought on |
  Warranty until, Shop | Link, Price | Currency. Each built-in field
  declares the other names the search reads as its key (`manufacturer:` is
  `maker:`, `serial_number:` is `serial:`, `vendor:` is `shop:`, `qty:` is
  `quantity:`), in one spec the search, `sort:`, the table and the
  suggestions read (docs/thing-query.md lists them). Under "Warranty
  until", +1y / +2y / +3y count calendar years from "Bought on" (29 February
  lands on 28 February), or from today without it.
- **The date fields' calendar** (Bought on, Warranty until, maintenance
  dates). Today has a ring in the brand colour and a bold number, so the
  picked day is the only filled one. Its number is dark on the orange.
  Clicking the heading goes up to the year's months, then to the decade's
  years, as the Windows calendar does. Escape goes back down a level. Moving
  between levels zooms, and the arrows slide the page; with reduced motion
  both are instant. The neighbouring months' days are dimmer. The keyboard
  focus ring is neutral, so it cannot be confused with today's ring. The
  day, month or year under the pointer gets a light tint on the dark theme
  (a dark one on a light theme), so it is clearly visible on the dark popup
  (UI kit 2.16.0, 2.17.1).
- **Preferences → Date and time** (Settings → Preferences). No line under the heading. The Date
  format and Time zone fields sit at the end of their row, like the other
  rows; on a phone every field goes under its name. While a setting is on
  Auto, its hint says what Auto is in this browser: "Auto: 24h, from
  browser's language", "Auto: Sunday, from browser's language", "Auto:
  Europe/Kyiv, from this device". A chosen value has no hint, but its row
  keeps the hint's space, so switching between Auto and a value no longer
  makes the card grow or shrink (UI kit 2.21.1). Date format keeps "Now: …"
  (UI kit 2.16.1).
- **Settings hints say what a row's name does not.** Lines that only
  repeated the name are gone: General's Name has none, Picture says what it
  takes ("JPEG, PNG, WebP or AVIF up to 10 MB, cropped to a square."), Quiet
  hours keeps one line on and off, so its row no longer changes height, the
  device's notifications row says each browser and phone is turned on
  separately, Maintenance due says it comes on the entry's day at the time
  set under Maintenance (UI kit 2.31.0).
- **Focus after a confirmation.** A confirmation opened over a dialog that
  was still opening gives focus back to the dialog's first field, not its
  last (UI kit 2.30.1).
- **The Classes page.** One search finds classes by name, description and
  field names, the built-in classes' too (any case, accents ignored). The
  built-in classes are a folded group after the custom ones instead of a
  "Show built-in" switch; whether it is open is remembered.
- **Values without typing them.** A text, number or link field of a class
  (or a built-in class's own field) may have a default: a Thing gets it when
  the class is applied (or the block shown), into the field only while it is
  empty, and the add form shows it filled in; emptied there, it stays empty.
  A new default may also fill the Things that have the class and leave the
  field empty ("Fill empty things too"). A value field, saved or just
  added, takes another field's values with Copy or follow… in its ⋮: a
  field of the same type of this class, of any other class, of a built-in
  class (Details → Firmware), or a built-in field such as Purchase &
  warranty → Price. "Copy values now" fills it once, on Save, in the Things
  that leave it empty (from another class's field, only in the Things that
  have that class too); "Follow" writes each change of the source on a
  Thing into it there, where it is empty or held the same value, until it
  is changed by hand on that Thing. Under the field a line says what it
  copies or follows, with Stop copying / Stop following; a new type drops
  the source. Duplicate field (the same ⋮) puts a copy under it that copies
  and follows it. Every value written this way is in the Thing's history,
  saying why. A source removed leaves its followers on their own, with
  their values. In the Thing form (and the new-thing fields of a slot's
  Fill sheet) a field that follows says so under it:
  "Follows Motherboard → BIOS Version. Changing it here stops following on
  this thing.", or "Changed by hand: no longer follows …" once it was.
  While it follows, it shows what its source is typed to at once (Cores
  12, Threads 12), which is what Save leaves in it; typing into it (not
  just clicking into it) stops it following. An empty number field shows
  no grey 0. A source that starts to apply with its default (its class
  applied, its block shown, in one edit or a bulk edit) passes the default
  on to every follower the Thing has, whatever the order of the fields and
  classes, and whether the follower's class or block came in the same save
  or earlier; the history lists those followers with the block's defaults.
  A bulk edit that shows a block and types one of its fields saves the
  typed value (it failed before). Each field of
  a Thing in the API carries `follows` (its source and name) and
  `unfollowed`.
- **Classes as a file.** Classes → Export writes all custom classes, or the
  ones picked with Select classes… (with every class they refer to), as a
  `.classes.yaml` file (YAML only): names, fields in order with their
  settings, defaults and what they follow, by key; no Things, no values, no
  ids, and, when asked ("YAML file with built-in classes' fields and
  order"), the built-in classes as the workspace changed them: the fields it
  added to each, written as a class's are, and their order. Import takes
  such a file (chosen or pasted), previews what it adds and which classes
  the workspace already has (by key), each to Replace, Keep both (under a
  free name, "Server 2") or Skip, and each built-in class's field: already
  here (nothing asked), new (Add or Skip, Add first) or one the class cannot
  take, a field of that name of another type or one past the 64 fields a
  class takes (skipped, saying why); it saves
  it all at once or nothing, the order then applying to the fields the class
  has. A file with built-in classes' fields is version 2 (an older
  Thinginator says the file is newer), any other still version 1, and both
  are read. A reference to a class outside the file, a field following one
  that is skipped, or a file of another version is refused with a message.
- **Default classes for new things** (Settings → General, owners and
  editors): the add form starts with them picked, and a Thing made without
  naming its classes gets them; a place gets none.
- **Photos and documents.** Up to 20 photos per Thing, the first is its cover
  in lists, cards, places, pickers and the dashboard (a card, and a row's
  small square at its start, show it whole, never cropped, inside the same
  inset frame a Thing without a photo shows its initials in); a full-screen viewer with zoom,
  paging and the file's details. Documents (PDF, image or text, up to 50 per
  Thing) with a name and a kind (manual, receipt, warranty card…). The Add
  form takes photos and documents; they go in once the Thing exists, and one
  that fails is named while the Thing stays. In the Add and Edit forms every
  photo, saved or just picked, is one row in one list: a square picture of
  it, its name over its type and size (or "Uploading…" and what failed while
  Save sends it), ★ Cover and Remove at its end; a handle drags a row (a
  finger at once; Alt+↑ / Alt+↓ from the keyboard), Cover makes a photo the
  first, and Save leaves the Thing's photos in that order, a picked one where
  it was put (`PUT /things/{id}/photos/order` after the uploads). Picked
  documents (the Add form, a document's dialog) and Import's files are listed
  in rows of the same kind, 64px tall, a picked image with its own picture
  (UI kit 2.21.0). Photos and thumbnails are cached by the browser for good
  (they never change under their address); documents are never cached, so a deleted one does not stay
  on a shared device.
- **Money.** Each workspace has a default currency (Settings → Workspaces →
  the workspace; EUR
  until changed); a price keeps its currency and nothing is ever converted. A
  currency is an ISO 4217 code (any case, withdrawn ones such as HRK too):
  the API, the import and search refuse any other (`price>1000eru` points at
  `eru`, "Unknown currency"); a code saved before stays shown, and
  searchable in its workspace, until the price is edited. A
  price is what one piece cost, as in Homebox: totals (the dashboard's "What
  it cost", what is inside a Thing or a place) add each owned Thing's price
  times its quantity, one currency at a time, and a Thing of several pieces
  shows its line total (`₴4,199 × 3 = ₴12,597`).
- **Purchases.** A Thing bought more than once keeps each purchase: its day,
  vendor, link, how many, what they cost (typed as the price of one or of
  them all; the other one follows) and a receipt among the Thing's
  documents. The Thing's purchase fields are its latest purchase. "Buy more"
  on the Purchase & warranty card starts from the latest purchase (vendor,
  link, price of one, currency) and adds its quantity to the Thing's, with
  one History entry; the Thing's first purchase is counted in its quantity
  already. Bought two times or more, the card lists each purchase with the
  average price of one and the cheapest, per currency (never averaged across
  currencies). Deleting a purchase leaves the quantity as it is.
- **Maintenance.** A Thing's page has a Maintenance card: entries planned
  (with an optional day: "due in 5 days", "overdue 3 days") or done, each
  with a cost in any currency and notes. "Mark done" completes a planned one
  on today's date, which can be changed. The card's header says what the
  done entries cost, one amount per currency; maintenance is not added to
  "What it cost" or to what a Thing's contents are worth. Up to 500 entries
  per Thing.
  The card plans: what is scheduled, overdue and repeating, each entry's
  notes on a line under it (as on the Maintenance page's rows). What was
  done stands in the Thing's History (below). Its form
  has Repeat (every N days, weeks, months or years, counted from when it was
  done or from the planned day); Mark done asks the day, cost and notes and
  shows where the next one lands; a repeating entry's ⋮ adds Skip, Postpone
  (this one's day only), Edit repeat and Stop repeating.
  The Maintenance page (menu → Maintenance, its badge the overdue count)
  lists the workspace's entries: Upcoming (owned Things' open entries, the
  overdue first; overdue, 7, 30, 90 days or all; "3 scheduled · 1 overdue"
  under the title, "2 of 5 scheduled" under a search or a filter, from
  `scheduled` on its first page) and History (done and
  skipped, with what they cost), searchable by Thing or entry and filtered
  by place, tag and repeating; each row opens its Thing and an open one has
  a quick Done (`GET /maintenance`, `GET /maintenance/summary`). The
  dashboard's "Maintenance due" links there (to the overdue ones when any
  are), leaves skipped entries out and has a Done on each row.
  An entry can repeat (`repeat` on `POST /things/{id}/maintenance`: every N
  days, weeks, months or years, counted from the day it was done or on its
  own calendar, where Jan 31 monthly is Feb 28, then Mar 31). Its series
  keeps one open entry: Mark done (`POST …/maintenance/{entry_id}/done`) or
  Skip (`…/skip`) closes it and plans the next in the same step, never two;
  the planned ones count toward the 500. Moving the open entry's day moves
  that one only. Edit repeat (`PATCH /things/{id}/maintenance-series/{id}`)
  changes the rule and what the next ones copy; Stop repeating (`DELETE`)
  removes the open entry and keeps the done and skipped ones. Deleting a
  series' open entry leaves it waiting (`open_id` null) until `next_on` on
  that `PATCH` plans one; deleting its last entry removes it. Up to 50
  series per Thing (migration `0028_maintenance_series`; existing entries
  stay one-offs, as they were).
  A daily digest over Web Push, per account and off until it is turned on
  (Settings → Notifications; `GET`/`PUT /account/maintenance-digest`): at
  the time the account picks (09:00 by default) on its Preferences time
  zone's clock (the zone chosen in Preferences, else the one its browser
  last reported, else Kyiv; Settings → Notifications names it, "Times in
  Europe/Kyiv · change in Preferences", its link a quiet one in the line's
  colour that opens Settings → Preferences on Time zone
  (`/settings/preferences#time-zone`), and has no zone of its own), one
  notification per workspace with
  something overdue or due today, "2 overdue, 1 due today", which opens the
  Maintenance page; each day's replaces the one before, and a restart or a
  second replica never sends a day's twice. Settings → Notifications also turns
  notifications on for the device (backend-kit's `/push` routes). Web Push
  is always on: the API's first start creates the installation's key,
  `/app/data-secrets/web-push-vapid.key` on the `data-encryption-keys`
  volume beside the keyring (backend-kit 2.5.0); **back it up with the
  keyring**, since a new key makes every device subscribe again.
  `WEB_PUSH_VAPID_PRIVATE_KEY` / `WEB_PUSH_VAPID_SUBJECT` still override
  it (migration `0029_maintenance_digest`).
- **Maintenance rules.** A rule is a name and a search, such as "SIM
  cards" with `class:SIM sim.expiry<+60d`. Maintenance → Rules lists every
  Thing the search finds right now. A Thing that starts to match is there at
  once, and one that stops matching (its date edited) is gone. When the
  search compares a date, each Thing shows that date, the date passed first.
  A bound counted from today is a lead time: under `sim.expiry<+80d` a SIM
  card is to be acted on from the first day the search finds it (79 days
  before it expires), and its row says "today" or "7 days late", with
  "in 72 days" or "expired 3 days ago" beside the date. A rule counts the
  Things past their date as "expired" (another date: "past date"). The
  switch to its snoozed and ignored Things shows only while it has some. The
  Rules tab has the page's search (a rule's name or search), New rule in the
  page's header, and each rule's ⋮ menu: Edit, Mute or Unmute, Delete (asking
  first). A muted rule still lists what it finds but tells no one: no
  notification, nothing in the digest or the nav's badge; unmuted, it tells
  only of what it finds after (migration `0064_maintenance_rule_muted`); the
  own export and import keep a rule muted. The
  nav's Maintenance badge counts the Things the unmuted rules find besides
  the overdue entries, each Thing once. The page's view switch splits that
  count: Upcoming's badge is the overdue entries, Rules' the Things the
  unmuted rules find besides, so the two add up to the nav's (none at zero;
  History has none). They are drawn as the Filters count beside them, in
  the theme's colour (the nav's badge stays red). Both follow a Done, a
  snooze, an ignore or a mute at once. A Thing can be snoozed for 7, 30 or
  90 days, or ignored under one rule. Undo on the toast, or Stop snoozing and
  Stop ignoring, brings it back. Nothing else is kept per Thing. The rule's
  dialog has the Things page's search box and shows what it finds as you
  type. Create maintenance rule… in the Things page's search menu starts one
  from the current search. When a rule newly finds a Thing, the daily
  Maintenance digest says so once, with a "Maintenance rule" notification
  (bell, push, ntfy); a Thing back after a snooze is told of again. Rules
  travel in the own export and import. As with a list, a rule's search
  follows a class that came in under another name and a field that went to
  Imported extras, and the import says so (or that the search is too long to
  follow them, or that a field it names was left out); one that cannot be
  read is left out with a warning. A workspace holds up to 50 rules (migration
  `0060_maintenance_rules`).
- **Low stock: one field against another.** After `<`, `<=`, `>` or `>=`, a
  search may name another field of the same Thing:
  `class:consumable quantity<consumable.keep` finds each Thing below its own
  minimum, `warranty<consumable.restock_by` compares two dates. A number is
  compared with a number and a date with a date; anything else is refused,
  pointing at the field that does not fit. A Thing without either value is not
  found. `:`, `=`, `!=` and a quoted value are as before. The search box colours
  such a field as a key and offers the fields of the same type. A maintenance
  rule with a search that compares no date (low stock) has each Thing it finds
  due today. A rule or list naming a class only in such a value carries it in
  the own export and follows it when it comes in under another name.
- **Out of stock.** A Thing's quantity may be 0: it stays where it is, with its
  status and history, shows "0 · out of stock" on its page and Out of stock in
  lists and tiles, and `quantity:0` finds it. The quantity's − goes down to 0. An
  import keeps a 0 as it came (migration `0061_quantity_zero`; the downgrade
  stops while a Thing is at 0).
- **Counted classes: − and + where stock is taken.** A class page's Stock →
  Counted marks a class whose Things are counted, as consumables are (a class
  extending it is counted too). A counted Thing's quantity has − and + on its
  page in view mode, in its Qty cell in the Things table and a list's table, and
  in its row under a maintenance rule: one press is saved at once (a run of
  presses is one History entry), down to 0. A viewer sees the count only
  (`ClassIn.counted`, `ClassOut.counted` / `counted_inherited`, `counted` on
  every Thing; migration `0062_counted_classes`). Class files carry it as
  version 5 (`counted: true`), and the own export too; the class import in the
  browser now reads versions 1 to 5.
- **Notifications.** A bell beside Search at the top of the sidebar (in the
  top bar on a phone) opens the account's inbox (`/api/notifications`):
  Unread (the default) and All, Mark all as read, and a gear to Settings →
  Notifications; on a phone it is a sheet. Settings → Notifications picks, per event
  (maintenance due, overdue, the daily digest) and channel (in the app,
  push, ntfy), what is sent: a table whose columns are headed App · Push ·
  ntfy, each with an ⓘ saying where it goes (the bell here; the browsers
  and phones under Devices; your ntfy topic), and an All box per column
  that is on, off, or a dash when only some events have it, and turns the
  whole column on or off in one save. The boxes in the rows carry no words
  of their own; a screen reader hears "Maintenance due via Push". On a
  phone the three columns fit beside the names (UI kit 2.19.0). The row
  under the pointer, or whose box the keyboard is on, is lit across its
  boxes, so an event is easy to follow to its columns (UI kit 2.20.1). ntfy is each account's own: a topic URL
  (`https://ntfy.sh/<topic>` or a server of one's own; Generate fills a
  random ntfy.sh topic), an optional access token that is never shown
  again, and Send test. The server needs no setting for it; a topic URL
  must be https and is checked against the outbound address rules when
  saved and before each send. Deliveries go through a retried outbox.
  Quiet hours hold push and ntfy (never the in-app list) until they end,
  and Settings → Notifications says so while they do: "Push and ntfy:
  Paused until 07:00 · quiet hours" under What you are told about (the end
  on the quiet hours' zone, in the browser's time format; it comes and goes
  with the page open). `GET /api/notifications/preferences` answers until
  when (`quiet_hours.active_until`, null outside the window) and when the
  next window starts (`quiet_hours.next_start`).
  Migration `0036_notifications` adds the four notification tables; an
  account whose digest was on keeps it as the digest's push preference.
- **Push devices.** Settings → Notifications lists the account's
  devices (`GET /api/push/devices`): This device first, each with when it was
  added and last sent to, Send test to that device alone (this browser's
  too: "Notifications on this device" has no test of its own; UI kit
  2.33.0), Rename and Remove
  (`PATCH`/`DELETE /api/push/devices/{id}`, `POST .../{id}/test`; all behind
  the sign-in, 401 without it). A removed device stays off until it is turned
  on there again. backend-kit 2.9.0; the device list is @inator/ui-kit's
  (2.15.0 and later). Migration `0044_push_devices` adds the device name,
  last sent and removed times to the push subscriptions.
- **ntfy on a private network, tokens encrypted.** `NTFY_ALLOWED_NETWORKS`
  (CIDRs) lets topic URLs reach a self-hosted ntfy on a LAN, plain http only
  to an IP address inside it; `NTFY_BLOCKED_NETWORKS` refuses networks
  whatever else says. Loopback only when listed, cloud metadata never;
  IPv4-mapped and NAT64 addresses are judged by their IPv4 address; a bad
  entry stops the start. Each account's ntfy token is now
  stored encrypted with a keyring file the migration step creates
  (`DATA_ENCRYPTION_KEYRING_FILE`, Compose volume `data-encryption-keys`);
  migration `0037_encrypted_ntfy_tokens` encrypts the tokens stored before
  it. **Back up the keyring apart from the database** (README "Encrypted
  secrets").
- **History** of what happened to each Thing: created, changed (which
  fields), moved, status, classes and slots, files, maintenance added, done,
  changed or removed, imports. Any member who can edit can delete an entry.
  An entry's other Things and classes are links to their pages while they
  are there ("Duplicated from Lamp", "Moved to Shelf · from Garage", "Is
  now a Server"), plain names once deleted: `linkable_thing_ids` and
  `linkable_class_ids` on each entry name the ones that may link.
  Its done maintenance entries stand in it too, on the day each was done, with
  their cost and their whole notes: `GET /things/{id}/events` merges them in
  (`event_type` `maintenance_record`, the entry in `maintenance`), in the place
  of the history entry that recorded it done, held within the day it was done
  (UTC, from 14 hours before its midnight; one logged for a past day stands
  at the end of that day, as does one logged west of UTC on its own day after
  UTC midnight), newest first
  by `(created_at, id)` across both; `kind=maintenance` keeps the maintenance
  (done entries and the entries about maintenance) and `kind=changes` the rest,
  each with cursors of its own. "+ Log" (in History's header, outside edit
  mode too) writes something that happened
  ("Broke", "Repaired") as a done entry, today unless another day is picked,
  with an optional cost and notes and no plan, so the Maintenance page, the
  costs and the digest count it; in edit mode a done entry's row has a pencil
  and a bin, which change it as maintenance.
  Edits (field edits, the entries of photos and documents, and a class or
  built-in class added or taken off or its fields removed; a class deleted
  from the workspace is not one) are left out of History's first tab outside
  edit mode, which is then called "Important" and counts them ("All" in edit
  mode, with them); the Changes tab shows them in either mode. Every entry's time stands in one column at the right edge.
  Outside edit mode an entry has no buttons; in edit mode each row ends,
  after its time, in its own bin (a done entry's pencil before it), with a
  mouse and on a touch screen alike, the times still in one column and the
  bins under one another. The fields one Save changed are one entry, «Edited 3 fields», that
  opens to a line per field («Set maker: DELONGHI», «Cleared maker (was
  DELONGHI)»). Entries written by one save share `save_id` on
  `GET /things/{id}/events` (migration `0015_event_saves`; older entries have
  none and stay one entry each), and an export keeps them together. A run of
  quantity presses (− and + in edit mode, or any client sending `quantity`
  alone) is one entry from the count before the first to the last («1 → 6»):
  a `PATCH` within 2 minutes of the same person's quantity entry, with
  nothing else recorded for the Thing since, carries that entry on (its
  `created_at` moves to the newest press) and removes it when the count is
  back where it began.
- **Export.** ⋮ → Export on a Thing (with what it holds, or alone) or
  Settings → General → Contents → Export (the whole workspace) downloads a ZIP with details, classes,
  tags, photos, documents, maintenance and history, carrying no ids, users
  or emails. "Hide names outside this export" (`hide_outside_names`) makes
  its history call a Thing it does not hold "another thing" or "another
  place", never by its name nor its label number.
  The whole workspace's export carries its lists too (format version 2,
  `lists.json`): a dynamic one's search, filters, view, columns and sort as
  saved, a static one's Things in its own order with their notes. A Thing's
  export has none. Version 3 carries each Thing's repeating maintenance and
  skipped entries; an older export imports as before.
- **CSV for a spreadsheet.** Export CSV in the Things page's list menu (every
  Thing the search finds), Export → Export CSV in the selection bar (the picked) and ⋮ → Export inside as
  CSV on a place (everything inside, with a total per currency of what the
  owned ones cost) download the table's columns plus label number, place
  (`Place`, its places joined by an ASCII ` / `),
  status, quantity, price, total, currency, purchase date and warranty end:
  UTF-8 with a BOM for Excel, RFC 4180, formulas defused (`GET`/`POST
  /things.csv`).
- **Import of a Thinginator export.** Settings → General → Contents → Import
  → Thinginator export brings what an Export made, here or in another Thinginator: the tree,
  classes, values, slots, photos, documents, maintenance and history, with
  one "Imported" entry on top. A class of a name the workspace has is that
  class (no more `Server (2)`). The preview lists every class and field the
  export would add, each with how many values it carries in how many
  Things: a new class, a field the workspace's class of that name or a
  built-in class lacks. Each is Add (the default), Skip (its values are left
  out) or Imported extras: one new class, `Imported extras`, holding every
  field sent there, named "Server · RAM", which a Thing gets when it holds a
  value in one of them. A field the class cannot take (one of that name of
  another type or unit is there, or the class has its 64 fields) offers
  Skip or Imported extras, and goes to Imported extras unless skipped, so
  nothing is lost by default. A line under the rows says what the choices
  leave out and what they move; a slot that would accept a skipped class
  says it no longer does. A list of the export that names a field which
  went to Imported extras (its search, a `sort:`, its columns) names it
  there (`sum(server.ram)` → `sum(imported_extras.server_ram)`), and the
  import says so; a search that would grow past 500 characters doing it
  stays as it was, and the import names the field it no longer means; so
  does a list naming a field that was skipped where the class here has one
  of that name of another kind (it finds that one now). A
  field Imported extras holds already takes none of its room, and the
  preview says which rows find no room left there (it holds 64 fields at
  most) and are left out. On a phone each row's choice sits under what it says. The choices are kept with the import: a run that stopped carries on
  with them, and the same export imported again adds no class and no field,
  its extras going to the Imported extras it made before. Migration
  `0053_import_choices` adds an empty `choices` column to `thing_imports`. You choose the place it goes into; taken label numbers get the next free
  ones; importing the same export again adds nothing. Lists come after the
  Things (the preview says how many): one of the same name and settings is
  used as it is, another of a taken name comes as `Wishlist (2)`; a static
  list's item whose Thing is not imported is left out with a warning. A
  version 1 export, without lists, imports as before.
- **Nested tags, with an icon and a color.** A tag can sit under another
  (Electronics › Cables › USB, five levels at most, never under itself or a
  tag below it) and have an icon and one of a few colors; a tag without
  them looks as before. Tags, a page of the main menu (`/tags`; the old
  `/settings/tags` opens it), shows the tags as a tree; Edit (owners and
  editors) puts a tag under another or under a new one typed in, and picks
  its icon (the kit's set or an emoji) and color (each light enough that a
  chip's name reads at 4.5:1 on the app's surfaces); a
  Thing's tag chips and the bulk edit's tags show them. Filtering by a tag (the Tag filter, `tag:`, a list's
  tag, Maintenance's tag) finds the Things of the tags below it too:
  `tag:electronics` finds the USB cable. A Homebox import keeps its tag tree,
  icons (the closest of the app's; one with no match is left out with a
  warning) and colors (the nearest of the app's); importing an export again
  fills in a tag's parent, icon and color only where it has none. The
  export (format version 4) carries the Things' tags with the tags above
  them; an older export's tags come in at the top as before. Migration
  `0052_tag_tree` adds three empty columns to `tags`.
- **Tags: New tag, search and Delete.** The Tags page is laid out as
  Classes: **New tag** in the header (a name, and optionally the tag it sits
  under, an icon and a color), a search that keeps the tags above a match,
  and a ⋯ per row (shown on hover or focus, always on a touch screen) with
  Edit and Delete; a row (its chip or its count) opens Things filtered by
  the tag, as a Thing's tag chip does. Delete says first how many
  things have the tag ("Remove from 12 things and delete?"), then takes it
  off them, each with a History entry as a bulk tag removal writes, and
  deletes it; the tags under it move up a level. `DELETE
  /api/things/tags/{id}` does it in one transaction and answers
  `{things_count, moved_up}`; with `?expected_things=` (the count the
  confirm named) another number now deletes nothing (409
  `tag.things_changed`, with the number now), and the page asks again. New
  tag sends `create_only: true` to `POST /api/things/tags`: a name the
  workspace has, in any case, is refused (409 `tag.name_taken`) and that tag
  left as it is. A save of a Thing's tags now waits for a tag's delete
  instead of failing on it. `GET /api/things/tags` now lists every tag of
  the workspace, one no Thing has too (before, only the tags a Thing had and
  those above them).
- **Import from Homebox.** Settings → General → Contents → Import (for the
  workspace's owners; also "Import from a file" on an empty Things page and in
  the Add thing dialog, wherever it opens, at the left of its footer) takes Homebox's collection export ZIP, shows what it would add (places, things, photos, documents,
  tags, maintenance entries, label numbers already taken, warnings), then
  imports in the background with progress. Label numbers already taken get
  new ones (or the Things are skipped); importing the same export again adds
  nothing; prices and maintenance costs are read in a currency you pick and
  every imported Thing can get a tag. Homebox's maintenance entries become
  the Thing's maintenance (done or planned); those an earlier import put in
  the history are moved there by migration `0014_maintenance_records`. A file the export lists twice is stored once. An import that stops (a restart, a deploy) carries on with the Things no attempt has handled, each counted once, even if the archive reads in another order or it carries on under another conflict policy (migration `0032_thing_import_refs`; an import stopped before it carries on after its first `done` Things, as before). Owners only.
- **Add and add another.** The Add thing dialog adds a Thing and stays
  open for the next: the place, classes, status, "It is a place", tags and
  currency stay, the name, number, notes, photos, documents and other
  per-Thing fields start empty, the focus goes back to Name, and a line
  links to the Thing just added. Not on a label's page. The owner's Add
  thing dialog is wider (680px) to hold Import, Cancel and both add buttons.
- **Add thing starts as the search reads.** Status is the Thing form's
  first row. On the Things page (a dynamic list included) the Add thing
  dialog starts with what the search shown, the default search in it, pins
  down: `status:wanted` makes the new Thing wanted (its button then says
  "Add wanted"), `status:gone` gone; a search's one `tag:` that names an
  existing tag, one `class:` and one place (the Place filter, a
  `place=`/`place:` only one place answers, or else an `in:`/`parent:` only
  one Thing answers, place or not, looked up as Add opens) come along too,
  all still changeable. A search that leaves them open
  (`status:owned|wanted`, two places or Things of one name) starts as
  before: owned, nowhere.
- **Ctrl+S / ⌘S saves** where a form has a Save (a Thing being edited, the
  dashboard's card, chart, group and JSON dialogs, maintenance edits, a
  document, slot limits, a list's note and name, a class, a built-in
  class) instead of the browser's "Save page"; with nothing to save it does
  nothing. In the Add thing dialog it presses Add thing, as a click does
  (missing fields shown the same way). Inside any other dialog without a
  Save it does nothing; only a page without a form keeps the browser's
  "Save page". The button's tooltip names the key.
- **QR codes, labels and Scan.** A Thing's ⋮ → QR / label shows its QR code
  (made in the browser, no QR service) to download as PNG or SVG or print as a
  label; the code holds only a link to its label number's page in its
  workspace (`/a/000-042?workspace=<id>`, `/things/<id>` without a number),
  which opens after sign-in. Labels (`/labels`, from that dialog, the Things
  selection bar's Print labels, or a place's ⋮ → Labels for everything
  inside) print on a label maker's roll (62 × 29, 29 × 90, 50 × 25 mm) or
  an A4 sheet (3 × 8, Avery L7159; 4 × 10, Avery L7654; or plain A4 cut by
  hand, at a width and height typed in, 15–190 × 10–280 mm, as many as fit
  inside an 8 mm margin, light grey cut guides on every cut), each label
  drawn with any label template, built-in or the workspace's (QR + name +
  code until another is chosen; each stock starts with the template last
  picked for it, kept for the workspace). A
  label's words get smaller, down to 5 pt, before they are cut with "…".
  Whether
  a label shows where its Thing lives is its template's: `{place}` (the
  place it is in) or `{path}` (every place it is in, `Garage › Shelf 2`). Scan (the Things page's header) reads
  codes with the camera: ours and Homebox labels' links open their Thing, a
  label number alone finds it, anything else is searched for; What's inside
  shows a card with a box's name and contents over its code. The mode (Open,
  What's inside, Scan several) is the page's first row and governs the camera
  and the typed number alike. Scan several gathers the Things scanned, each
  once, for the selection bar (Move, Status, Add to list, …); the selection
  is kept on the server per account and workspace (`/api/scan-session`), so
  it survives a reload and shows on the account's other devices, a phone's
  scans appearing on an open computer within seconds. Each Thing scanned
  into it buzzes (on a phone), beeps and lights its row for a moment; one
  already in it plays a lower tone and says so, and the same Thing again
  within 2 seconds stays quiet. The beep is on until the speaker button at
  the top right of the Scan page's header (in Scan several, the one mode
  that beeps) turns it off; the choice is kept on the device. Its
  rows show each Thing's cover, small, and open the Thing. Clear, or an
  action on it, ends it; one left alone for 24 hours is over. The camera
  needs HTTPS; the page says when it is refused or missing, and a number can
  be typed instead.
- **Print on Niimbot.** The label page (a Thing's QR / label dialog opens
  it with Print label) prints straight to a Niimbot D11_H label printer over Web Bluetooth (Chrome or
  Edge on a computer or Android, over HTTPS; not iOS, Firefox or Safari),
  with no server in between: 12 × 40 mm labels with gaps by default (other
  12 mm rolls or a size typed in), the QR code at one end and the label
  number (and the name, when it fits) beside it, a dot-for-dot preview,
  density 1–5 and copies kept on the device, a whole place's labels in one
  print with its progress and a Cancel, and the printer's errors (cover open,
  out of labels, busy because the NIIMBOT app holds it) said in words. See
  [`docs/niimbot.md`](docs/niimbot.md).
- **Label templates.** Print on Niimbot draws its labels from a template:
  built-in ones (QR + code, QR + name + code, QR + name + place, Big
  code, Name only) that fit every label size, "3 per label · QR + code"
  (three Things a label, on rolls 30 mm and longer), and the workspace's own,
  written in YAML in mm with the Thing's fields (`{name}`, `{place}`,
  `{field:Serial number}`…), previewed as they print and checked line by
  line. **New template** starts one key a line (`qrcode:` with `x`, `y`,
  `size` indented under it, as a saved template reopens); the
  `{x: 0, y: 0, size: 12}` form and the keys level with `qrcode:` are still
  read. A QR code too small to scan is named at its `size` line in every
  form. A label may be any printer's: 5 to 1000 mm across the tape and 10 to
  1000 along (a template's `size`, a size typed in), what the browser can
  draw at a printer's dots. With a printer connected that prints less
  across than the label, the print card, Printer settings and the template
  editor say how much of it is left blank ("B21 prints 48 mm across: the
  outer 12 mm of this 60 mm label are not printed"), as does the editor
  for an item past its printhead; with none connected nothing is said, and
  the previews (the print card's, the template editor's, the test label's)
  draw the whole label, built-in templates laid out across all of it, as a
  printer as wide would print it, up to the widest printhead of a printer
  the app can drive (the ET10's, 200 mm); once one connects they are what
  it prints. A printer whose model the app does not know is printed for as a
  D11_H, and the warning says so ("This app does not know N9-4021's model
  and prints for a D11_H, 12 mm across: …") instead of giving it the
  D11_H's 12 mm as its own.
  `repeat: N` (1–4) splits a label along its length into N slots, a
  Thing in each with a dashed cut line between: N Things print on
  ceil(N/repeat) labels, every copy a slot of its own (Print 7 labels on 3),
  and a sheet's label holds as many. Owners and editors write them; the template last
  picked for a label size or a sheet stock is kept for the workspace and the
  next print starts with it (a viewer's pick lasts for the visit); every
  member prints with them. API: `/api/label-templates`,
  `PUT /api/label-template-defaults`. A template's, a class file's or a
  dashboard page's YAML writes `y`, `n`, `yes`, `no`, `on`, `off` plain
  (`y: 0.4`, not `'y': 0.4`); it is YAML 1.2, read back the same here, while
  a YAML 1.1 reader (PyYAML) takes those words for booleans (UI kit 2.30.2).
- **Labels page.** Labels has its own place in the menu (`/labels`), in
  two tabs: Print, a print workspace (on the left what to print, each with
  its cover photo, with a search to add Things and places,
  a place with everything in it, and Remove; opened with the Things page's
  selection, a whole search less those let go, `?q=` for a saved search,
  or a place's Labels; then the Niimbot, as one batch with its progress and
  Cancel, saying which labels did not print when it stops part way and
  printing just those again; while it prints, another tab, another page or
  a reload asks "Stop printing?" first; or Sheets & PDF as before; a search
  or a place added holds at most 500 labels and says when there are more;
  beside it one Print on card with everything about where they go: for the
  Niimbot its printer, Connect and Disconnect, which printer it is, its
  battery, the labels left on its roll and whether its cover is open, this
  device's labels, density and copies, the template, the preview and the
  one Print with the count; Test label… shows and prints a calibration
  label for the size: a frame, corner squares at an equal inset, a
  millimetre ruler, lines 1–4 dots wide, a checker and text sizes, see
  `docs/niimbot.md`; Printer settings' Print offset moves every Niimbot
  print (and the test label's preview) by up to 10 printer dots across the
  label and along it, kept on the device, for a printer that prints off the
  middle: set it until the test label's frame and corner squares sit even;
  an old link to `?tab=printer` opens Print) and
  Templates (the templates and their editor, moved here from their
  dialog; Settings → Workspace → Labels and the print dialog's Templates…
  open it, keeping the labels being printed; a template saved there is no
  longer picked for that print by itself: choose it in Template). Leaving a
  template with changes not saved (Back, another tab, the menu, another
  page, a reload) asks first. A browser without Web Bluetooth says so in
  the Print on card; templates and PDF labels work there as everywhere.
- **Labels: what to print is remembered.** Each Thing in To print opens
  from its row (a link, so a new tab keeps the list). To print is kept on
  the device for each workspace: Labels opened from the menu shows it again,
  less Things deleted since (a Thing that is gone no longer fails the whole
  list, for a link's `ids` too). Things arriving from Print labels while a
  different list is kept ask "You already have N labels to print": Add
  (after the ones kept, each once, at most 500), Replace, or Keep (also
  Escape).
- **Labels: blank labels.** Add blank in To print adds N labels with a
  code each and `____` for the name, to write on and stick on a Thing that
  gets that code later; no Thing is made. The flow: print blank labels,
  then add Things, and each new Thing takes the next printed code, so its
  sticker is already on paper (Things are numbered as before: one past the
  highest Thing's). Add blank starts past every Thing's code and past the
  highest blank printed in the workspace, from any device (Niimbot on the
  phone, sheets on the desktop), so no sticker already printed is printed
  again; a first code can be typed, and codes a Thing has or the list has
  already are skipped and shown before they are added. Printing raises that
  mark and never lowers it: a lower reprint leaves it (new
  `workspaces.asset_ids_issued_through`, migration 0065, read only by Add
  blank; `GET /api/things/asset-ids/blank-next`, `POST
  /api/things/asset-ids/blanks-printed` for owners and editors, `GET
  /api/things/asset-ids/free?start=&count=`). Adding blanks keeps nothing
  until they are printed; Print (and the Niimbot's print of the rest)
  checks them first and asks (Cancel, Leave them out, Print anyway) about
  any below Add blank's code: they may be on stickers printed already, on
  this or another device, or be a Thing's code. After a sheets print, "Did
  the blank labels print?" asks before the mark moves (the browser does not
  say when its print dialog was canceled); a Niimbot print moves it past
  the blanks that came out, also when it stops part way. A first code typed below Add blank's start says it
  may already be printed; one past it warns that the codes between are
  skipped for good once printed. Blank labels print with the Things in one print,
  are remembered and asked about with the list, and are removed like a
  Thing's row; their row opens nothing. Viewers have no Add blank.
- **Search everything with /.** `/` (outside a field) or Ctrl K / ⌘K opens
  one search over Things, places, lists, classes and the menu's pages, on
  every page, the Things page included; "Search /" sits in the sidebar and a
  magnifier in the phone bar. It takes the Things search language
  (`class:server ram>=64`) over the workspace's default search; what the
  default leaves out by status comes last, one group per status: Wanted,
  then Gone (with the built-in default), places included, unless the text
  names a `status:`.
  Arrows and Enter open a result, "See all" hands the text to the Things
  page. The empty field shows the last picks, the saved searches and the
  language's keys (`class:`, `tag:`, `place:`, `status:`, `is:`, `sort:`);
  the pages are under Pages, or found by name. As you type, it suggests keys
  (`cla` → `class:`) and the workspace's classes, tags and places after
  `class:`, `tag:` and `place:`; Tab or Enter on one puts it in the field.
  Lists, classes and pages are matched by a query's plain words, so
  `class:server nas` still finds a list called NAS.
- **Accounts and workspaces:** the first account registers with
  `BOOTSTRAP_CODE` and is the admin (README «Setup»); everyone else by
  invite unless an admin opens or closes registration. Invites read
  `THING-XXXX-XXXX-XXXX` (any case, dashes and prefix optional; older
  `WI-` codes still redeem) and are stored only as hashes: a code is shown
  once, when it is made. Shared workspaces, password change, and API
  tokens for scripts.
- **Where you are signed in.** Settings → Security → Sessions lists every
  browser signed in to the account: this device first with its badge, then
  each other one's browser and system ("Firefox on Linux"), address, when
  it was last active and the day it signed in. Sign out on a row ends that
  session at once; "Sign out all other sessions" asks first, and signing
  this device out asks too and opens the sign-in page. A session signed in
  before this release shows "Unknown device" until its next refresh (within
  ten minutes of use). Migration `0049_browser_session_client` adds the
  browser and address columns to `browser_sessions`; nothing is rewritten.
  A chip under each session's device says how it signed in: "Password", or
  for single sign-on the provider's name ("Authentik"; "SSO" without one;
  `auth_method` / `auth_provider` on `GET /api/auth/sessions`). A session
  signed in before migration `0050_browser_session_sign_in` (two nullable
  columns, nothing rewritten) has no chip for as long as it lasts. Every
  session row has the same shape on a phone and on a computer: the device's
  name on one line (cut short when long), its chips ("This device" first,
  then the sign-in method), "address · last active", then "Signed in
  <date>", with Sign out at the row's end.
- **Account pictures.** On Settings → Account the avatar itself is the
  control: a click on it or on the pencil on its corner (or Enter) opens
  Upload photo / Remove photo. Upload photo takes a picture (up to
  10 MiB), crops it square (drag the square or a corner, or the arrows and
  + / −); Remove photo removes it (after asking "Remove your avatar?"); it is kept as a 256 px WebP without the file's
  metadata and shows, always round and with no square frame around it, in
  Settings → Account, the account menu and on Members (`PUT`/`DELETE /api/auth/avatar`, migration
  `0035_user_avatars`). Workspaces keep their rounded square. Members
  and Settings → Users show each person the same way: the round avatar (the
  initials without a picture), the name, "you", and a disabled account
  greyed with a Disabled mark; a pending member invite shows an envelope
  where the avatar would be, under the Pending group's title (UI kit 2.14.0).
  With single sign-on, the provider's picture (the `picture` the provider
  sends) becomes your avatar when you sign in, unless you uploaded one:
  your own picture is never replaced, and removing it brings the provider's
  back at your next sign-in. While the avatar is the provider's picture,
  Remove photo in Settings → Account's photo menu is off, saying "Synced
  from <the sign-in button's label>. Change it there, or upload your own."
  (`/auth/me` `avatar_source`, `avatar_sso_label`; backend-kit 2.24.0, UI
  kit 2.49.2). A picture that cannot be fetched changes
  nothing and never stops the sign-in. `OIDC_SYNC_PICTURE=off` turns it
  off (README «Single sign-on»). Migration `0054_oidc_identity_picture` adds
  two empty columns to `oidc_identities` (backend-kit 2.23.0). With
  Authentik: a Gravatar is used when there is one, never Gravatar's default
  image; Authentik's generated initials are never used; an inline picture
  is used without a download (backend-kit 2.23.1). A picture uploaded into
  Authentik and sent inline in the sign-in token, up to about 550 KB, no
  longer stops the sign-in (backend-kit 2.23.2).
- **Workspace pictures.** Settings → Workspace → General has a Picture row:
  a workspace's owners and editors upload one (cropped square, re-encoded,
  metadata gone), change or remove it (Remove asks first); a viewer sees it and why they can't
  change it. It stands in place of the initials on the account block, in its
  menu and in the Settings switcher, for every member (`PUT`/`DELETE
  /api/workspaces/{id}/avatar`, `avatar` on each workspace of `/auth/me` and
  `GET /api/workspaces`, migration `0042_workspace_avatars`).
- **Lists by keyboard.** Every list moves the same way: the arrows,
  Home/End, and one Tab stop per list (UI kit 2.10.0).
- **Quiet buttons look like buttons.** A secondary action with a label
  (Unlink and Remove in Settings → Account's sign-in methods, Cancel beside
  a row's main action, a settings list's Clear and Done while selecting,
  Enter code / My code on a shared list's page) has a thin frame at rest
  instead of reading as bold text on the card. Under the pointer it tints as
  before, in red for a destructive one, and keeps its size; a row's ⋮ and
  other icon-only actions stay unframed (UI kit 2.17.0).
- **Triggers in a heading or a bar have no frame.** The saved-search
  switcher over the Things list ("Custom search ▾", All things, a list's
  name), the tree view's Open all beside it, and the
  selection bar's "Select all 312" read as part of their line again: no frame or fill at rest, a fill under the pointer and while the
  menu is open. Actions in a row or a card keep the quiet frame (UI kit
  2.24.0).
- **Date and time preferences.** Settings → Preferences, a section of the
  Settings dialog after Account (`/settings/preferences`; the old
  `/preferences` opens it; not an entry of the sidebar, "/" still finds it),
  picks the
  date format (Auto, `24 Oct 2026`, `24.10.2026`, `2026-10-24`), the clock
  (Auto, 24h, 12h), the first day of the week (Auto, Mon, Sun, Sat; the date
  pickers start there) and the time zone (Auto is the browser's). They are
  the account's, kept on the server (`PATCH /api/auth/preferences`,
  `preferences` on `/api/auth/me`, migration `0041_user_preferences`), so
  every browser and the maintenance notices (inbox, push, ntfy) write dates
  the same way: "Overdue since 14.11.2026". A choice made in a browser
  before moves to the account on its next sign-in, once. Things' own dates
  (added, bought, warranty, imports, History) follow them; Auto writes them
  as the browser's language does, where they were always `3 Feb 2026`.
  A day of this year written without its year, as on a Recently added
  badge or an invite's expiry in Settings → Invites, is `20.11` in the
  dotted format, with no dot after the month (UI kit 2.27.1).
- **Settings → Admin** (admins only): every account with when it joined and
  was last seen, drawn as Members (All / Admins / Disabled, a Role column,
  each account's picture; on a phone the role and "joined" under the name),
  each action in the row's ⋮, the ones that cannot be done off with their
  reason; make or remove an admin (another admin's role, not one's
  own; the last one stays), reset a
  password (a one-time link, 24 hours, at `/reset-password`; not one's own,
  which changes under Account → Change password, so an admin cannot lock
  themselves out with a lost link), disable (signed out everywhere, its API
  tokens deleted, no sign-in; not one's own) or enable. The
  registration mode (invite only, open, closed), who may create invites
  (admins only unless an admin chose everyone). A new invite lasts
  `INVITE_TTL_DAYS` days, set in the environment (7 when unset). An install that already had accounts makes its oldest account
  the admin when it migrates (only if none was one).
- **Settings is a dialog over the page** you are on (`/settings/<section>`, a
  link to any screen of it works, Escape or × goes back to the page; on a
  phone a sheet with the sections as a list): Account (profile, password),
  Workspaces, API tokens (each says the workspace it acts in) and Invites
  (codes to create an account here). The old `/settings` address opens it.
  With a mouse, its menu's scrollbar shows while the pointer is over the
  menu and goes when it leaves, also after a click on a section (UI kit
  2.49.2).
- **Workspaces.** The account menu switches between them and has "Manage
  workspaces" (layers), its words in line with Settings; Sign out stands
  apart under a line of its own. Settings → Workspaces has "New workspace" (a
  name, then the app starts over in it). A workspace's screen shows its
  name, default currency and warranty windows, what is in it (with Import for owners and Export), its members and
  their roles, and for its owners the pending invites. Owners rename it,
  change roles, remove members, invite (a link for someone with an account
  here, as editor or viewer, valid 1 to 30 days, shown once; they open it
  signed in, `/join/<code>`), revoke a pending invite once they confirm, and
  delete it, after typing its name; a delete
  takes its things, places, classes, photos and documents, and is refused
  while an import into it runs. Any member leaves it, except its last owner;
  the question says the API tokens that act in it stop working. A personal
  workspace cannot be deleted, and its owner can neither leave it nor be
  removed or demoted. A new account's own workspace is named after it
  ("jordan's home", short enough for the workspace switcher; backend kit
  2.28); one made before keeps its name, "jordan's workspace" included.
- **API tokens** are created without the account's password (an account
  that signs in through OIDC has none), for the workspace picked in the
  dialog (the open one preselected; any workspace the account is in, a
  viewer's token acting as a viewer). The list has the account's tokens of
  every workspace, its Workspace column naming each one's ("a workspace you
  left" for one it is no longer in). The new token is shown once, with
  Copy and the warning to keep it, and no quick start (`GET
  /api/tokens/whoami` answers a token alone, see API). The list's Expires column says how far off
  each expiry is ("in 5 days", a warning within a week; "expired"; "never"),
  a chip by the name on a phone. A token's details say when it expires and
  when it was last used as the date and time (no zone: dates are in the
  reader's one zone) and how far it is: "expires … (in 29 days)", "last used
  … (2 hours ago)"; an expired one "expired … (10 days ago)" (UI kit 2.26.0).

### Running it yourself

- **A public demo**: `THING_DEMO=1` (off by default) opens the instance to
  anyone through one shared account, with a "Try the demo" button on the
  sign-in page and a banner on every page saying when the data is next reset
  (`THING_DEMO_RESET_MINUTES`, 60). Uploads, changes to the account, invites
  and members, API tokens, deleting a workspace and the instance's
  administration are refused with 403 `demo.disabled`; notifications reach
  the bell only. `GET /api/demo` says whether it is on (README "Demo
  instance").
- **The demo's data**: `python -m scripts.demo_reset` wipes a demo and loads
  its seed, a house of 428 Zigbee devices (device data from
  zigbee-herdsman-converters, MIT) with classes, places, tags, maintenance,
  lists and label templates, the same on every run. It refuses unless
  `THING_DEMO=1` and on a database with any account besides the demo's.
  Schedule it hourly with cron or a systemd timer (README "Demo instance").
- **The demo's device pictures**: `python -m scripts.demo_photos`, run once on
  the demo's host, fetches each seeded model's picture from zigbee2mqtt.io
  (GPL-3.0, credited with a link in the demo's banner) into
  `THING_DEMO_PHOTOS_DIR`, politely, stopping at the first error. Each reset
  then adds the cached pictures to the devices without asking the network
  again, counts them (`photos`), and removes the previous reset's files.
- **Single sign-on** with an OpenID Connect provider such as Authentik, off
  until `OIDC_ISSUER` and `OIDC_CLIENT_ID` are set (README "Single sign-on").
  It is configured only from the environment, and the admin page shows it
  read-only with a Test button. ID tokens must be signed with an asymmetric
  key, so pick a signing key in Authentik. Migration `0034` adds the
  `oidc_identities` table and nothing else.
  Signing out of a single sign-on session signs out at the provider too
  (`OIDC_LOGOUT_AT_PROVIDER`, on); the provider can end sessions itself
  (back-channel logout, `POST /api/auth/oidc/sso/backchannel-logout`;
  migration `0059` adds `browser_sessions.oidc_sid`); `OIDC_SYNC_EMAIL`
  copies the verified e-mail; `OIDC_ADMIN_GROUPS` / `OIDC_ALLOWED_GROUPS`
  manage the admin role and who may sign in from the provider's groups
  (README "Single sign-on").
- **PostgreSQL 16 or newer**, an empty database owned by its own role, with a
  UTF-8 locale (`en_US.utf8`, the `postgres` image's default). The app
  refuses to migrate or start on a database created with the `C` or `POSIX`
  locale and says why (search there would miss «Кабель» for «кабель»);
  README says how to move such a database.
- **Files** live in `thing-files/` next to the compose file (bind-mounted;
  back it up with the database). Photos and documents are judged by their
  bytes; a file over 25 MiB answers 413, an upload when the disk is below its
  free-space reserve answers 507 before anything is written. Downloads are
  streamed from disk. `python -m scripts.files_reconcile` checks the files
  against the database (README «Checking the files against the database»):
  files no row names, rows whose file is missing, stale leftovers; `--delete`
  removes only old orphans. A file whose database commit lost its answer is
  kept for that check rather than removed. A split's or a duplicate's copy
  of a photo or document is a file of its own (its bytes, never a hard link,
  which the API's start refuses; README «Storage» for a store an earlier build
  left with links).
- **A Thinginator export** is untrusted like any other: same limits, every
  value clamped, photos decoded again, a newer format refused
  (`import.unsupported_version`).
- **Exports** are for owners and editors, 6 a minute per client
  (`THING_EXPORT_RATE_PER_MINUTE`), one read at a time (`export.busy`), and
  held to what one import may read (413 `export.too_large`).
- **Homebox exports** may be up to 1 GiB (streamed to disk, same reserve).
  An import stores at most what its archive may unpack to
  (`THING_IMPORT_MAX_UNCOMPRESSED_BYTES`, thumbnails included; a file beyond
  it is skipped with a warning), and an archive with too many entries is
  refused before it is read.
- **Under load** the server answers 503 with `Retry-After` instead of
  growing memory: at most four upload bodies are processed at once (an upload
  that waits 20 s for its turn answers `file.uploads_busy`), and an import
  upload waits at most 30 s for another export's preview or run
  (`import.busy`).
- **`BOOTSTRAP_CODE`** is needed only while the database has no account: the
  app refuses to start without it then, and ignores it (one warning) once
  someone has registered. It is never logged.
- **Migrations** run at start (`AUTO_MIGRATE=1`, the default) or as a separate
  step; see README "Managed releases". Two of them touch existing rows: one
  makes stored one-line values (names, tags, class and field names, units) one
  line, numbering a name that would then repeat (" (2)"), and one gives a
  priced Thing with no currency its workspace's default before the database
  starts to refuse such rows (a negative price, a price without a currency, a
  currency that is not three upper-case characters).
- **Text rules:** names and other one-line fields refuse line breaks, tabs and
  control characters (422 naming the field); notes and a class's description
  keep their lines; a NUL in any text field of a request body answers 422.
  So does one in a search or tag of a query string (`q`, `tag`) or in a
  workspace's default search.
- **Image retention** (ci-kit 2a51bbb1): the deploy removes this app's expired
  images from the deploy host. It never removed one before: Docker refuses
  to remove by ID an image with several references, and the refusal was
  ignored. It keeps the five most recently tagged images, counting among
  them the current, last-ready and previous images and any image a container
  uses, which stay whatever their age; the first deploy clears the backlog.

- **Dependencies** (2026-11-12, before the move to Python 3.15 and Node 26):
  pydantic 2.14.3, greenlet 3.5.6, uvloop 0.23.0, httptools 0.9.0,
  FastAPI 0.162.2, SQLAlchemy 2.1.8, inator-backend-kit 1.9.0; in the
  browser vue-router 5, pinia 4 and @inator/ui-kit 1.52.0 (ci-kit
  40039053, tooling catalog revision 12: Vitest 5.1.0). Nothing an
  operator sets changes.

- **Runtime** (2026-11-13): the image runs Python 3.15.2 (shared runtime
  train r12, ci-kit 0bcbd681) and its frontend is built with Node 26.13.1;
  @inator/ui-kit 1.52.1, whose logo sets the "3000" as the root's does.
  CVE-2026-119170 (Python 3.14.10 only) does not affect 3.15.2: the image
  scan needs no exception for it, and the FIPS caveat of the 3.14.10 image
  is gone. The image no longer carries PyYAML, watchfiles and websockets:
  the app depends on uvicorn with the two parts of its `standard` extra it
  uses, uvloop and httptools (PyYAML has no wheel for 3.15 and was built
  from source). Nothing an operator sets changes.

- **Runtime** (2026-11-22): shared runtime train r13 (ci-kit 1.2.0), the
  same Python 3.15.2 image with glibc 2.41-12+deb13u5, which fixes
  CVE-2026-19499 and CVE-2026-5435 in `libc6`. Nothing an operator sets
  changes.

### API

All routes are under `/api`, documented in `docs/openapi.json`; API tokens go
in `X-API-Token` and reach one workspace. `GET /tokens/whoami` answers a
token alone with its account (`username`), `via`, `token_name`,
`token_expires_at` and `workspace_id`; `POST /tokens` takes no
`currentPassword` (one sent is ignored), and takes `workspaceId`: the
workspace the token acts in, which the account must be a member of (404
`workspace_not_found` otherwise, as for one that does not exist); without it,
the request's workspace. `GET /tokens` lists, and `DELETE /tokens/{id}`
revokes, the account's tokens of every workspace it is in, each with its
`workspace_id`, without `X-Workspace-ID`.

- Tags: `GET /things/tags` lists the tags at least one Thing carries and
  every tag above one, each with `parent_id`, `icon` and `color` (`null`
  when it has none; `things_count` counts the tag's own Things).
  `POST /things/tags` (`name`, optional `parent_id`, `icon`, `color`) is the
  tag of that name, made when there is none; `PATCH /things/tags/{id}` sets
  `parent_id`, `icon` (a name of the kit's icon set or one emoji) and `color`
  (`red`, `orange`, `yellow`, `green`, `teal`, `blue`, `purple`, `pink`,
  `grey`), `null` clearing one. Refused: `tag.cycle` and `tag.too_deep`
  (409), `tag.not_found` and `tag.parent_not_found` (404).

- Maintenance digest: `PUT /account/maintenance-digest` takes `enabled` and
  `send_at` only; a body that still sends `time_zone` is refused (422).
  `GET` (and the `PUT`'s answer) still carries `time_zone`, now read-only:
  the account's Preferences zone (`PATCH /auth/preferences`), the zone the
  notices come on. Migration `0047_digest_zone_preferences` drops the
  digest's own zone without carrying it over: an account that had set one
  there sets it in Preferences.
  The time of the day's notices is also in `GET`/`PUT /notifications/preferences`
  as `daily: {send_at, time_zone}` (backend-kit 2.27 daily notices; Settings →
  Notifications uses it); both routes read and write the same row. Its zone
  falls back, after Preferences, to the zone saved with the quiet hours where
  a window is set, then Kyiv. Quiet hours are held on the Preferences zone
  too, the zone saved with them being the fallback.

- Search: `GET /search?q=&limit=&providers=` answers the "/" dialog with one
  group each for things, places, lists and classes, then `gone` (backend kit
  `inator_backend_kit.search`). Things and places take the Things query
  language, laid over the workspace's default search as the Things page lays
  it; `gone` (gone Things the default leaves out) answers only while `q`
  names no status and the default leaves gone ones out. `more_url` opens the
  Things page with `default=1`. A query the language can't read is searched
  as plain text. 120 requests a minute per member. A search whose caller
  hung up (a keystroke's aborted request) stops at once and answers 409
  `search_cancelled`; with `client=<id>` (the "/" dialog sends its own) a
  newer search from the same box cancels the older one still running.
  Typing waits 250 ms after the last key before it asks.
- Notifications: `GET /notifications` rows carry `withdrawn_at` (null while
  the notification stands; migration `0051_notification_withdrawn`, one
  nullable column, nothing rewritten).
- Things: `GET`/`POST /things` (search `q`, `parent_id`, `within`, `status`
  (repeat it for several: `status=owned&status=wanted`),
  `tag`, `class_id`, cursor pages: a cursor goes on when only the query's
  `layout:` terms change, and is 400 for a query that finds other Things or
  orders them otherwise; `sort=name|added|price|warranty` with
  `direction=asc|desc`, where `price` compares price times quantity as a number
  in any currency, `warranty` the warranty's end (ascending: ending soonest
  first), and Things without a price or a warranty come last either way),
  `GET`/`PATCH`/`DELETE /things/{id}`
  (`children=move_to_parent|delete_subtree` on delete; an edited `cursor`
  is 400, a Thing deleted while it is added to a static list 404), `POST
  /things/{id}/move`, `POST /things/{id}/duplicate`, `GET /things/{id}/events`, `GET /things/tags`, label
  numbers (`GET /things/by-asset/{asset}`, `GET /things/asset-ids/next`).
  A Thing and a place carry `contents_value`, what the Things inside cost.
  Every Thing summary and `/places/tree` node carries `inside_count`, the
  Things directly inside that are not gone; `children_count` still counts
  them all (what a delete or a move acts on).
- Public list links: `GET`/`PUT`/`DELETE /lists/{id}/share` and `POST
  /lists/{id}/share/regenerate` (owners and editors; `{path, created_at,
  last_viewed_at}`; a list without one is 404 `list.not_shared`); `shared` on
  every list. `GET /public/lists/{token}` (no credentials: `{name, kind,
  view, show_price, truncated, things: [{name, status, note, price,
  photo_url}]}`) and its covers, `GET /public/lists/{token}/photos/{id}`;
  at most `THING_PUBLIC_LIST_RATE_PER_MINUTE` (60) list reads and, apart,
  `THING_PUBLIC_LIST_PHOTO_RATE_PER_MINUTE` (1200) covers per client (429), `no-store`,
  `X-Robots-Tag: noindex`, `Referrer-Policy: no-referrer`; anything a link
  does not open is 404 `list_share.not_found`.
- Reservations: `GET /public/lists/{token}` adds `reservations`,
  `visitor_scope` and, per Thing, `ref` (per link), `reservable`, `wanted`,
  `reserved` and `mine` (with `X-Visitor-Key`). `PUT
  /public/lists/{token}/reservations/{ref}` (`{count, name?}`; 409
  `reservation.full`, `reservation.not_reservable`, `reservation.limit`
  past `THING_PUBLIC_RESERVE_MAX_PER_VISITOR` (10) Things a key holds on a
  list), `DELETE` the same (204, idempotent) and `POST
  /public/lists/{token}/restore` (a recovery code's page, or 404
  `reservation.code_unknown`) share `THING_PUBLIC_RESERVE_RATE_PER_MINUTE`
  (10) per client. Codes that match nothing, read or restored, count per
  client and list: past `THING_PUBLIC_RESERVE_FAILED_CODES_PER_MINUTE` (10)
  that client's codes on the list are refused for a minute (429
  `reservation.codes_locked`, and its reads show no `mine`). Restores from
  all clients together also count toward a list-wide backstop,
  `THING_PUBLIC_RESERVE_FAILED_CODES_PER_LIST_PER_MINUTE` (100), which
  refuses restores only. Members:
  `GET /lists/{id}/reservations` (`{reservations, total, items}`, `items`
  null unless `shown`); owners and editors `DELETE
  /lists/{id}/reservations/{reservation_id}` and `DELETE
  /lists/{id}/reservations`.
- Bulk: `POST /things:bulk` (`{action: move, ids, parent_id}`, `{action:
  status, ids, status}`, `{action: delete, ids, children}`, `{action: class,
  ids, class_id}`: a class the workspace does not have fails the whole
  request, 404 `class.not_found`) and `POST
  /lists/{id}/items:bulk` (`{thing_ids, note}`), up to 200 Things each named
  once. Each Thing goes as its single route takes it, in its own
  transaction, and answers in `results` (in the order named) as `done`,
  `unchanged` (already in the list) or `failed` with that route's `code` and
  `message`; one that fails changes nothing of the others. A list that is
  not there or not static, or a move's parent the workspace does not have
  (404 `thing.parent_not_found`), fails the whole request.
- Bulk by search: `POST /things:bulk-search` (`{action, search,
  exclude_ids, count}` with the action's own `parent_id`, `status`,
  `class_id` or `children`; `search` as `GET /things` takes it: `q`,
  `parent_id`, `top_level`, `within`, `is_place`, `status`, `tag`,
  `class_id`, `slotted`). Every Thing the search finds but `exclude_ids`
  (up to 1000), in one transaction under the workspace's tree lock: the
  search is found again as it is applied, another `count` than found now
  changes nothing (409 `thing.bulk_count_changed`, `params.count` the count
  now), a Thing refused fails it whole with that Thing's code and its name
  before the message, files of the Things deleted leave the disk after the
  commit. A Thing left out inside one deleted with all it holds
  (`delete_subtree`) refuses it whole (409 `thing.bulk_left_out_inside`);
  with `move_to_parent` it moves up and stays. A delete without `children`
  is refused (409 `thing.has_children`) when a Thing found holds anything;
  with `move_to_parent`, what a deleted Thing held moves up to its nearest
  holder that stays. `status` takes `inside` as the by-ids bulk does: what
  they hold, at any depth, takes the status too, each naming the nearest
  Thing found that holds it, a Thing let go staying as it is with what it
  holds; `POST /things:inside` counts it with `{search, exclude_ids,
  status}` instead of `ids`. Each Thing changed gets the History
  entry the single route writes. The set changes as one, a few statements whatever its size:
  the tree lock is held under half a second at 5000. At most 5000 (400
  `thing.bulk_too_many`). Answers `{count, done, unchanged}`.
- Edit N things: `POST /things:bulk-edit` with `ids` (up to 5000, in the
  page's order) or `search`, `exclude_ids` and `count` as bulk-search takes
  them, and an `edit`: `name` (a template, `{n}` its place in the
  selection, `{name}`, `{asset}` its label; `{{` for a brace), `status`,
  `set` and `clear` of the Thing's own fields (clearing the price clears
  its currency; the quantity goes back to 1), `add_tags` / `remove_tags`
  in any case, `field_values` of text, number and url class fields
  (`null` empties one). What the edit does not name stays as each Thing
  has it. `dry_run: true` writes nothing and takes no lock: it answers
  `summary` (each field's one value or `mixed`, the tags with how many
  carry each, the classes every Thing carries with their fields), `rows`
  (was → will be per Thing that changes, the first 100) and `conflicts`
  (a Thing the edit cannot be applied to: a name template too long or
  empty, more than 32 tags, a class field it does not carry). Applied: one
  transaction under the tree lock, a few statements whatever the count;
  a conflict fails it whole (409, or 422 `thing.field_not_applicable`)
  and nothing changes. Each Thing changed gets the History entries its
  single `PATCH` writes (`updated`, `status_changed`, `fields_changed`, a
  hidden block shown again with `builtin_added`), and followers of a
  changed value follow. The answer's `edit_id` undoes it:
  `POST /things:bulk-edit/{edit_id}/undo` puts every Thing back as it was,
  in one transaction with its History, once (409
  `thing.bulk_edit_undone`); one changed again since refuses it whole (409
  `thing.bulk_edit_changed`, naming it), one deleted since stays deleted
  (`gone`). Migration `0045_thing_bulk_edits` adds the table that keeps
  each edit for its undo.
- Purchases: `GET|POST /things/{id}/purchases`, `PATCH|DELETE
  /things/{id}/purchases/{purchase_id}`. A purchase sends `total` or
  `unit_price`, never both (422); `add_to_stock` adds its `quantity` to the
  Thing's (default: every purchase but the first; 409 `purchase.stock_full`
  past a million); `receipt_file_id` names one of the Thing's documents (400
  `purchase.receipt_not_found` otherwise); a quantity is 1 or more (422).
  The Thing's `purchased_at`, `price` (of one), `currency`, `vendor` and
  `link` read as the purchase it shows: its latest, as the purchase
  endpoints leave it. Writing them (`PATCH /things/{id}`, bulk edit and its
  undo, import) changes that same purchase whatever its day becomes;
  clearing them all removes it, the others stay (the Thing shows none until
  they are written again: a new purchase of one). A bulk edit that removed a
  purchase that way keeps it: its undo puts the same purchases back. Its undo
  is refused (409 `thing.bulk_edit_changed`) for a Thing whose purchases are
  no longer the ones it left (one bought, changed or removed since): undoing
  an edit that showed the Purchase block hides it again, and that would take
  them with it (an edit kept before this release, whose undo hides the block,
  is refused for a Thing with any purchase). A total holds the largest
  price of one times the largest quantity. Migration `0063_thing_purchases`
  makes each Thing's recorded purchase its first purchase row (quantity: the
  Thing's; no total where that product is past the bound).
- Classes and slots: `/classes`, `/classes/builtin`, `/things/{id}/classes`,
  `/things/{id}/fields`, `/things/{id}/slot`, `/things/{id}/slots/{field_id}`
  (with `/candidates`), `/things/{id}/builtin/{details|purchase}`. `PUT
  /classes/{id}` and `PUT /classes/builtin/{block}` replace the whole class
  and take the `updated_at` the class was read with (`ClassOut`,
  `BuiltinClassOut`; a built-in class the workspace never changed has
  `null`): 409 `class.stale` when it changed since, and nothing is saved.
  A built-in class's `order` lists its fields in the workspace's order
  (built-in ones by column, custom ones by id; `PUT` takes custom ones by
  their index in `fields`, 422 `class.builtin_order_invalid` unless it names
  each once; left out, the order stays), its fields say their search
  `query_key` and `aliases`, and a Thing carries `builtin_order`
  (migration `0039_builtin_field_order`). A value field's `default` (422
  `class.field_default_invalid` unless the field takes it; `fill_empty`
  writes it into the Things left empty), `follows` (`{field_id}` or
  `{column}`: of the field's type, following nothing itself, else 422
  `class.field_source_invalid`) and `copy_values_from` (a field of the same
  class, else that 422 with `a field of another class`; it fills only the
  Things that leave the field empty);
  `PUT /workspaces/{id}/default-classes` (`{class_ids}`, owners and
  editors; 422 `settings.default_class_not_found`), read as
  `default_classes` in `/settings` and the workspace, used by `POST
  /things` when it names no `class_ids` (migration
  `0040_field_defaults_follow`).
  `GET /classes/export` (`class_id` repeated, `builtin_order`) answers a
  classes file (`kind: classes`, `version: 1`, or 2 when `builtin` carries
  `fields`; `classes`, `builtin`);
  `POST /classes/import/preview` (`{file}`) says what an import would do
  (`create`, `conflicts`, `builtin`, each block's `fields` with `state`
  `here|new|clash` and a `reason`) and `POST /classes/import` (`{file,
  resolutions, builtin_order, builtin_fields}`, `builtin_fields` by block
  and field key `add|skip`, a new field left out added, Add for a clash 409
  `class.stale`; it answers `added_fields`), `resolutions` by class key: `{choice:
  replace|keep_both|skip, updated_at}` with the conflict's `updated_at` from
  the preview) imports it in one transaction: 422
  `class.file_reference_outside` or `class.file_reference_invalid` for a
  reference the file cannot keep, 409 `class.import_unresolved` for a
  conflict without a choice and `class.stale` for a class changed since the
  preview; another `kind` or `version` is a 422 naming it. A file holds at
  most 500 classes: an export of more is a 422 `class.export_too_many`, an
  import of more a validation 422 at `file.classes`.
- Files: `/things/{id}/photos` (order, cover, thumbnail, original) and
  `/things/{id}/documents`.
- Maintenance: `GET`/`POST /things/{id}/maintenance` (planned first, then
  done and skipped; `spent` per currency; `series`), `PATCH`/`DELETE
  /things/{id}/maintenance/{entry_id}`, `POST …/{entry_id}/done` and
  `…/skip` (`{done|skipped, next}`), `PATCH`/`DELETE
  /things/{id}/maintenance-series/{series_id}`. A `done_on` sent by `PATCH`
  completes a series' entry as `…/done` does; un-doing one while its next
  is open answers 409 `maintenance.series_open_exists`.
- Maintenance rules: `GET`/`POST /maintenance/rules`, `GET`/`PATCH`/`DELETE
  /maintenance/rules/{id}` (with `muted`, `matching`, `overdue`, `snoozed`,
  `ignored`, `due_key`, `due_name` and `problem` when its search no longer
  reads; `muted` is optional on `POST` and `PATCH`),
  `GET /maintenance/rules/{id}/things?show=matching|snoozed|ignored` (each
  Thing's `due_on` and `act_on`, the first day the search finds it when its
  bound counts from today, the latest such day of the terms the whole search
  needs on that date; null for a written bound or a date only under an `OR`) and
  `PUT /maintenance/rules/{id}/things/{thing_id}` (`snoozed_until`,
  `ignored`; neither sets it back). A search that does not read answers 422
  `thing.query_invalid`; the 51st rule 409 `maintenance.rule_limit_reached`.
  `GET /maintenance/summary` adds `rule_things`: the Things the unmuted rules
  find, each once, not counting one with an overdue entry.
- Exports: `/export`, `/things/{id}/export` (`?contents=false`: alone).
- Accounts: `/auth/register`, `/auth/login`, `/auth/refresh`, `/auth/me`
  (with `is_admin`), `/auth/password`, `/auth/logout`, `/auth/revoke-all`,
  `GET /auth/sessions` (the account's live browser sessions),
  `DELETE /auth/sessions/{id}` (404 `session_not_found` for one that is not
  the caller's) and `POST /auth/sessions/revoke-others`;
  public `GET /auth/registration` (`{mode: invite|open|closed|bootstrap,
  invite_code_prefix}`) and `POST /auth/password-reset {code, new_password}`.
- Admin (admins only, else 403 `admin_required`): `GET /admin/users`,
  `POST /admin/users/{id}/disable|enable|password-reset` (one's own reset
  code: 409 `own_password_reset`), `PATCH
  /admin/users/{id} {is_admin}`, `GET`/`PATCH /admin/settings`. Invites:
  `GET /invites` lists `code: null` with `id` and `hint` (the last four
  characters); `POST /invites {note}` answers the code once; `DELETE
  /invites/by-id/{id}`; `GET /invites/settings` (`can_create`). A disabled account's sign-in answers 403
  `account_disabled`.
- Workspaces (signed-in sessions only; an API token gets 401): `POST
  /workspaces`; `GET`/`PATCH`/`DELETE /workspaces/{id}` (the detail with
  `contents`, `members`, the owners' `invites`, `leave_blocked`,
  `delete_blocked`; `PATCH` `name`, `default_currency`; `DELETE` with
  `confirm_name`); `PATCH`/`DELETE /workspaces/{id}/members/{user_id}` (a role;
  your own id leaves); `POST /workspaces/{id}/invites`, `DELETE
  /workspaces/{id}/invites/{invite_id}`; `GET /workspace-invites/{code}` and
  `POST /workspace-invites/{code}/accept`. A workspace you are not a member of
  is 404.
- `/imports/thinginator` next to `/imports/homebox`; `destination_id` on
  `/imports/{id}/start`, and `choices` (`{classes, fields}`, each by the
  export's id: `add|skip|extras`; left out, all added) on a Thinginator
  export's start, kept for a run that carries on (another choice once it
  started is 409); its preview's `additions` (`kind`, `ref`, `class_name`,
  `field_name`, `builtin`, `can_add`, `why`, `values`, `things`, `fields`,
  `accepts`), `extras_name` and `extras_fields_max`.
- `/dashboard?today=YYYY-MM-DD`: the caller's calendar day for overdue and
  days-left (without it, the server's UTC day).
- `GET /things/shop-suggestion?domain=aliexpress.com`: the Shop the
  workspace's Things with a Link on that site (or a subdomain) name most often,
  in any case, on a tie the one added last; `null` when none does.
- Dashboard pages: `GET`/`POST /dashboards` (`scope`: `shared` or
  `personal`), `PATCH`/`DELETE /dashboards/{id}` (422
  `dashboard.last_shared` for the last shared page), `PUT /dashboards/order`
  (409 `dashboard.order_stale`) and `PUT /dashboards/last`. Their cards:
  `GET /dashboards/{id}/cards` (in order, each with its `result` computed on
  the server, and `can_edit`); `POST /dashboards/{id}/cards`, `…/groups` and
  `…/charts`; `PATCH`/`DELETE /dashboard-cards/{id}`, `PUT /dashboard-cards/{id}/group` and `…/chart`
  (a group's or a chart's search and figures are saved whole there; `PATCH`
  sending them for one is 422 `dashboard.card_shape`),
  `icon` on a card (create, `PATCH` with `null` to reset, the group's and
  the chart's `PUT`; a name of the app's icon set shape, `^[a-z][A-Za-z0-9]*$`,
  or one emoji, at most 32 UTF-16 units, else 422 at `icon`),
  `POST /dashboard-cards/{id}/duplicate` (beside the card, or with
  `dashboard_id` onto a page the member may change, of any page they see);
  `POST /dashboard-cards/preview`,
  `/dashboard-groups/preview` and `/dashboard-charts/preview`;
  `PUT /dashboards/{id}/layout` (every card once with its `column`, `span`
  and `hidden`; 409 `dashboard.layout_stale` when the cards changed
  meanwhile). `GET /dashboards/{id}/cards` and `POST /dashboard-cards/preview`
  take `?today=` as `/dashboard` does (a `due` card's overdue count), and so
  do the writes that answer with cards: adding a card, `PATCH` and duplicate
  of a card, and the layout. A card's
  `kind` is `query`, `group` or `chart`. A page as JSON (no built-in
  cards, no `version`; [`docs/dashboard-json.md`](docs/dashboard-json.md)): `GET /dashboards/{id}/definition`,
  `PUT /dashboards/{id}/definition` (`{read_digest, definition}`, where
  `read_digest` is the `Definition-Digest` header of the `GET`; 409
  `dashboard.definition_stale` when the page is no longer what was read, 422
  with every problem's `loc` and nothing saved) and `POST /dashboards/import`
  (`{scope, definition}`, a new page). All pages as one JSON:
  `GET /dashboards/definition` (every page the member sees, each with its
  `id` and `scope`; `?editable=true` only those they may change),
  `PUT /dashboards/definition` (`{read_digest, definition, delete}`, the
  digest from `GET ?editable=true`'s `Definition-Digest`: the pages
  written at once, a page without `id` added, the pages read and left out
  deleted when `delete` names exactly those; a body as long as the pages
  can be at every limit, `Definition-Max-Bytes`; 409 as above, 422 `loc`s under
  `definition, pages, i`) and `POST /dashboards/import-pages`
  (`{definition, pages: [{index, mode: add|replace|skip, scope?}]}`: each
  page of the file planned once, not all skipped, in one transaction; a
  plan that does not hold is a 422 at `pages, i`; a skipped page's searches
  are not checked, its shape is; the dialog sends only the pages it imports). Owners and editors write shared pages,
  a member their own; viewers read. The first card API
  (`/dashboard/cards`, `/dashboard/layout`) is gone: `0030_dashboards_v2`
  moves its cards onto Home.
- Amounts sent as strings (`total`, `cost`, prices) are still checked as
  decimals, but `docs/openapi.json` no longer gives them a `pattern`:
  pydantic 2.14 stopped writing one.
- `/places`, `/places/tree`, `/dashboard`, `/settings`, `/imports`,
  `/tokens`, `/invites`, `/workspaces`, `/health`, `/version` (and `/ready`,
  the readiness probe, outside the schema).

### Security

- `Permissions-Policy` allows the camera to the app's own origin
  (`camera=(self)`) for Scan; it stays off for anything else, and the
  microphone, location, screen capture, payment and USB stay off.
- Pillow 13.0.0 (fixes for 9 advisories against 12.3.0) and certifi
  2026.10.19 (drops the emSign intermediates with compromised keys,
  GHSA-6q48-6c7w-9gw2); the image runs Python 3.15.2 (past
  CVE-2026-115557: older CPython `ssl` trusts the compromised eMudhra
  intermediates) and is built with uv 0.13.7 (past GHSA-hq85-5cpj-mr62) and
  Node 26.13.1 (2026-11-10 security release).
- Photos are decoded with backend-kit's guards (size and pixel limits);
  thumbnails carry no metadata. File downloads need the API's credentials.
