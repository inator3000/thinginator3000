# Thinginator3000

A self-hosted household inventory: the things you own, where they are, what
they belong to, and what needs doing to them. A FastAPI backend with a Vue 3
web app, for one household or a few people sharing workspaces.

<!-- TODO(links): the demo and docs sites go live with the release; check both answer before 1.0.0 is tagged. -->
- **Demo:** <https://demo.thing.inator3000.app> (reset to sample data every hour; uploads are off)
- **Docs:** <https://thing.inator3000.app>, or [`docs/`](docs/README.md) in this repository
- **License:** [AGPL-3.0](LICENSE); third-party parts in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)

<!-- TODO(screenshots): replace the placeholders below with real shots from the demo instance. -->
<!-- TODO(screenshot): docs/images/dashboard.png — the dashboard, desktop 1280 -->
![Dashboard (screenshot to come)](docs/images/dashboard.png)

<!-- TODO(screenshot): docs/images/things-table.png — the Things table with a query -->
![Things table (screenshot to come)](docs/images/things-table.png)

<!-- TODO(screenshot): docs/images/thing-page.png and docs/images/labels.png -->
<!-- TODO(screenshot): docs/images/phone.png — the app on a 390px phone -->

## Features

- **Things inside things, without limit.** Rooms, shelves and boxes are Things
  marked as places, so where a thing is reads as its path
  (Garage › Rack › Box 3). Browse as a tree, cards or a table with your own
  columns.
- **Classes and slots.** A class (Server, Phone, Camera) gives its Things
  fields (text, number, date, choice, yes/no, link) and slots, such as a
  server's RAM or PSU, with how many it needs. Classes can extend each other,
  name Things from a template ([`docs/name-templates.md`](docs/name-templates.md))
  and travel as YAML files.
- **Search and a query language.** Name, maker, model, serial number, label
  number or any field, in any case and alphabet, plus
  `class:server ram>=64`, `tag:lab OR place:garage`, `warranty<+30d`
  ([`docs/thing-query.md`](docs/thing-query.md)). `/` searches everything
  from any page.
- **Dashboard.** Pages of cards built from searches: counts, lists, totals,
  charts, warranties ending, maintenance due, what needs attention. Shared or
  just for you, editable as YAML ([`docs/dashboard.md`](docs/dashboard.md)).
- **Maintenance.** Planned and done entries with costs, repeating schedules,
  rules that watch a search (`class:sim sim.expiry<+60d`), and a daily digest
  over Web Push or ntfy ([`docs/maintenance.md`](docs/maintenance.md)).
- **Lists.** Saved searches and hand-picked lists with notes; a public
  read-only link for any list, and reservations on it, so a wishlist works
  without accounts ([`docs/lists.md`](docs/lists.md)).
- **Labels and Scan.** QR labels on A4 sheets or label-maker rolls, label
  templates in YAML, blank labels printed ahead of the Things they will go
  on, and direct printing to a Niimbot printer over Bluetooth. Scan reads
  codes with the phone's camera to open, look inside or collect Things
  ([`docs/labels.md`](docs/labels.md), [`docs/niimbot.md`](docs/niimbot.md)).
- **Tags** nested under each other, with icons and colors.
- **Bulk edit.** Select Things (or every Thing a search finds) and move them,
  change status, add a class, add to a list, export, print labels or edit
  shared fields at once, with Undo.
- **Photos, documents, purchases and warranty** for every Thing; prices in
  any currency, totals per currency, the full history of each Thing.
- **Import and export.** A ZIP of a Thing, a selection or the whole
  workspace (and back in, here or in another install), CSV for spreadsheets,
  and import from Homebox ([`docs/import-export.md`](docs/import-export.md)).
- **Workspaces** shared by invite with owner, editor and viewer roles;
  single sign-on with OpenID Connect ([`docs/sso.md`](docs/sso.md)).
