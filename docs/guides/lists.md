# Lists, public links and reservations

A list is a set of Things with a name, for the whole workspace: a saved
search that stays current, or Things picked by hand. Owners and editors make,
change and delete lists; viewers use them. **Lists** in the menu (`/lists`)
shows them all.

![The Lists page](/screenshots/desktop-lists.webp){.shot}

## Saved searches (dynamic lists)

A dynamic list keeps a search, its filters, the view (tree, cards or table),
the table's columns and pins, and the sort, and finds its Things anew each
time it opens. On the Things page, **Save as list…** saves the current
search as one; the switcher beside the result count opens a list, and
**Update** saves a changed search, view or column set into it.

## Hand-picked lists (static lists)

A static list holds Things put in by hand, each once with a short note, in an
order of its own that owners and editors drag. Add Things from the list's
page, with **Add to list…** on a Thing's page, or from the Things page's
selection bar. A list shows its Things as rows, cards or a table with a Note
column. Deleting a Thing takes it out of every list.

![A hand-picked list as cards](/screenshots/desktop-list.webp){.shot}

A list may have a **description**: plain text up to 2000 characters, kept
with its lines, its web addresses shown as links (a delivery address, a
date). Up to 100 lists a workspace and 500 Things a list.

## Public links

An owner or editor can share any list with a link: the list's ⋮ →
**Share link…**. Anyone with `/l/<token>` sees, without an account:

- the list's name and description;
- for each Thing: its name, status, cover photo (a larger, metadata-free
  copy in its dialog, never the original), the list's note, and, while the
  Thing shows its Purchase & warranty block, its price and its Link as
  "Where to buy".

Never where a Thing is, its tags, fields, notes, other photos, or anything
else in the workspace. A saved search's link shows what it finds now. The
link can be copied again, replaced (the old one stops at once) or turned off;
every link that opens nothing is the same 404. Link previews (Telegram,
Slack) see the list's name only. Viewers cannot see the link.

<div class="phone-shots">

![A public list on a phone](/screenshots/phone-public-list.webp)

</div>

The token is derived from `JWT_SECRET`: a new secret ends every link. Links
are not exported, so an imported list is not shared until someone shares it
again.

## Reservations: a wishlist

A static list's link can take reservations, so friends and family can say
"I'll get that" without an account. In **Share link…** pick:

- **Off** (the default);
- **Show me:** members see who reserved what ("Reserved · Anna");
- **Keep it a surprise:** members see only how many are reserved.

On the link, a wanted Thing's dialog has **Reserve** (an optional name and
how many, up to its quantity beside everyone else's), and everyone sees
"2 of 4 reserved". The visitor's browser keeps a key per list. After the first
reservation it shows a **recovery code** (ten characters, also as a link)
that brings the reservations back on another browser ("I reserved something —
enter code"); only that key or code takes a reservation back. The server
keeps a keyed hash of the code, never an IP address or the browser's
details.

Members remove one reservation or **Clear all**. A Thing leaving Wanted, a
lower quantity, or the link turned off delete nothing. Exports leave
reservations out.

## Limits for a public install

Public links are the one part of the app that answers without an account.
Rates per client and the reservation limits are set in the environment; the
defaults suit a household. See
[Configuration](../install/configuration.md#public-list-links):
`THING_PUBLIC_LIST_RATE_PER_MINUTE`, `THING_PUBLIC_LIST_PHOTO_RATE_PER_MINUTE`,
`THING_PUBLIC_RESERVE_RATE_PER_MINUTE`, `THING_PUBLIC_RESERVE_MAX_PER_VISITOR`,
`THING_PUBLIC_RESERVE_FAILED_CODES_PER_MINUTE` and
`THING_PUBLIC_RESERVE_FAILED_CODES_PER_LIST_PER_MINUTE`.

Public pages are sent with `Cache-Control: no-store`,
`X-Robots-Tag: noindex` and `Referrer-Policy: no-referrer`.
