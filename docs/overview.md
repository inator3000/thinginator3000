# What Thinginator 3000 is

Thinginator 3000 is a self-hosted inventory for a household, or for a few
people who share one: the things you own, where they are, what they belong
to, and what needs doing to them. It is a web app (installable on a phone or
a desktop) with a FastAPI backend, and runs as one container next to a
PostgreSQL database: the bundled one, or your own.

![The dashboard](/screenshots/desktop-dashboard.webp){.shot}

## The ideas it is built on

**Everything is a Thing.** A drill, a box of cables, a shelf and the garage
are all Things, and any Thing can hold others: a room holds a shelf, a PC
holds its drives, a box holds its cables. There is no depth limit, so where
something is reads as a path, `Garage › Rack › Box 3`.
See [Things and places](/guides/things-and-places).

**A Thing has a status:** owned, wanted (on a wishlist, not bought yet) or
gone (sold, given or thrown away). Gone Things keep their history.

**Classes give Things their own fields.** A Drive has a capacity in TB, a
Server slots for its drives and RAM; a SIM card class can have an expiry
date. Each
Thing can carry several classes. See [Classes](/guides/classes).

**Search is a language.** The search box takes plain words, or terms such as
`drive.capacity>=4`, `tag:lab OR place:garage` and `warranty<+30d`. The
same searches drive saved lists, maintenance rules and dashboard cards.
See [Search](/guides/search).

**Workspaces are shared.** Each account has its own workspace and can be
invited to others as an owner, editor or viewer. Everything (Things, classes,
tags, lists, label templates) belongs to one workspace.

## What it does

- **Things inside things**, browsed as a tree, cards or a table with your own
  columns.
- **Classes and slots** with typed fields, inheritance, names from a template
  and YAML class files.
- **Search** in any case and alphabet, plus a query language; `/` searches
  everything from any page.
- **Dashboard** pages of cards built from searches: counts, totals, charts,
  warranties ending, maintenance due, what needs attention.
- **Maintenance**: planned and done entries with costs, repeating schedules,
  rules that watch a search, and a daily digest.
- **Notifications** in the app, over Web Push and ntfy, with quiet hours.
- **Lists**: saved searches and hand-picked lists, public read-only links,
  and reservations for a wishlist.
- **Labels and Scan**: QR labels on sheets or rolls, label templates, blank
  labels printed ahead, Niimbot printing; the phone's camera opens, looks
  inside or collects Things.
- **Tags** nested under each other, with icons and colors.
- **Bulk edit**: select Things, or everything a search finds, and move them,
  change their status or class, add them to a list, export them, print their
  labels or edit shared fields at once, with Undo.
- **Photos, documents, purchases, warranty and history** for every Thing;
  prices in any currency, totals per currency, never converted.
- **Import and export**: a ZIP of a Thing, a selection or a whole workspace
  (and back in), CSV for spreadsheets, and import from Homebox.
- **Single sign-on** with OpenID Connect, and an **API** with tokens.

## Where to go next

- [Try the demo](/demo): a shared instance with a house full of sample
  devices, reset every hour.
- [Install it](/install/requirements) with Docker Compose.
- Read the [Guides](/guides/things-and-places) for what each page does.
