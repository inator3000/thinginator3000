# Requirements

Thinginator 3000 runs as one container next to a PostgreSQL database you
provide. Before you start, have:

- **Docker** with Compose v2.
- **PostgreSQL 16 or newer.** The Compose file runs no database: create an
  empty database owned by its own role and point `DATABASE_URL` at it, or,
  with no PostgreSQL of your own, run one next to the app with the
  [Compose override](#no-postgresql-yet) below. Releases are tested against
  PostgreSQL 18.
- **A UTF-8 database locale**, such as `en_US.utf8` (the `postgres` image's
  default). Search folds case beyond ASCII through it ("леново" finds
  "Леново"). The app refuses to migrate or start on a database created with
  the `C` or `POSIX` locale and says so.
- **A reverse proxy with HTTPS** in front of the app for anything beyond a
  LAN test (see [Reverse proxy](./reverse-proxy)). The Scan page's camera and
  Bluetooth printing need HTTPS in the browser (or `localhost`).
- About **1 GiB of memory** for the app container (its Compose limit).

## The database

A database for it, for example with `psql` as a superuser:

```sql
CREATE ROLE thinginator LOGIN PASSWORD 'change-me';
CREATE DATABASE thinginator OWNER thinginator
  TEMPLATE template0 ENCODING 'UTF8' LOCALE 'en_US.utf8';
```

To move a database created with the `C` or `POSIX` locale: dump it, create
it again with
`CREATE DATABASE … TEMPLATE template0 ENCODING 'UTF8' LOCALE 'en_US.utf8'`,
restore the dump, then start the app.

### No PostgreSQL yet

Without a PostgreSQL server of your own, Compose can run one beside the app.
Save this as `docker-compose.override.yml` next to `docker-compose.yml`
(Compose reads both):

```yaml
services:
  db:
    image: postgres:18
    environment:
      POSTGRES_USER: thinginator
      POSTGRES_DB: thinginator
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?set POSTGRES_PASSWORD in .env}
    volumes:
      # PostgreSQL 18 images keep their data below /var/lib/postgresql
      # (in a directory per major version): mount that, not …/data.
      - pgdata:/var/lib/postgresql
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U thinginator -d thinginator"]
      interval: 5s
      timeout: 5s
      retries: 20
    shm_size: 256m
    restart: unless-stopped
  app:
    depends_on: &db
      db:
        condition: service_healthy
  # The one-off migration steps (AUTO_MIGRATE=0, see Upgrading) need it too.
  migrate:
    depends_on: *db
  migration-preflight:
    depends_on: *db

volumes:
  pgdata:
```

and in `.env`, one password (`openssl rand -hex 24`) in both places:

```dotenv
POSTGRES_PASSWORD=<the password>
DATABASE_URL=postgresql+asyncpg://thinginator:<the password>@db:5432/thinginator
```

The image creates the role and the database on its first start, with the
`en_US.utf8` locale the app needs. The database lives in the `pgdata` Docker
volume and is reachable only from the Compose network, so the dump and the
restore of [Backup and restore](./backup-and-restore) run inside its
container. The backup's database step:

```bash
docker compose exec -T db pg_dump -U thinginator --format=custom thinginator > thinginator.dump
```

and the restore's, in place of its step 1 (the app stopped, the database
made empty again first, since the image made it and the app migrated it):

```bash
docker compose up -d db
docker compose exec -T db psql -U thinginator -d postgres \
  -c 'DROP DATABASE thinginator' \
  -c "CREATE DATABASE thinginator OWNER thinginator TEMPLATE template0 ENCODING 'UTF8' LOCALE 'en_US.utf8'"
docker compose exec -T db pg_restore -U thinginator --no-owner --role=thinginator \
  -d thinginator < thinginator.dump
```

The public demo runs this way.

## What it keeps

An install keeps its data in three places, and you back up all three
([Backup and restore](./backup-and-restore)):

- the **database**;
- the **`thing-files`** directory next to the Compose file (photos and
  documents);
- the **`data-encryption-keys`** Docker volume (the keyring of encrypted
  values and the Web Push key).

Next: [install with Docker Compose](./docker-compose).
