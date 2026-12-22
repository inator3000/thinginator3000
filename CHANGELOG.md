# Changelog

Changes that matter to people who run Thinginator3000 or call its API, by
release. Versions follow [Semantic Versioning](https://semver.org/): a
database migration that needs more than a restart, a removed setting or an
incompatible API change is called out under **Upgrading**.

Changes before 1.0.0 are in
[docs/history/CHANGELOG-pre-1.0.md](docs/history/CHANGELOG-pre-1.0.md).

## Unreleased

- A new tab opens in the workspace you picked last in this browser; before,
  it opened in your default workspace. Tabs already open stay in theirs.
  Signing out forgets the pick, and another account never gets it
  (`@inator3000/ui-kit` 3.6.0).
- The image is built on a base with Debian's fix for CVE-2026-150246 in
  `passwd` (High).
- Filling a slot offers your stock first: in each group a Thing of several
  leads, marked with its quantity ("×14") and **takes one** (in blue, apart
  from the amber **will move**; both at the row's end, beside its check), then loose
  Things; a single Thing in another Thing's slot comes last, with that
  slot's name ("in EVA-04 · Fans"). The slot candidates API returns them in that order
  and adds `slot_name` to each candidate.
- The sidebar's text (the menu, the account and the version and "built by"
  under it) looks the same on every page. On a desktop with subpixel text,
  pages with photo tiles drew it thinner and duller than Lists did
  (`@inator3000/ui-kit` 3.5.1).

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
