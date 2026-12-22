# Maintenance and rules

Maintenance is what needs doing to a Thing, once or on a schedule: a filter
change, a battery swap, a service. **Rules** watch a search instead, such as
"SIM cards that expire within two months", and tell you when a Thing starts
to match. Both show up on the Maintenance page, the dashboard and in your
[notifications](./notifications.md).

![The Maintenance page](/screenshots/desktop-maintenance.webp){.shot}

## Plan maintenance on a Thing

A Thing's page has a **Maintenance** card. Each entry is either planned or
done.

- A **planned** entry can have a day: "due in 5 days", "overdue 3 days".
- A **done** entry has the day it was done, a cost in any currency, and
  notes.

To complete a planned entry:

1. Press **Mark done**. It takes today's date, which you can change.
2. Add the cost and notes if you like, and save.

What was done also appears in the Thing's history. The card's header adds up
what the done entries cost, one amount per currency.

::: info
Maintenance costs are not added to a Thing's price, or to the dashboard's
**What it cost**.
:::

## Repeating maintenance

Use **Repeat** to make an entry recur every N days, weeks, months or years.
It can count from the day it was last done, or keep to its own calendar
(monthly from Jan 31 gives Feb 28, then Mar 31).

A repeating entry keeps one open entry at a time: **Mark done** or **Skip**
closes it and plans the next one. Its **⋮** menu also has:

- **Skip**: skip this one and plan the next;
- **Postpone**: move only this entry's day;
- **Edit repeat**: change the schedule;
- **Stop repeating**: end the series, keeping the done and skipped entries.

A Thing holds up to 500 entries and 50 repeating series.

## The Maintenance page

**Maintenance** in the menu has a badge that counts what needs action. The
page has three views:

- **Upcoming**: the open entries of owned Things, overdue first. Filter to
  overdue, the next 7, 30 or 90 days, or all; by place, tag or repeating; or
  search by Thing or entry. Each row opens its Thing and has a quick **Done**.
- **History**: done and skipped entries, with what they cost.
- **Rules**: what your rules find (see below).

The dashboard's **Maintenance due** card lists the same entries, with a
**Done** on each row.

![Rules and what they find](/screenshots/desktop-rules.webp){.shot}

## Rules

A rule is a name and a search in the [query language](../reference/query-language.md).
For example:

| Rule | Search |
| --- | --- |
| SIM cards | `class:SIM sim.expiry<+60d` |
| Low on coffee | `class:consumable quantity<consumable.keep` |

**Maintenance → Rules** lists every Thing each rule finds right now. A Thing
that starts to match appears at once, and one that stops matching (say, its
date was edited) disappears.

### Create a rule

1. On the **Things** page, type the search you want to watch.
2. In the search menu, choose **Create maintenance rule…**.
3. Name the rule. The dialog shows what it finds as you type.

A workspace holds up to 50 rules, and they are included in the workspace's
export.

### When a Thing is due

- **Dates with a lead time.** A date compared with today sets a lead time.
  Under `sim.expiry<+80d`, a SIM card is due from the first day the search
  finds it, 79 days before it expires. Its row says "today" or "7 days late",
  with "in 72 days" or "expired 3 days ago" beside the date.
- **No date.** A search that compares no date, such as a quantity below its
  own minimum (`quantity<consumable.keep`), makes each Thing it finds due
  today.

### Snooze, ignore or mute

- **Snooze** a Thing for 7, 30 or 90 days, or **ignore** it under one rule.
  **Undo**, **Stop snoozing** and **Stop ignoring** bring it back.
- **Mute** a rule: it still lists what it finds but tells no one. No
  notifications, nothing in the digest or the menu's badge.

The Maintenance badge counts the overdue entries plus the Things that
unmuted rules find, each Thing once.

### When a class or a list is renamed

Rename a class, one of its fields or a list, and every rule that names it is
updated with it. So are your dynamic lists, dashboard cards and the default
search.

A rule stops working when what it names is **deleted**, or when its search is
too long to take the new name. It then finds nothing, so Thinginator tells you:
the badge counts the rule, you get one notification, and **Maintenance →
Rules** says what is wrong. Edit the rule's search, mute the rule or delete it.

## Notifications

What is due, overdue or newly found by a rule reaches the bell, Web Push,
ntfy and a daily digest, as each account chooses. See
[Notifications](./notifications.md).
