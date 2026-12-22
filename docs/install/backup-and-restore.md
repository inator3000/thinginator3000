# Backup and restore

A Thinginator3000 install keeps its data in three places. Back up all three,
and keep `.env` with them:

| What | Where | Holds |
| --- | --- | --- |
| The database | Your PostgreSQL (`DATABASE_URL`) | Everything but the files' bytes |
| `thing-files` | Host directory next to the Compose file (`THING_FILES_HOST_DIR`) | Photos and documents, and import archives in progress |
| `data-encryption-keys` | Docker volume (`<project>_data-encryption-keys`) | `keyring.json` (decrypts stored ntfy tokens) and `web-push-vapid.key` (every device's push subscription) |
| `.env` | Next to the Compose file | The settings, including `JWT_SECRET`: a new one signs everyone out and ends public list links |

## Backup

The database and the files are copied at different moments. For a
consistent set, stop the app while you copy them. You can also back up while
the app runs, and run the [files check](#checking-the-files-against-the-database)
after a restore.

Run these from the directory with `docker-compose.yml`:

```bash
docker compose stop app

# 1. The database (custom format). The URL is DATABASE_URL without "+asyncpg",
#    and with "sslmode=" where that says "ssl=".
pg_dump --format=custom --file=thinginator.dump \
  "postgresql://thinginator:secret@db.example.lan:5432/thinginator"

# 2. Photos and documents (as root: the files belong to uid 10001)
sudo tar -czf thing-files.tgz thing-files

# 3. The keyring and the Web Push key: the volume this install's app mounts
KEYS="$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/app/data-secrets"}}{{.Name}}{{end}}{{end}}' "$(docker compose ps -a -q app)")"
docker run --rm -v "$KEYS":/keys:ro \
  -v "$PWD":/backup alpine tar -czf /backup/data-encryption-keys.tgz -C /keys .

docker compose start app
```

`pg_dump` must be at least as new as the PostgreSQL server (`pg_dump --version`,
`SHOW server_version`): an older one stops with `server version mismatch`.
`pg_restore` must be at least as new as the `pg_dump` that made the file.

::: tip The keys change rarely
The keys change only when you rotate them, so one copy, kept apart from the
database backups, is enough. Without the keyring, a database backup loses
every account's ntfy token (nothing else). To copy the keyring alone from a
running app:
`docker compose cp app:/app/data-secrets/keyring.json ./keyring-backup.json`.
:::

::: details With PostgreSQL in Compose
If PostgreSQL runs beside the app
([`docker-compose.postgres.yml`](./requirements.md#no-postgresql-yet), the
setup script's default), it is reachable only
from the Compose network, so dump it inside its container:

```bash
docker compose exec -T db pg_dump -U thinginator --format=custom thinginator > thinginator.dump
```
:::

## Restore

Restore onto the same release the backup came from, or a newer one: the app
migrates the restored database on start. Migrations only go forward.

```bash
docker compose stop app

# 1. A new, empty database with a UTF-8 locale (see Requirements), then:
pg_restore --no-owner --role=thinginator --dbname \
  "postgresql://thinginator:secret@db.example.lan:5432/thinginator" thinginator.dump

# 2. The files
sudo rm -rf thing-files && sudo tar -xzf thing-files.tgz

# 3. The keys, into the volume this install's app mounts
docker compose create app
KEYS="$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/app/data-secrets"}}{{.Name}}{{end}}{{end}}' "$(docker compose ps -a -q app)")"
docker run --rm -v "$KEYS":/keys \
  -v "$PWD":/backup alpine tar -xzf /backup/data-encryption-keys.tgz -C /keys

# 4. The same .env (JWT_SECRET above all), then
docker compose up -d
docker compose exec -u 10001:10001 app /app/backend/.venv/bin/python -m scripts.files_reconcile
```

::: warning Restore the original keyring
If the database has encrypted tokens but the app finds no keyring, or another
install's keyring, it refuses to start and says so. Restore the original
keyring instead of letting a new one be made.
:::

::: details With PostgreSQL in Compose
Use this in place of step 1, with the app stopped. The database is first made
empty again, since the image created it and the app migrated it:

```bash
docker compose up -d db
docker compose exec -T db psql -U thinginator -d postgres \
  -c 'DROP DATABASE thinginator' \
  -c "CREATE DATABASE thinginator OWNER thinginator TEMPLATE template0 ENCODING 'UTF8' LOCALE 'en_US.utf8'"
docker compose exec -T db pg_restore -U thinginator --no-owner --role=thinginator \
  -d thinginator < thinginator.dump
```
:::

### Move to another host

1. Back up on the old host.
2. Restore on the new one.
3. If the address changed, point `BROWSER_SESSION_PUBLIC_ORIGIN` (and your
   proxy) at the new one.

## Files

Photos and documents are stored in a plain host directory, `./thing-files`
next to the Compose file by default (`THING_FILES_HOST_DIR`). Inside the
container it is `/app/thing-files` (`THING_FILES_DIR`). Back it up together
with the database (see [Backup](#backup)).

Files are named by generated ids (`<workspace id>/<file id>.orig`, and
`.thumb` for a photo's thumbnail). The uploaded name is kept in the database
only.

**Ownership is handled for you.** The API runs as `10001:10001`, and the app
hands the directory to that user on start, so you never need to `chown` it by
hand.

### What can be uploaded

| | Accepted | Limit |
| --- | --- | --- |
| Photos | JPEG, PNG, WebP or AVIF | `THING_PHOTOS_MAX` (20) per Thing |
| Documents | PDF, one of those images, or plain UTF-8 text | `THING_DOCUMENTS_MAX` (50) per Thing |
| Any file | | `THING_FILE_MAX_BYTES` (25 MiB); larger answers 413 |

- HEIC photos are refused (there is no decoder for it); phones convert them
  to JPEG when they upload.
- Very large photos are refused (422): a PNG or progressive JPEG over 40
  megapixels, or a WebP or AVIF over 16 megapixels.
- Types are judged by the bytes, never by the file name or the browser's
  `Content-Type`.
- The original is kept as uploaded. Lists and cards show a 480 px WebP
  thumbnail without metadata (EXIF orientation applied, GPS dropped).

### Free disk space

The app keeps a free-space reserve, `DISK_RESERVE_BYTES` (512 MiB by
default). Below it:

- every upload answers 507 `insufficient_storage` before a byte is written;
- `/api/ready` answers 503, so a deploy onto a full disk fails its smoke test.

Reading keeps working, and freeing space is enough to recover.

::: details How the file store works
- **Startup.** Docker creates a missing bind-mount source as `root:root`, so
  Compose starts the image's small launcher as root with only `CHOWN`,
  `DAC_OVERRIDE`, `SETUID` and `SETGID`. It hands the directory (and anything
  a root process left in it) to `10001:10001` with backend-kit's
  descriptor-pinned handoff, which refuses symlinks, nested mounts, hard
  links and special files. It then drops to `10001:10001` with no
  capabilities and no-new-privileges before it starts the API. The migration
  commands skip the handoff.
- **Uploads.** Uploads larger than 1 MiB spool to `thing-files/.multipart-spool`
  instead of the memory-backed `/tmp`. At most four uploads are processed at
  once; one that waits 20 seconds for its turn answers 503
  `file.uploads_busy` with `Retry-After: 10`. One photo is decoded at a time,
  and only at thumbnail scale where the format allows it, which keeps a
  decode well inside the container's 1 GiB.
- **Downloads** need the API's credentials, stay inside the caller's
  workspace and are served with `X-Content-Type-Options: nosniff` and a
  sandboxing CSP; documents as attachments. A photo and its thumbnail never
  change under their id, so the browser keeps them
  (`Cache-Control: private, max-age=31536000, immutable`, with an `ETag`). A
  document is never cached (`private, no-store`), so a deleted one is gone
  from a shared device at once.
- **Deleting** a photo, a document or a Thing removes the files once the
  database change has committed. An upload whose database write fails
  removes the file it wrote, unless the row committed after all, so a row
  never loses its file.
:::

### Hard-linked files from an older build

Thinginator itself never puts a hard link in `thing-files`: a split or a
duplicate copies the bytes of each photo and document. A store that a build
from before 2026-11-26 left with links (a split made then) stops the start
with `UnsafeRuntimeStorage: thing-files contains a hard-linked file`.

To fix it, list the linked files, then break each link by copying the file
over itself:

```bash
sudo find thing-files -type f -links +1
sudo find thing-files -type f -links +1 -exec sh -c 'cp -p "$1" "$1.tmp" && mv "$1.tmp" "$1"' _ {} \;
```

## Checking the files against the database

The database and `thing-files` are backed up separately, at different
moments, and a crash between a file write and its commit can leave bytes that
no row names. Run this check after restoring either, or when the disk fills
for no visible reason:

```bash
docker compose exec -u 10001:10001 app /app/backend/.venv/bin/python -m scripts.files_reconcile
```

It compares `thing-files` with the photos and documents in the database, and
`thing-files/.imports` with the imports that are not finished. It lists:

- files no row names;
- rows whose file is missing;
- stale `.tmp`/`.part` files and upload spool leftovers;
- anything it does not recognise.

It changes nothing, and exits 1 when it lists something.

**To clean up**, add `--delete`: it removes the unreferenced files and
leftovers. Files younger than an hour (`--grace-hours`) are never touched,
because an upload writes its bytes before its row. Unrecognised entries are
never deleted.

If the database names no photo or document while `thing-files` holds some,
none of them is deleted and the command exits 2: that looks like a database
that is not restored yet. Check `DATABASE_URL`. Import archives alone are no
such sign: once every import is done, `--delete` removes the old ones.

**A row whose file is missing** is only reported. Restore that file from the
backup of `thing-files` (same path) rather than deleting the photo or
document. A missing import archive (`.imports/<workspace>/<import>.zip`) is
not worth restoring: discard that import in the import dialog (or
`DELETE /api/imports/<id>`); what it already imported stays.

The check is not scheduled anywhere: run it by hand when you need it.

## Encrypted secrets

Each account's ntfy access token is stored encrypted, never in clear. The key
is a keyring file, `/app/data-secrets/keyring.json`
(`DATA_ENCRYPTION_KEYRING_FILE`), which `docker-compose.yml` keeps in the
named volume `data-encryption-keys`. It is created on the first start of a
database that has never stored an encrypted token. From then on, the database
needs that file.

The same volume holds the Web Push key, `web-push-vapid.key`, created once on
the API's first start. Every device's notifications are bound to it: with a
lost key, each device has to turn notifications on again.

::: warning Back up the keys apart from the database
Do it once. A database backup without the keyring can't be read back (the
tokens are lost, nothing else is).

```bash
docker compose cp app:/app/data-secrets/keyring.json ./keyring-backup.json
docker compose cp app:/app/data-secrets/web-push-vapid.key ./web-push-vapid-backup.key
```
:::

To check every stored token against the keyring (read-only):

```bash
docker compose exec -u 10001:10001 app /app/backend/.venv/bin/python -m scripts.secret_storage verify
```

The same script's `add-key --offline` and `reencrypt --offline` rotate the key
with the app stopped.

::: details Encryption details
Tokens are encrypted with AES-256-GCM in backend-kit's envelope, with the
prefix `thinginator:enc:v1:`. `WEB_PUSH_VAPID_PRIVATE_KEY` and
`WEB_PUSH_VAPID_SUBJECT` override the Web Push key and its subject; the
subject defaults to `BROWSER_SESSION_PUBLIC_ORIGIN`.
:::
