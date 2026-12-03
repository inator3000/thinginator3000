# Requirements

Thinginator 3000 runs as one Docker container next to a PostgreSQL database.
Before you start, check that you have:

| You need | Why |
| --- | --- |
| **Docker** with Compose v2 | The app ships as a container image with a Compose file |
| **PostgreSQL 16 or newer** | All data except files lives there. Releases are tested against PostgreSQL 18 |
| **A UTF-8 database locale**, such as `en_US.utf8` | Search folds case beyond ASCII through it ("леново" finds "Леново") |
| **A reverse proxy with HTTPS** | For anything beyond a LAN test (see [Reverse proxy](./reverse-proxy)). The Scan page's camera and Bluetooth printing need HTTPS (or `localhost`) |
| About **1 GiB of memory** | The app container's Compose limit |

The Compose file runs no database. Either create an empty database on your
own PostgreSQL ([below](#the-database)), or run one next to the app with the
[Compose override](#no-postgresql-yet).

::: warning Not the C locale
The app refuses to migrate or start on a database created with the `C` or
`POSIX` locale, and says so. The `postgres` image's default, `en_US.utf8`, is
right.
:::

## The database

Create a database owned by its own role, for example with `psql` as a
superuser:

```sql
CREATE ROLE thinginator LOGIN PASSWORD 'change-me';
CREATE DATABASE thinginator OWNER thinginator
  TEMPLATE template0 ENCODING 'UTF8' LOCALE 'en_US.utf8';
```

Then point `DATABASE_URL` at it.

To move a database created with the `C` or `POSIX` locale:

1. Dump it.
2. Create it again with
   `CREATE DATABASE … TEMPLATE template0 ENCODING 'UTF8' LOCALE 'en_US.utf8'`.
3. Restore the dump, then start the app.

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
volume and is reachable only from the Compose network. The public demo runs
this way.

::: tip Backups
With this setup the database dump and restore run inside its container. The
commands are in [Backup and restore](./backup-and-restore.md#backup), under
**With PostgreSQL in Compose**.
:::

## What it keeps

An install keeps its data in three places, and you back up all three
([Backup and restore](./backup-and-restore)):

- the **database**;
- the **`thing-files`** directory next to the Compose file (photos and
  documents);
- the **`data-encryption-keys`** Docker volume (the keyring of encrypted
  values and the Web Push key).

Next: [install with Docker Compose](./docker-compose).
