# Lists, public links and reservations

A list is a named set of Things that the whole workspace shares. It is either
a saved search that stays up to date, or Things you pick by hand: a wishlist,
a packing list, "what's in the server rack". You can share any list with a
public link, and a wishlist can let friends reserve what they'll buy.

**Lists** in the menu (`/lists`) shows them all, grouped into **Picked by
hand** and **Saved searches**. Owners and editors make, change and delete
lists; viewers can open and use them.

![The Lists page](/screenshots/desktop-lists.webp){.shot}

## Save a search as a list

A saved search (a dynamic list) finds its Things anew each time it opens. It
keeps the search and its filters, the view (tree, cards or table), the
table's columns and pins, and the sort.

1. On the **Things** page, type the search and set up the view the way you
   want it.
2. Open the switcher beside the result count and choose **Save as list…**.
3. Give the list a name.

To change it later, open the list from the same switcher, adjust the search,
view or columns, and choose **Update** (the menu item names the list).

## Make a hand-picked list

A hand-picked list (a static list) holds the Things you put in it, each once,
with a short note and in an order of its own.

1. On the **Lists** page, press **New list** and name it.
2. Add Things in any of these ways:
   - from the list's own page;
   - with **Add to list…** on a Thing's page;
   - by selecting Things on the **Things** page and using the selection bar.
3. Drag Things to set their order, and add a note to each if you like.

A list shows its Things as rows, cards or a table with a **Note** column.
Deleting a Thing takes it out of every list.

The **Sort** menu puts it in its **Own order** (the one you dragged) or in
any of the Things page's sorts: Name, Recently added, Recently changed (the
last edited first), Bought, Price and Warranty ends; a table header sorts by
its column. An owner's or editor's choice is kept with the list for
everyone; a viewer's lasts while they look.

![A hand-picked list as cards](/screenshots/desktop-list.webp){.shot}

A list can also have a **description**: plain text up to 2000 characters,
kept with its line breaks. Web addresses in it become links, which is handy
for a delivery address or a date.

::: info Limits
A workspace holds up to 100 lists, and a list up to 500 Things.
:::

## Share a list with a link

Anyone with a list's public link can open it without an account.

1. Open the list's **⋮** menu and choose **Share link…**.
2. Press **Create link**, then **Copy link** and send it.

Later, the same dialog lets you copy the link again, make a **New link** (the
old one stops working at once) or **Turn off** sharing. Viewers cannot see the
link.

**What visitors see:**

- the list's name and description;
- for each Thing: its name, status, cover photo, the list's note and, when
  the Thing shows its Purchase & warranty block, its price and its link as
  **Where to buy**.

**What they never see:** where a Thing is, its tags, fields, notes or other
photos, or anything else in your workspace. A saved search's link shows what
it finds now, so it updates by itself.

<div class="phone-shots">

![A public list on a phone](/screenshots/phone-public-list.webp)

</div>

::: tip
Link previews in chat apps (Telegram, Slack) show only the list's name. The
cover photo a visitor opens is a larger copy without metadata, never your
original file.
:::

## Let friends reserve things (wishlists)

A hand-picked list's link can take reservations, so friends and family can
say "I'll get that" without an account and without buying the same gift
twice.

1. Open **Share link…** on the list, and press **Create link** if it has
   none yet.
2. Under **Reservations**, pick one:
   - **Off** (default): visitors only look.
   - **Show me**: you see who reserved what ("Reserved · Anna").
   - **Keep it a surprise**: you see only how many are reserved. Nobody is
     asked for a name, and none is kept. If you switch to **Show me** later,
     you see which Things were reserved meanwhile, but not by whom.

**What visitors do:** on a wanted Thing they press **Reserve**, optionally
type their name (with **Show me**), and choose how many (up to the Thing's quantity, counting
everyone else's reservations). Everyone then sees "2 of 4 reserved".

**Taking a reservation back:** the visitor's browser remembers their
reservations. After the first one it also shows a **recovery code** (ten
characters, also as a link). On another browser, "I reserved something —
enter code" brings their reservations back. Only that browser or that code
can take a reservation back.

**Managing reservations:** members can remove a single reservation, or press
**Clear all** in the share dialog. A Thing leaving Wanted, a lower quantity,
or turning the link off deletes no reservations.

## Good to know

- Exports leave public links and reservations out. An imported list is not
  shared until someone shares it again.
- Public links are signed with the server's `JWT_SECRET`: changing that
  secret ends every public link.
- Every link that opens nothing returns the same "not found" page.

::: details For administrators: limits and privacy
Public links are the only part of the app that answers without an account.
Request rates per client and the reservation limits are set in the
environment; the defaults suit a household. The variables and their defaults
are in [Configuration → Public list links](../install/configuration.md#public-list-links):

- `THING_PUBLIC_LIST_RATE_PER_MINUTE`, `THING_PUBLIC_LIST_PHOTO_RATE_PER_MINUTE`
- `THING_PUBLIC_RESERVE_RATE_PER_MINUTE`, `THING_PUBLIC_RESERVE_MAX_PER_VISITOR`
- `THING_PUBLIC_RESERVE_FAILED_CODES_PER_MINUTE`,
  `THING_PUBLIC_RESERVE_FAILED_CODES_PER_LIST_PER_MINUTE`

The server keeps a keyed hash of each recovery code, never a visitor's IP
address or browser details. Public pages are sent with
`Cache-Control: no-store`, `X-Robots-Tag: noindex` and
`Referrer-Policy: no-referrer`.
:::
