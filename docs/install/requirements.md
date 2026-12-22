# Requirements

Thinginator 3000 runs as one Docker container next to a PostgreSQL database.
Before you start, check that you have:

| You need | Why |
| --- | --- |
| **An amd64 (x86-64) machine** | The image is built for linux/amd64 only (`uname -m` says `x86_64`) |
| **Docker** with Compose v2 | The app ships as a container image with a Compose file |
| **PostgreSQL 16 or newer** | All data except files lives there. Releases are tested against PostgreSQL 18 |
| **A UTF-8 database locale**, such as `en_US.utf8` | Search folds case beyond ASCII through it ("леново" finds "Леново") |
| **A reverse proxy with HTTPS** | For any address on the internet, and for the camera, push notifications and Bluetooth printing. On a LAN the app also runs [over plain http](./reverse-proxy#without-https-on-a-lan) |
| About **1 GiB of memory** | The app container's Compose limit |

::: warning No ARM
The image does not run on a Raspberry Pi, an ARM NAS or an ARM server.
Building it from source does not help: its base images are amd64 only too.
:::

The Compose file runs no database. Either create an empty database on your
own PostgreSQL ([below](#the-database)), or run one next to the app with
[`docker-compose.postgres.yml`](#no-postgresql-yet), as the
[setup script](./quick-start) does by default.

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

Then point `DATABASE_URL` at it:

```dotenv
DATABASE_URL=postgresql+asyncpg://thinginator:change-me@db.example.lan:5432/thinginator
```

- **Special characters in the password** are percent-encoded: `@` is `%40`,
  `/` is `%2F`, `:` is `%3A`, `#` is `%23`, `$` is `%24`, `%` is `%25`. A
  password without them (`openssl rand -hex 24`) needs none of this.
- **TLS to the database**: end the URL with `?ssl=require` when the server asks
  for it. `?sslmode=require`, as managed PostgreSQL providers write it, means
  the same.

To move a database created with the `C` or `POSIX` locale:

1. Dump it.
2. Create it again with
   `CREATE DATABASE … TEMPLATE template0 ENCODING 'UTF8' LOCALE 'en_US.utf8'`.
3. Restore the dump, then start the app.

### No PostgreSQL yet

Without a PostgreSQL server of your own, Compose can run one beside the app.
The [setup script](./quick-start) does this by default. To set it up by
hand, save the latest release's `docker-compose.postgres.yml` next to
`docker-compose.yml`:

```bash
curl -LO https://github.com/inator3000/thinginator3000/releases/latest/download/docker-compose.postgres.yml
```

<<< @/../docker-compose.postgres.yml

Then add to `.env`, with one password (`openssl rand -hex 24`) in both
places, so that Compose reads both files:

```dotenv
COMPOSE_FILE=docker-compose.yml:docker-compose.postgres.yml
POSTGRES_PASSWORD=<the password>
DATABASE_URL=postgresql+asyncpg://thinginator:<the password>@db:5432/thinginator
```

The image creates the role and the database on its first start, with the
`en_US.utf8` locale the app needs, and keeps that password: a new
`POSTGRES_PASSWORD` later locks the app out. The database lives in the
`pgdata` Docker volume and is reachable only from the Compose network.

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
