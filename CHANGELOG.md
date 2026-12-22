# Changelog

Changes that matter to people who run Thinginator3000 or call its API, by
release. Versions follow [Semantic Versioning](https://semver.org/): a
database migration that needs more than a restart, a removed setting or an
incompatible API change is called out under **Upgrading**.

Changes before 1.0.0 are in
[docs/history/CHANGELOG-pre-1.0.md](docs/history/CHANGELOG-pre-1.0.md).

## Unreleased

### Upgrading

- **Repair what versions before 1.0.1 stored wrong.** Things you split then
  count twice in "What it cost", and some fields that follow another still
  hold an old value. A new command lists both, "is -> will be", and writes
  only when you tell it to
  ([Repair values stored wrong](docs/install/upgrading.md#repair-values-stored-wrong)).
- What a bulk edit kept for its Undo is deleted after 24 hours. On the first
  start that goes for every older edit too. The History of your Things stays.

### Things and classes

- An Undo pressed more than 24 hours after a bulk edit says that it is too old
  (409 `thing.bulk_edit_too_old`).

## 1.0.1 — 2026-12-22

### Upgrading

- **Check your devices.** Settings → Notifications → Devices lists everything
  that gets your notifications. Before this version, a workspace API token
  could add a device there. Remove any you don't know.
- **Check open invites.** Settings → Member invites: a link made by an owner
  who has since left, or was removed, stays open until it expires. Revoke the
  ones you don't want. From now on they end by themselves.
- **Things you split before this version count twice in "What it cost".** The
  first Thing still has the whole purchase: 15 fans bought, 3 of them split
  off, and the totals count 18. Open the first Thing's purchase and set its
  quantity to the pieces that stayed; the price of one is kept.
- **An export made by 1.0.1 needs 1.0.1 to import it.** Older exports import
  as before; the preview says that they hold no default values and no links
  between fields.
- A field that follows another and was already behind stays behind until the
  field it follows changes again.
- Scripts that call the push device or daily digest routes with an API token
  now get 401. These routes need a signed-in session.
- A `THING_` setting the app can't use stops the start, and the log names it.
- On a LAN without a proxy, set `FORWARDED_ALLOW_IPS=127.0.0.1` in `.env`
  ([Without HTTPS on a LAN](docs/install/reverse-proxy.md#without-https-on-a-lan)).

### Money

- **"What it cost" is what you paid.** The card, the spending charts, the
  value of what is inside a Thing, `sum(price)` and the CSV's Total add up the
  recorded purchases, each in its own currency; a chart puts each on its own
  day. Before, they multiplied the latest price by the quantity, so buying
  more rewrote past months and using stock up lowered them.
- Changing a quantity no longer changes what was paid: edit the purchase for
  that. A Thing with a price and no purchase counts its price times its
  quantity, as before. The Price column and a sort by price still show what
  you have now at the latest price.
- Splitting a Thing divides its purchases between the two.
- US, Canadian, Australian and other dollars are told apart (`$`, `CA$`, `A$`).

### Security

- A workspace API token can no longer read or change your notification devices
  or the daily digest.
- An owner's unused invite links stop working when the owner is removed,
  leaves, gets another role or has their account disabled.
- An admin who resets a password can also revoke the account's API tokens
  (off by default). The `set-password` command has `--revoke-api-tokens`.
- The limits on sign-in and on public links count an IPv6 network (/64) as one
  client.
- The server's log no longer holds public list links, invite codes or search
  texts.
- The base image has Debian's fix for CVE-2026-150246 in `passwd`.

### Things and classes

- The tree shows Things deleted, moved, imported or put back by Undo at once,
  without a reload.
- Giving a class to everything a search finds fills its default values, linked
  fields and names, as it does for Things picked one by one.
- Fields that follow Purchase & warranty change when you record, correct or
  remove a purchase. Fields that follow another also change when the class
  editor fills it, when an archived value comes back, and when Purchase &
  warranty or Details is switched off.
- Renaming a class, a field or a list updates the rules, lists, dashboard
  cards and default search that name it.
- A class carried by tens of thousands of Things can be given a default,
  extended and deleted.
- Edit N things takes `149,99` as a price and 0 as a quantity. Its Undo works
  after you switch workspace, and puts back a deleted tag where it was.
- A copy, and pieces you split off, remember which fields were set by hand.
- Filling a slot offers your stock first, then loose Things, and last those
  that sit in another Thing's slot. The API adds `slot_name` to each candidate.
- Search: `!tag:*` works over a default search, and Filters shows a filter
  written in parentheses.

### Export and import

- An export now also holds default values, links between fields, what was set
  by hand, unused classes and tags, the default classes and each purchase's
  receipt.
- An import keeps the purchase a Thing shows, its added and changed dates, and
  every class and value of a Thing that has many.
- An odd character in an edited export no longer stops the import.
- An import no longer adds a field that would clash with one in a related
  class and keep both from being saved.
- Default import limits are higher: 32 MiB of JSON, 750,000 objects and
  arrays, 50,000 files.
- A CSV of a large list takes about half the time.

### Maintenance

- A rule that no longer works counts in the badge, and you are told once.
- The daily digest counts a Thing once when several rules find it.
- A rule an upgrade left without a search no longer finds every Thing.
- Two people changing one rule at once no longer get an error.
- The badge counts a change made while it is being read.

### Lists and public links

- A reservation whose answer was lost can be undone, and its code is shown.
- Visitors can lower their reservation after you lower the quantity.
- "Keep it a surprise" stores no names. If you switch to "Show me", you see
  what was reserved meanwhile, not by whom.
- Opening one list after another no longer shows the first one's name, and
  quick moves keep the last order.

### Workspaces and accounts

- A link to a Thing, list or class in another of your workspaces says which one
  and opens it there. One to a workspace you are not in says so.
- A new tab opens in the workspace you picked last in this browser.
- Several tabs over plain http no longer sign each other out.
- Trying again after a new workspace failed to open no longer makes a second
  one.

### Phone, keyboard and screen reader

- Whatever could not load, a page, a card or a dialog, has a **Try again**
  button.
- On a phone, names are readable in a list's table and in the Move dialog.
- The keyboard keeps its place after Reserve, Customize, a refused sign-in,
  Add blank and Reset password. Tab leaves the tree after one row; the arrow keys move in it.
- Esc in a dialog's search field no longer erases the text; it closes the
  dialog, which asks first if something is unsaved.
- Small text and focus rings have more contrast, and buttons and fields say
  what they are for to a screen reader.
- Browser tabs and history name the Thing or class.

### Scan, labels and forms

- Scanning another site's link, or any code with signs in it, searches for that
  text instead of saying that the search can't be read.
- A label that could not be looked up can be scanned again, and a late answer
  no longer opens a Thing after you left the page.
- A scan is no longer lost when another device takes the last Thing out of the
  scanned list.
- A long list of labels can be reloaded behind nginx, and a big place says that
  it holds more. An unprintable character in a label template is named.
- Mark done and Buy more keep what you typed while the page is loading.

### Installing

- The setup script refuses a public `http://` address, a malformed database URL
  and a machine that is not amd64, and it stops before it would reuse the
  database of an earlier install.
- For an address on your network without a proxy, the script sets
  `FORWARDED_ALLOW_IPS=127.0.0.1`.
- `~/` in the script's folder answer is your home directory, and exported
  variables no longer win over `.env`.
- `?sslmode=` in `DATABASE_URL` works for the app as it did for migrations.
- `scripts.files_reconcile --delete` removes old import archives when no import
  is unfinished.
- The sidebar links to the source and to the licences of the bundled packages;
  the image carries them too.
- The guides cover plain http on a LAN and uninstalling, and their search
  examples work in a new workspace.

## 1.0.0 — 2026-12-14

The first public release, under the [AGPL-3.0](LICENSE).

### What it does

- **Things inside things**, without limit: rooms, shelves and boxes are
  Things like any other, and any Thing holds others; browse as a tree, cards
  or a table with your own columns, sorts and pins.
- **Classes** with typed fields (text, number, date, choice, yes/no, link),
  slots with counts, inheritance, names from a template, counted stock, and
  YAML class files.
- **Search** in any case and alphabet, and a query language
  (`class:server ram>=64`, `warranty<+30d`, `quantity<consumable.keep`)
  used by the Things page, lists, rules and dashboard cards; `/` searches
  everything.
- **Dashboard** pages, shared or personal, of cards built from searches:
  counts, totals, top lists, tiles, charts, warranties, maintenance due,
  what needs attention; editable and portable as YAML.
- **Maintenance**: planned and done entries with costs, repeating series,
  rules that watch a search with lead times, snooze and mute, and a daily
  digest; notifications in the app, over Web Push and ntfy, with quiet hours.
- **Lists**: saved searches and hand-picked lists with notes and
  descriptions; public read-only links; reservations on a link for
  wishlists.
- **Labels**: QR codes, A4 sheets and label-maker rolls, YAML label
  templates, blank labels printed ahead, Niimbot printing over Bluetooth;
  **Scan** with the camera to open, look inside or collect Things.
- **Tags** nested under each other, with icons and colors.
- **Bulk actions** on the selection or on everything a search finds: move,
  status, class, lists, export, labels, and edit shared fields with Undo.
- **Photos, documents, purchases, warranty and history** for every Thing;
  prices in any currency.
- **Import and export**: ZIP of a Thing, a selection or a workspace (and
  back), CSV, import from Homebox.
- **Workspaces** with owner, editor and viewer roles and invites; admin
  settings; single sign-on with OpenID Connect; sessions and API tokens per
  workspace.
- **Installable web app** with push notifications, on desktop and phone.

### Running it yourself

- A published container image, `ghcr.io/inator3000/thinginator3000:1.0.0`
  (see [docs/install/docker-compose.md](docs/install/docker-compose.md)), run
  with Compose next to your own PostgreSQL 16+ database with a UTF-8 locale,
  or with PostgreSQL beside it (`docker-compose.postgres.yml`).
  GitHub Actions builds it from the `v1.0.0` tag with a build provenance
  attestation (`gh attestation verify
  oci://ghcr.io/inator3000/thinginator3000:1.0.0 --owner inator3000`); the
  GitHub release carries the tag's `docker-compose.yml`,
  `docker-compose.postgres.yml`, `.env.example` (as `env.example`) and
  `install.sh`. With `APP_IMAGE` unset, `docker-compose.yml` runs
  `ghcr.io/inator3000/thinginator3000:latest`.
- **Setup script.** `install.sh` in the repository root (and on the release)
  sets up an install in a directory of its own and needs only Docker with
  Compose v2: it asks for the address people open (and any other
  addresses), the listen address and port, the photo and document directory
  and the database, PostgreSQL beside the app (the default) or your own. It
  generates `JWT_SECRET`, `BOOTSTRAP_CODE` and the database password without
  printing them, writes `.env` (mode 600) from `.env.example` and the
  Compose files from the release, starts the app, waits for `/api/ready`,
  creates the first account with the account command (the password on
  stdin) and takes the setup code out of `.env`. Run again, it shows the
  settings and changes only what you ask, keeping the secrets and the data.
  `--yes` takes every answer from options and `THING_*` variables;
  `--no-start` only writes the files. The script is inator-backend-kit's
  shared one, made from `install.toml` (`backend/tests/test_install_script.py`
  fails on a stale copy). Docs: Install → Quick start; the README's quick
  start uses it.
- **Port and more than one address.** `APP_PORT` moves the published host
  port (9000 by default). `BROWSER_SESSION_ALLOWED_ORIGINS` lists other
  addresses people open, comma-separated, such as a second LAN address;
  `BROWSER_SESSION_PUBLIC_ORIGIN` stays the one address the app's links and
  single sign-on use, and each address keeps its own sign-in. A browser
  request from an address in neither gets a coded `origin_not_allowed`
  refusal that names the app's address, logged once.
- Settings in the environment; every one is in
  [docs/install/configuration.md](docs/install/configuration.md). New in the reference: the
  six `THING_PUBLIC_*` limits for public list links.
- Building from source needs no account anywhere: the shared kits are
  public and MIT-licensed, `@inator3000/ui-kit` 3.3.0 from npm (formerly
  `@inator/ui-kit` 3.0.0 on the project's own registry) and
  `inator-backend-kit` 2.33.0 from PyPI (from 2.28.0). `npm ci` and
  `uv sync --locked` read only registry.npmjs.org and pypi.org, and the
  image build passes no registry token. Steps, with or without Docker:
  [docs/install/docker-compose.md](docs/install/docker-compose.md#building-from-source).
  The Docker build starts from the project's base images on GitHub's
  registry (`ghcr.io/inator3000/python-builder`, `node-builder` and
  `python-runtime`), pinned by digest, so it needs no login either.
- Accounts from the command line: create one, set a forgotten password or
  list them inside the app container
  ([docs/administration/accounts.md](docs/administration/accounts.md#from-the-command-line)).
- `POST /api/auth/register` takes an optional `locale` (a BCP 47 tag); a new
  account starts with it, or with the browser's language and time zone, so
  its first notices already use its date format.
- Backup and restore as one procedure:
  [docs/install/backup-and-restore.md](docs/install/backup-and-restore.md).
- API reference at `/docs`, `/redoc` and `/openapi.json`; tokens in
  `X-API-Token` ([docs/administration/api.md](docs/administration/api.md)).
- Export format version 4; an import refuses a newer version
  (`import.unsupported_version`).
- A public demo mode, `THING_DEMO=1`: one shared account, data reset on a
  schedule to a seed of Zigbee devices (with their pictures, fetched once on
  the demo's host), uploads, sharing and account changes refused
  ([docs/demo.md](docs/demo.md)).
- The documentation as a site (VitePress, `docs/`): install, guides,
  administration and reference, with screenshots of the demo's data (device
  pictures from zigbee2mqtt.io, GPL-3.0, credited in
  [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)). The classes guide shows
  kinds and properties side by side and how to fill slots from a pack: one
  Thing of 15, each slot splitting one off.

### Since the notes before 1.0.0

For an install that ran a build from before the release; the notes up to
then are in [docs/history/CHANGELOG-pre-1.0.md](docs/history/CHANGELOG-pre-1.0.md).

- **No place flag.** A room, a shelf or a box is a Thing like any other, and
  any Thing holds others. Migration `0067_drop_is_place` drops
  `things.is_place`; every Thing keeps its parent. The search loses
  `is:place`: a stored search of plain terms side by side is rewritten
  (`is:place` becomes `has:children`, `-is:place` goes), any other one that
  names it is logged by table and id and no longer reads until it is edited.
  The places are the Things that hold Things (the search's Has things inside,
  the Places tile and card). `is:` takes `incomplete` only. The own export no
  longer writes `is_place`, and Homebox locations import as plain Things.
  The demo's seed has an ordinary class Sold (Sold to, Sold for, Sold on) on
  two sold devices instead of a built-in reason.
- **Sort by Changed.** The Sort menu offers Recently changed, a list's menu
  is the Things page's, and the table has a Changed column. `sort=changed`
  sorts by the last change both ways, as `added` does by the date added.
  The one-way `created_desc` and `updated_desc` go: migration
  `0068_sorts_added_changed` sorts every list kept with one of them by
  `added` or `changed`, newest first, and an own export from before it
  imports them so. `thing.sort_conflict` goes with them.
- **Recently added** shows 8 Things by default, two rows of four where the
  wide column holds four; migration `0066_recently_added_eight` moves the
  cards in a column still at the old default of 10. A card across the row
  keeps 10 (two whole rows of five there), and so does any other number.
- A slot's Fill dialog only picks an existing Thing: its half-finished New
  thing mode goes. A new part is added first, then picked.
- On a phone a Thing's page keeps its header to one line each for the path
  (folding into "…") and the chips (scrolling), and shows History last; Add
  thing's footer is one row, with Import as an icon in its header.
- A class card's fields name only themselves; the class a field comes from
  is in its tooltip.
- The shared kits come from npm and PyPI (above), and the base images are
  rebuilt on Debian's OpenSSL 3.5.10 and glibc 2.41-12+deb13u6 updates.

### Upgrading

- **From an install built before 1.0.0:** back up the database,
  `thing-files` and the `data-encryption-keys` volume, then start 1.0.0 on
  them. It migrates the database on start. To move from a source build to
  the published image, set `APP_IMAGE` to
  `ghcr.io/inator3000/thinginator3000:1.0.0`; to keep building from source,
  set it to a local name such as `thinginator3000:local`, or a later
  `docker compose pull` replaces the build with the published image. No
  other setting has to change. See
  [docs/install/upgrading.md](docs/install/upgrading.md).
- **API clients written before 1.0.0:** `is_place` is gone from requests
  (sent, it is refused with 422 like any unknown field) and responses, and
  `sort=created_desc` / `updated_desc` are refused; use
  `sort=added&direction=desc` and `sort=changed&direction=desc`.
- **New installs:** run the setup script
  ([docs/install/quick-start.md](docs/install/quick-start.md)), or follow
  [docs/install/docker-compose.md](docs/install/docker-compose.md).
