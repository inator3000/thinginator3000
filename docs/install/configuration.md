# Configuration

Thinginator3000 reads its settings from the environment. With Compose, they
live in `.env` next to `docker-compose.yml`; `.env.example` lists them all
with their defaults.

To change a setting:

1. Edit `.env`.
2. Run `docker compose up -d` to restart the app with it.

Only the four required settings must be set; everything else has a default.

::: tip
A value the app cannot use stops the start, and the log names the variable.
:::

## Required

| Variable | Meaning |
| --- | --- |
| `DATABASE_URL` | `postgresql+asyncpg://user:password@host:5432/database` ([special characters and TLS](./requirements.md#the-database)) |
| `JWT_SECRET` | At least 32 bytes (`openssl rand -hex 32`). Signs sign-in sessions and public list links: a new one signs everyone out, ends every public link and leaves existing reservations to the list's members |
| `BROWSER_SESSION_PUBLIC_ORIGIN` | The exact origin browsers use, `https://things.example.com`; also the Web Push subject |
| `BOOTSTRAP_CODE` | Only while the database has no account: the setup code of the first account, 16 to 64 characters. Remove it afterwards |

## Accounts and sessions

| Variable | Default | Meaning |
| --- | --- | --- |
| `INVITE_TTL_DAYS` | `7` | Days an invite code works (whole days, at least 1) |
| `JWT_ACCESS_TTL_MIN` | `10` | Minutes an access token lives; the web app renews it silently |
| `JWT_REFRESH_TTL_DAYS` | `30` | Days a sign-in lasts |
| `JWT_ALGORITHM` | `HS256` | `HS384` or `HS512` are accepted too |
| `BROWSER_SESSION_ALLOW_INSECURE` | unset | `1` allows a plain-HTTP origin on a local or LAN host |
| `BROWSER_SESSION_ALLOWED_ORIGINS` | unset | Other addresses people open, comma-separated, such as `http://10.0.0.5:9000,http://things.local:9000`. Each is checked like `BROWSER_SESSION_PUBLIC_ORIGIN` and keeps its own sign-in; the links the app makes and single sign-on use the main address. A page opened at an address in neither cannot sign in, and says which address to open |
| `CORS_ORIGINS` | unset | Comma-separated origins allowed to call the API from another origin. The web app needs none |

Single sign-on (`OIDC_*`, `PASSWORD_LOGIN`, `PASSWORD_LOGIN_BREAK_GLASS`) has
its own table in [Single sign-on](../administration/sso.md).

## Container and network

| Variable | Default | Meaning |
| --- | --- | --- |
| `APP_IMAGE` | `ghcr.io/inator3000/thinginator3000:latest` | The image Compose runs; pin a release tag. For a source build, a local name such as `thinginator3000:local` ([Building from source](./docker-compose.md#building-from-source)) |
| `APP_BIND_ADDRESS` | `127.0.0.1` | Host address of the published port |
| `APP_PORT` | `9000` | The published host port |
| `APP_RESTART_POLICY` | `unless-stopped` | Compose restart policy |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1,172.16.0.0/12` | Proxies whose `X-Forwarded-For` is trusted; narrow it to yours ([Trusting the proxy](./reverse-proxy.md#trusting-the-proxy)) |
| `ENABLE_API_DOCS` | on | `0` turns off Swagger UI (`/docs`) and ReDoc (`/redoc`); `/openapi.json` is always served |

## Database and migrations

| Variable | Default | Meaning |
| --- | --- | --- |
| `AUTO_MIGRATE` | `1` | Migrate at start. `0` expects the migration to run as a separate step (`docker compose --profile migration run --rm migrate`) |
| `MIGRATION_CONNECT_ATTEMPTS` | `30` | Tries to reach PostgreSQL before migrating |
| `MIGRATION_CONNECT_INTERVAL_SECONDS` | `2` | Seconds between those tries |
| `MIGRATION_LOCK_TIMEOUT_SECONDS` | `300` | How long a start waits for another start's migration lock |
| `MIGRATION_STATEMENT_LOCK_TIMEOUT_SECONDS` | unset | A shorter wait for each statement's table lock; a blocked migration then fails (rolled back) sooner |
| `COMPOSE_FILE` | unset | Compose's own setting: `docker-compose.yml:docker-compose.postgres.yml` runs the [bundled PostgreSQL](./requirements.md#no-postgresql-yet) too |
| `POSTGRES_PASSWORD` | unset | The bundled PostgreSQL's password. The database keeps the one it was created with: a new value locks the app out |
| `DB_POOL_SIZE` | `5` | Connections in the app's pool |
| `DB_MAX_OVERFLOW` | `5` | Extra connections on demand |
| `DB_STATEMENT_TIMEOUT_SECONDS` | `30` | PostgreSQL cancels a longer statement; `0` keeps the server's setting |
| `DB_IDLE_IN_TRANSACTION_TIMEOUT_SECONDS` | `60` | Ends a session idle inside a transaction; `0` keeps the server's setting |
| `THING_DOWNGRADE_DELETES_DASHBOARDS` | unset | Lets a downgrade below migration `0030` run on a database with workspaces (it deletes dashboards); for scratch databases only |

## Files

See [Backup and restore](./backup-and-restore.md).

| Variable | Default | Meaning |
| --- | --- | --- |
| `THING_FILES_HOST_DIR` | `./thing-files` | Host directory for photos and documents (Compose bind mount) |
| `THING_FILES_DIR` | `/app/thing-files` | The same directory inside the container; Compose sets it |
| `THING_FILE_MAX_BYTES` | `26214400` (25 MiB) | Largest photo or document; larger answers 413 |
| `THING_PHOTOS_MAX` | `20` | Photos per Thing |
| `THING_DOCUMENTS_MAX` | `50` | Documents per Thing |
| `DISK_RESERVE_BYTES` | `536870912` (512 MiB) | Free space kept: below it uploads answer 507 and `/api/ready` 503 |
| `DATA_ENCRYPTION_KEYRING_FILE` | `/app/data-secrets/keyring.json` | Keyring of encrypted values (ntfy tokens); Compose keeps it in the `data-encryption-keys` volume |

## Import and export

See [Import and export format](../reference/import-export.md).

| Variable | Default | Meaning |
| --- | --- | --- |
| `THING_IMPORT_MAX_BYTES` | `1073741824` (1 GiB) | Largest import upload |
| `THING_IMPORT_MAX_ENTRIES` | `50000` | Entries in an import ZIP |
| `THING_IMPORT_MAX_UNCOMPRESSED_BYTES` | `4294967296` (4 GiB) | What an import ZIP may unpack to, and what one import stores |
| `THING_IMPORT_MAX_JSON_BYTES` | `33554432` (32 MiB) | JSON an import parses in total |
| `THING_IMPORT_MAX_JSON_CONTAINERS` | `750000` | JSON objects and arrays an import parses |
| `THING_IMPORT_MAX_THINGS` | `20000` | Things and places in one import |
| `THING_EXPORT_RATE_PER_MINUTE` | `6` | Exports (ZIP, and CSV apart) one client may start per minute |
| `THING_EXPORT_MAX_JSON_BYTES` | `67108864` (64 MiB) | JSON one export prepares in memory; files do not count |

## Public list links

These guard the only part of the app that answers without an account (see
[Lists](../guides/lists.md)). Each counts per client (an IPv4 address or an IPv6 /64) a minute unless said otherwise;
past a limit the answer is 429 with `Retry-After`.

| Variable | Default | Meaning |
| --- | --- | --- |
| `THING_PUBLIC_LIST_RATE_PER_MINUTE` | `60` | Reads of a public list |
| `THING_PUBLIC_LIST_PHOTO_RATE_PER_MINUTE` | `1200` | Cover photos of public lists (a long list loads many at once) |
| `THING_PUBLIC_RESERVE_RATE_PER_MINUTE` | `10` | Reserving, un-reserving and restoring with a code |
| `THING_PUBLIC_RESERVE_MAX_PER_VISITOR` | `10` | Things of one list one visitor's key may hold reserved (not per minute) |
| `THING_PUBLIC_RESERVE_FAILED_CODES_PER_MINUTE` | `10` | Recovery codes that match nothing, per client and list; past it that client's codes on the list are refused for the minute |
| `THING_PUBLIC_RESERVE_FAILED_CODES_PER_LIST_PER_MINUTE` | `100` | The same from all clients together on one list; past it the list refuses restores for the minute |

## Notifications

See [Notifications](../guides/notifications.md).

| Variable | Default | Meaning |
| --- | --- | --- |
| `NTFY_ALLOWED_NETWORKS` | unset | Comma-separated CIDRs where a self-hosted ntfy may be reached (plain `http` only to an IP address inside them) |
| `NTFY_BLOCKED_NETWORKS` | unset | CIDRs refused whatever else says, such as the router inside an allowed network |
| `WEB_PUSH_VAPID_PRIVATE_KEY` | the generated key file | Overrides `/app/data-secrets/web-push-vapid.key`, created on first start |
| `WEB_PUSH_VAPID_SUBJECT` | `BROWSER_SESSION_PUBLIC_ORIGIN` | The contact push services see |

## Demo

See [Demo](../demo.md).

| Variable | Default | Meaning |
| --- | --- | --- |
| `THING_DEMO` | `0` | `1` makes the instance a public demo: one shared account, no uploads, sharing or account changes |
| `THING_DEMO_RESET_MINUTES` | `60` | How often the demo's data is reset, from midnight UTC; must divide a day and match the reset's schedule |
| `THING_DEMO_PHOTOS_DIR` | unset | A persistent directory (a mount) that `scripts.demo_photos` fills once with the devices' pictures and every reset reads; unset, the demo has no pictures |

## Workspaces

| Variable | Default | Meaning |
| --- | --- | --- |
| `THING_STARTER_CLASSES` | `1` | A new workspace starts with a few classes (Phone, Server, …); `0` for none |
