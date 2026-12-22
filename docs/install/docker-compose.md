# Install with Docker Compose

This page takes you from an empty directory to a running app and its first
account, in four steps.

::: tip The setup script does these steps for you
[Quick start](./quick-start): `install.sh` asks for the address, the port,
the photo directory and the database, generates the secrets, writes the
files, starts the app and creates the first account.
:::

::: info Before you start
Check the [requirements](./requirements): you need an amd64 machine, Docker with
Compose v2 and an empty PostgreSQL 16+ database with a UTF-8 locale.
:::

## 1. Get the Compose file

Put `docker-compose.yml` and `.env.example` (saved as `.env`) from the
release tag in a directory of their own:

```bash
mkdir thinginator && cd thinginator
curl -LO https://raw.githubusercontent.com/inator3000/thinginator3000/v1.0.1/docker-compose.yml
curl -L -o .env https://raw.githubusercontent.com/inator3000/thinginator3000/v1.0.1/.env.example
```

## 2. Fill in `.env`

```dotenv
APP_IMAGE=ghcr.io/inator3000/thinginator3000:1.0.1
DATABASE_URL=postgresql+asyncpg://thinginator:secret@db.example.lan:5432/thinginator
JWT_SECRET=          # openssl rand -hex 32
BOOTSTRAP_CODE=      # openssl rand -hex 16; the first account registers with it
BROWSER_SESSION_PUBLIC_ORIGIN=https://things.example.com
```

- `DATABASE_URL`: `postgresql+asyncpg://<user>:<password>@<host>:5432/<database>`
  ([special characters and TLS](./requirements#the-database)).
  With no PostgreSQL of your own, `docker-compose.postgres.yml` runs one beside
  the app ([No PostgreSQL yet](./requirements#no-postgresql-yet)); the host is then `db`.
- `JWT_SECRET`: at least 32 bytes (`openssl rand -hex 32`), or the app
  refuses to start. It also signs public list links: a new secret ends them
  (see [Lists](../guides/lists)).
- `BOOTSTRAP_CODE`: the setup code the first account registers with
  (`openssl rand -hex 16`), at least 16 characters.
- `BROWSER_SESSION_PUBLIC_ORIGIN`: the exact origin browsers use, such as
  `https://things.example.com`. The app refuses to start without it.

Every other setting has a default; they are all in
[Configuration](./configuration).

## 3. Start it

```bash
docker compose up -d
docker compose logs -f app   # migrations run, then "Application startup complete"
```

The app is then on **port 9000** of the host (`APP_PORT` changes it), bound
to `127.0.0.1` (`APP_BIND_ADDRESS`). `/api/ready` answers 200 once it is up. Put a
[reverse proxy](./reverse-proxy) with HTTPS in front of it.

::: details What happens on start
The app waits for PostgreSQL, takes a database advisory lock, runs the
migrations (`AUTO_MIGRATE=1`, the default), checks the schema and starts the
API. `docker compose logs app` shows each step. A failed migration keeps the
API from starting and is retried on the next restart.
:::

## 4. Create the first account

Against an empty database the app refuses to start until `BOOTSTRAP_CODE` is
set:

```text
no users yet: set BOOTSTRAP_CODE in the environment to the code the first account registers with
```

1. Open your origin and go to the **Register** page. It asks for the setup
   code instead of an invite.
2. Enter the `BOOTSTRAP_CODE` and create your account. The first account is
   the admin.
3. Remove `BOOTSTRAP_CODE` from `.env`. Once an account exists it is ignored,
   and the app logs one warning while it is still set.

Neither the code nor a setup link is ever written to the logs.

You can also create the first account without the web page, with the
[account command](../administration/accounts#from-the-command-line); the
setup script does it that way.

Next, invite the people you share with, or open registration:
[Accounts and workspaces](../administration/accounts). To sign in through
Authentik or another OpenID Connect provider, see
[Single sign-on](../administration/sso).

## On a LAN without HTTPS

To run it on your home network without a proxy or a certificate, set these in
`.env`:

```dotenv
APP_BIND_ADDRESS=0.0.0.0
BROWSER_SESSION_PUBLIC_ORIGIN=http://192.168.1.20:9000
BROWSER_SESSION_ALLOW_INSECURE=1
```

::: warning
The origin must be exactly the address in the browser's address bar, port
included, or sign-in fails; list any other address people open, such as a
second LAN address, in `BROWSER_SESSION_ALLOWED_ORIGINS`.
:::

Which addresses are accepted, and what does not work without HTTPS:
[Without HTTPS on a LAN](./reverse-proxy#without-https-on-a-lan).

## Building from source

The default `docker-compose.yml` only runs an image. A source build adds
`docker-compose.build.yml`:

```bash
git clone https://github.com/inator3000/thinginator3000.git && cd thinginator3000
cp .env.example .env   # and edit it as above, with APP_IMAGE=thinginator3000:local
docker compose -f docker-compose.yml -f docker-compose.build.yml up -d --build
```

`APP_IMAGE` names the image the build makes. Give it a local name such as
`thinginator3000:local`: without it, the build is named after the published
image, and a later `docker compose pull` would replace your build with it.

The build installs everything from public registries, with no account,
token or registry setting:

- the frontend from npm (`npm ci`), including the shared UI kit
  [`@inator3000/ui-kit`](https://www.npmjs.com/package/@inator3000/ui-kit);
- the backend from PyPI (`uv sync --locked`), including the shared backend kit
  [`inator-backend-kit`](https://pypi.org/project/inator-backend-kit/);
- the base images from GitHub's registry (`ghcr.io/inator3000/python-builder`,
  `node-builder` and `python-runtime`), named at the top of `Dockerfile.dev`.

The packages are pinned to exact versions and hashes in
`frontend/package-lock.json` and `backend/uv.lock`, the base images to their
digests.

After a source build, `docker compose logs` and `ps` need only the runtime
file; an upgrade is a rebuild of the new source with the same command.

### Without Docker

This is how to run it with no container at all. You need Python 3.14 or newer with [uv](https://docs.astral.sh/uv/), Node 26
with npm, and the PostgreSQL database from the requirements.

```bash
git clone https://github.com/inator3000/thinginator3000.git && cd thinginator3000
cp .env.example .env   # and edit it as above, without APP_IMAGE

cd frontend
npm ci
npm run build          # writes frontend/dist

cd ../backend
uv sync --locked --no-dev
set -a && . ../.env && set +a
mkdir -p ../data/thing-files ../data/secrets && chmod 700 ../data/secrets
STATIC_DIR=../frontend/dist \
  THING_FILES_DIR=../data/thing-files \
  DATA_ENCRYPTION_KEYRING_FILE=../data/secrets/keyring.json \
  uv run python -m scripts.entrypoint --host 127.0.0.1 --port 8000
```

`scripts.entrypoint` migrates the database, then serves the app and its API
on port 8000. `data/` holds what the image keeps in its volumes: photos and
documents, and the keyring of encrypted values; back it up with the
database ([Backup and restore](./backup-and-restore)). Put the [reverse proxy](./reverse-proxy) in front of it as for
the image, and create the first account as in step 4. To upgrade, check out
the new release and repeat the steps from `npm ci`.

For development without Docker, see [Development](../reference/development).
