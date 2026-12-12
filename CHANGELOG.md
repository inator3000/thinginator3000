# Changelog

Changes that matter to people who run Thinginator3000 or call its API, by
release. Versions follow [Semantic Versioning](https://semver.org/): a
database migration that needs more than a restart, a removed setting or an
incompatible API change is called out under **Upgrading**.

Changes before 1.0.0 are in
[docs/history/CHANGELOG-pre-1.0.md](docs/history/CHANGELOG-pre-1.0.md).

## 1.0.0 — 2026-12-12

The first public release, under the [AGPL-3.0](LICENSE).

### What it does

- **Things inside things**, without limit: rooms, shelves and boxes are
  Things like any other, and any Thing holds others; browse as a tree, cards
  or a table with your own columns and pins.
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

- A published container image (see [docs/install/docker-compose.md](docs/install/docker-compose.md)), run
  with Compose next to your own PostgreSQL 16+ database with a UTF-8 locale.
- Settings in the environment; every one is in
  [docs/install/configuration.md](docs/install/configuration.md). New in the reference: the
  six `THING_PUBLIC_*` limits for public list links.
- Building from source needs no account anywhere: the shared kits are
  public and MIT-licensed, `@inator3000/ui-kit` 3.3.0 from npm (formerly
  `@inator/ui-kit` 3.0.0 on the project's own registry) and
  `inator-backend-kit` 2.30.3 from PyPI (from 2.28.0). `npm ci` and
  `uv sync --locked` read only registry.npmjs.org and pypi.org, and the
  image build passes no registry token. Steps, with or without Docker:
  [docs/install/docker-compose.md](docs/install/docker-compose.md#building-from-source).
  The Docker build still starts from the project's base images, which are
  not yet public.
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

### Upgrading

- **From an install built before 1.0.0:** back up the database,
  `thing-files` and the `data-encryption-keys` volume, then start 1.0.0 on
  them. It migrates the database on start; no setting has to change. To
  move from a source build to the published image, set `APP_IMAGE` to the
  1.0.0 image. See [docs/install/upgrading.md](docs/install/upgrading.md).
- **New installs:** follow [docs/install/docker-compose.md](docs/install/docker-compose.md).
