# Install and first start

Thinginator3000 runs as one container next to a PostgreSQL database you
provide. This page covers the requirements, the first start, the first
account and the network in front of it. Every setting is listed in
[configuration.md](configuration.md).

## Requirements

- **Docker** with Compose v2.
- **PostgreSQL 16 or newer.** No Compose file here runs a database: create an
  empty database owned by its own role and point `DATABASE_URL` at it.
  Releases are tested against PostgreSQL 18.
- **A UTF-8 database locale**, such as `en_US.utf8` (the `postgres` image's
  default). Search folds case beyond ASCII through it ("леново" finds
  "Леново"). The app refuses to migrate or start on a database created with
  the `C` or `POSIX` locale and says so. To move such a database: dump it,
  create it again with
  `CREATE DATABASE … TEMPLATE template0 ENCODING 'UTF8' LOCALE 'en_US.utf8'`,
  restore the dump, then start the app.
- **A reverse proxy with HTTPS** in front of the app for anything beyond a
  LAN test (see [Network](#network)).
- About 1 GiB of memory for the app container (its Compose limit).

A database for it, for example with `psql` as a superuser:

```sql
CREATE ROLE thinginator LOGIN PASSWORD 'change-me';
CREATE DATABASE thinginator OWNER thinginator
  TEMPLATE template0 ENCODING 'UTF8' LOCALE 'en_US.utf8';
```

## First start with the published image

<!-- TODO(image): replace ghcr.io/<owner>/thinginator3000 with the final public image path. -->

1. Put `docker-compose.yml` and `.env.example` (as `.env`) from the release
   tag in a directory of their own.
2. Fill in `.env`:
   - `APP_IMAGE=ghcr.io/<owner>/thinginator3000:1.0.0`
   - `DATABASE_URL=postgresql+asyncpg://<user>:<password>@<host>:5432/<database>`
   - `JWT_SECRET`: at least 32 bytes (`openssl rand -hex 32`), or the app
     refuses to start. It also signs public list links: a new secret ends
     them (see [lists.md](lists.md)).
   - `BOOTSTRAP_CODE`: the setup code the first account registers with
     (`openssl rand -hex 16`).
   - `BROWSER_SESSION_PUBLIC_ORIGIN`: the exact origin browsers use, such as
     `https://things.example.com`. The app refuses to start without it.
3. `docker compose up -d`.

On start the app waits for PostgreSQL, takes a database advisory lock, runs
the migrations (`AUTO_MIGRATE=1`, the default), checks the schema and starts
the API. `docker compose logs app` shows each step; a failed migration keeps
the API from starting and is retried on the next restart.

The app is then on **port 9000** of the host, bound to `127.0.0.1`
(`APP_BIND_ADDRESS`). `/api/ready` answers 200 once it is up.

## The first account

Against an empty database the app refuses to start until `BOOTSTRAP_CODE` is
set:

```text
no users yet: set BOOTSTRAP_CODE in the environment to the code the first account registers with
```

Open the Register page: it asks for the setup code instead of an invite. The
first account is the admin. Then remove `BOOTSTRAP_CODE` from `.env` (once an
account exists it is ignored, and the app logs one warning while it is still
set). Neither the code nor a setup link is ever written to the logs.

Everything else is in **Settings → Admin** (admins only): accounts (make or
remove an admin, reset a password with a one-time link, disable or enable),
the registration mode (invite only, open, closed) and who may create
invites. An invite lasts `INVITE_TTL_DAYS` days (7 by default), reads
`THING-XXXX-XXXX-XXXX` and is shown once: only its hash is stored.

To sign in through Authentik or another OpenID Connect provider, see
[sso.md](sso.md).

## Network

Compose binds the app port to loopback by default and restarts the app
until it is stopped (`APP_RESTART_POLICY`). Set `APP_BIND_ADDRESS=0.0.0.0`
only for an intentional direct or LAN exposure.

`FORWARDED_ALLOW_IPS` trusts loopback and the default Docker bridge range;
narrow it to the exact address or CIDR of your reverse proxy. The proxy must
append or replace the client's `X-Forwarded-For`; never use `*` on an app
port others can reach. The proxy must also accept large uploads: a Homebox or
Thinginator import may be up to 1 GiB (`THING_IMPORT_MAX_BYTES`).

Browser sign-in keeps access tokens in memory and refresh sessions in
host-only `HttpOnly`, `SameSite=Strict` cookies, `Secure` by default. A
plain-HTTP install on a LAN must name its exact origin and acknowledge it:

```dotenv
APP_BIND_ADDRESS=0.0.0.0
BROWSER_SESSION_PUBLIC_ORIGIN=http://192.168.1.20:9000
BROWSER_SESSION_ALLOW_INSECURE=1
```

Public HTTP origins are refused at start; only local and LAN hosts are
accepted in this mode. The camera on the Scan page and Bluetooth printing
need HTTPS in the browser (or `localhost`).

## Building from source

The default `docker-compose.yml` only runs an image. A source build adds
`docker-compose.build.yml`:

```bash
docker compose -f docker-compose.yml -f docker-compose.build.yml up -d --build
```

<!-- TODO(source-build): update once the kits' packages and base images are anonymously readable. -->

The build starts from the project's base images (`Dockerfile.dev`) and
installs two shared packages, `@inator/ui-kit` (npm) and
`inator-backend-kit` (Python), from the project's package registry. It
passes registry credentials as Docker build secrets, `REGISTRY_USER` and
`REGISTRY_PASSWORD` in the environment, and fails without them. Until the
registry reads anonymously, use the published image.

After a source build, `docker compose logs` and `ps` need only the runtime
file; an upgrade is a rebuild of the new source with the same command.

For development without Docker, see [development.md](development.md).
