# Maintenance and rules

Maintenance is what needs doing to a Thing, once or on a schedule: a filter
change, a battery swap, a service. Rules watch a search instead, such as the
SIM cards that expire within two months, and tell you when a Thing starts to
match.

![The Maintenance page](/screenshots/desktop-maintenance.webp){.shot}

## Entries on a Thing

A Thing's page has a **Maintenance** card. An entry is planned (with an
optional day: "due in 5 days", "overdue 3 days") or done, with a cost in any
currency and notes. **Mark done** completes a planned entry on today's date
(which you can change) and asks for the cost and notes. The card's header
adds up what the done entries cost, one amount per currency; maintenance is
not counted in a Thing's price or in "What it cost". What was done also
stands in the Thing's History.

**Repeat** makes an entry recur every N days, weeks, months or years,
counted from the day it was done or on its own calendar (Jan 31 monthly is
Feb 28, then Mar 31). A repeating entry keeps one open entry at a time:
Mark done or **Skip** closes it and plans the next. Its ⋮ menu has Skip,
Postpone (this one's day only), Edit repeat and Stop repeating (which keeps
the done and skipped ones).

Limits: 500 entries and 50 repeating series per Thing.

## The Maintenance page

**Maintenance** in the menu (its badge counts what needs action) has three
views:

- **Upcoming:** the open entries of owned Things, overdue first; filter to
  overdue, the next 7, 30 or 90 days or all, by place, tag or repeating, and
  search by Thing or entry. Each row opens its Thing and has a quick Done.
- **History:** done and skipped entries with what they cost.
- **Rules:** see below.

![Rules and what they find](/screenshots/desktop-rules.webp){.shot}

The dashboard's "Maintenance due" card lists the same entries with a Done on
each row.

## Rules

A rule is a name and a search in the [query language](../reference/query-language.md):
"SIM cards" with `class:SIM sim.expiry<+60d`, or "Low on coffee" with
`class:consumable quantity<consumable.keep`. **Maintenance → Rules** lists
every Thing each rule finds right now: a Thing that starts to match is there
at once, and one that stops matching (its date edited) is gone.

- **Lead time.** A bound counted from today is a lead time: under
  `sim.expiry<+80d` a SIM card is to be acted on from the first day the
  search finds it, 79 days before it expires. Its row says "today" or
  "7 days late", with "in 72 days" or "expired 3 days ago" beside the date.
- **Low stock.** A search that compares no date, such as a quantity below
  its own minimum (`quantity<consumable.keep`), makes each Thing it finds due
  today.
- **Snooze or ignore.** A Thing can be snoozed for 7, 30 or 90 days, or
  ignored under one rule; Undo, Stop snoozing and Stop ignoring bring it
  back.
- **Mute.** A muted rule still lists what it finds but tells no one: no
  notification, nothing in the digest or the menu's badge.
- **Start from a search.** "Create maintenance rule…" in the Things page's
  search menu starts a rule from the current search; the rule's dialog shows
  what it finds as you type.

The menu's Maintenance badge counts the overdue entries plus the Things the
unmuted rules find, each Thing once. A workspace holds up to 50 rules; they
travel in the workspace's export.

## Notifications

What is due, overdue or newly found by a rule reaches the bell, Web Push,
ntfy and a daily digest, as each account chooses. See
[Notifications](./notifications.md).