- **Installable web app (PWA)** with push notifications on desktop and phone.
- **API** with per-workspace tokens and OpenAPI docs ([`docs/api.md`](docs/api.md)).

## Quick start

You need Docker with Compose v2 and a **PostgreSQL 16+** database (the
Compose file does not run one). The database must use a UTF-8 locale such
as `en_US.utf8`; see [`docs/install.md`](docs/install.md).

<!-- TODO(image): the public image path is not final. Replace ghcr.io/<owner>/thinginator3000
     everywhere (README, docs/install.md, docs/upgrade.md) once the release workflow publishes it. -->

```bash
mkdir thinginator && cd thinginator
curl -LO https://raw.githubusercontent.com/<owner>/thinginator3000/1.0.0/docker-compose.yml
curl -L -o .env https://raw.githubusercontent.com/<owner>/thinginator3000/1.0.0/.env.example
```

Edit `.env`:

```dotenv
APP_IMAGE=ghcr.io/<owner>/thinginator3000:1.0.0
DATABASE_URL=postgresql+asyncpg://thinginator:secret@db.example.lan:5432/thinginator
JWT_SECRET=          # openssl rand -hex 32
BOOTSTRAP_CODE=      # openssl rand -hex 16; the first account registers with it
BROWSER_SESSION_PUBLIC_ORIGIN=https://things.example.com
```

Then:

```bash
docker compose up -d
docker compose logs -f app   # migrations run, then "Application startup complete"
```

The app listens on **port 9000**, on `127.0.0.1` only. Put a reverse proxy
with HTTPS in front of it, open your origin, and register the first account
(the admin) with the setup code; then remove `BOOTSTRAP_CODE` from `.env`.

Trying it on a LAN without HTTPS:

```dotenv
APP_BIND_ADDRESS=0.0.0.0
BROWSER_SESSION_PUBLIC_ORIGIN=http://192.168.1.20:9000
BROWSER_SESSION_ALLOW_INSECURE=1
```

The origin must be exactly the address in the browser's address bar,
port included, or sign-in fails.

### From source

```bash
git clone https://github.com/<owner>/thinginator3000.git && cd thinginator3000
cp .env.example .env   # and edit it as above, without APP_IMAGE
docker compose -f docker-compose.yml -f docker-compose.build.yml up -d --build
```

The build installs the `@inator/ui-kit` (npm) and `inator-backend-kit`
(Python) packages and starts from the project's base images; see
[`docs/install.md`](docs/install.md#building-from-source) for what it needs.
For development without Docker (Python 3.14+, Node 26) see
[`docs/development.md`](docs/development.md).

## Running it

- [Install and first start](docs/install.md)
- [Configuration: every environment variable](docs/configuration.md)
- [Backup and restore](docs/storage-and-backup.md)
- [Upgrading](docs/upgrade.md)
- [Single sign-on (OpenID Connect)](docs/sso.md)

Back up three things: the database, the `thing-files` directory, and the
`data-encryption-keys` volume (keyring and Web Push key).

## Using it

- [Maintenance, rules and the daily digest](docs/maintenance.md)
- [Labels, label templates, blank labels and Scan](docs/labels.md) ·
  [Niimbot printers](docs/niimbot.md)
- [Lists, public links and reservations](docs/lists.md)
- [Dashboard](docs/dashboard.md) · [Dashboard pages as YAML/JSON](docs/dashboard-json.md)
- [The query language](docs/thing-query.md) · [Name templates](docs/name-templates.md)
- [Import and export](docs/import-export.md)
- [API and tokens](docs/api.md)

## Changes

[`CHANGELOG.md`](CHANGELOG.md) lists what changed in each release. Read the
new version's section before you upgrade. Changes before 1.0.0 are kept in
[`docs/history/CHANGELOG-pre-1.0.md`](docs/history/CHANGELOG-pre-1.0.md).

## License

Thinginator3000 is free software under the
[GNU Affero General Public License v3.0](LICENSE). If you run a modified
version for others over a network, offer them its source.
