# Requirements

Thinginator 3000 runs as one container next to a PostgreSQL database you
provide. Before you start, have:

- **Docker** with Compose v2.
- **PostgreSQL 16 or newer.** No Compose file here runs a database: create an
  empty database owned by its own role and point `DATABASE_URL` at it.
  Releases are tested against PostgreSQL 18.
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

## What it keeps

An install keeps its data in three places, and you back up all three
([Backup and restore](./backup-and-restore)):

- the **database**;
- the **`thing-files`** directory next to the Compose file (photos and
  documents);
- the **`data-encryption-keys`** Docker volume (the keyring of encrypted
  values and the Web Push key).

Next: [install with Docker Compose](./docker-compose).
