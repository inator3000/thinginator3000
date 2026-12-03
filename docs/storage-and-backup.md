# Storage, backup and restore

A Thinginator3000 install keeps its data in three places. Back up all three,
and keep `.env` with them:

| What | Where | Holds |
| --- | --- | --- |
| The database | your PostgreSQL (`DATABASE_URL`) | everything but file bytes |
| `thing-files` | host directory next to the compose file (`THING_FILES_HOST_DIR`) | photos and documents, import archives in progress |
| `data-encryption-keys` | Docker volume (`<project>_data-encryption-keys`) | `keyring.json` (decrypts stored ntfy tokens) and `web-push-vapid.key` (every device's push subscription) |
| `.env` | next to the compose file | `JWT_SECRET` among the settings: a new one signs everyone out and ends public list links |

## Backup

The database and the files are copied at different moments, so stop the app
for a consistent set, or back up live and run the
[files check](#checking-the-files-against-the-database) after a restore.
Run these from the directory with `docker-compose.yml`:

```bash
docker compose stop app

# 1. The database (custom format; pg_dump 16 or newer). The URL is DATABASE_URL
#    without "+asyncpg".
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

The keys change only when you rotate them, so a copy kept once, apart from
the database backups, is enough; a database backup without the keyring
loses every account's ntfy token (nothing else). `docker compose cp
app:/app/data-secrets/keyring.json ./keyring-backup.json` copies the keyring
alone from a running app.

## Restore

Restore onto the same release the backup came from, or a newer one (it
migrates the restored database on start). Migrations only go forward.

```bash
docker compose stop app

# 1. A new, empty database with a UTF-8 locale (see install.md), then:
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

A start against a database that has encrypted tokens but finds no keyring,
or another install's keyring, refuses and says so: restore the original
keyring rather than letting a new one be made.

To move an install to another host, back up on the old one, restore on the
new one, and point `BROWSER_SESSION_PUBLIC_ORIGIN` (and your proxy) at the new
address if it changed.

## Files

Photos and documents of Things are stored under `THING_FILES_DIR`,
`/app/thing-files` inside the container. `docker-compose.yml` bind-mounts it
from `THING_FILES_HOST_DIR`, by default `./thing-files` next to the compose
file, so the files live in a plain host directory: back it up together with
the database (see [Backup](#backup)). Files are named by generated ids
(`<workspace id>/<file id>.orig`, `.thumb` for a photo's thumbnail); the
uploaded name is kept in the database only.

The API runs as `10001:10001`. Docker creates a missing bind-mount source as
`root:root`, which is what the first start finds, so Compose starts the
image's small launcher as root with only `CHOWN`, `DAC_OVERRIDE`, `SETUID` and
`SETGID`. It hands the directory (and anything a root process left in it) to
`10001:10001` with backend-kit's descriptor-pinned handoff, which refuses
symlinks, nested mounts, hard links and special files, then drops to
`10001:10001` with no capabilities and no-new-privileges before it starts the
API. The migration commands skip the handoff. No `chown` by hand is needed.

Uploads larger than 1 MiB spool to `thing-files/.multipart-spool` instead of
the 64 MiB memory-backed `/tmp`.

Photos: JPEG, PNG, WebP or AVIF (HEIC is refused: Pillow has no decoder for
it; phones convert to JPEG when they upload), at most `THING_PHOTOS_MAX` (20)
per Thing. The original is kept as uploaded; a 480 px WebP thumbnail without
metadata (EXIF orientation applied, GPS dropped) serves lists and cards.
One photo is decoded at a time and only at thumbnail scale where the format
allows it (baseline JPEG); a PNG or progressive JPEG over 40 MP or a
WebP/AVIF over 16 MP is refused (422), so one decode stays under ~400 MiB of
the container's 1 GiB. A photo waiting for its turn holds no worker thread, so
downloads and other file work go on meanwhile. At most four uploads (photos
or documents) are read into memory and processed at once in the process; one
that waits 20 seconds for its turn answers 503 `file.uploads_busy` with
`Retry-After: 10`.
Documents: PDF, one of those images, or plain UTF-8 text, at most
`THING_DOCUMENTS_MAX` (50) per Thing. Types are judged by the bytes, never by
the name or the client's `Content-Type`. One file is at most
`THING_FILE_MAX_BYTES` (25 MiB); larger answers 413. Downloads need the API's
credentials, stay inside the caller's workspace and are served with
`X-Content-Type-Options: nosniff` and a sandboxing CSP; documents as
attachments. They are streamed from disk in 64 KiB chunks, never read into
memory whole. A photo and its thumbnail never change under their id, so the
browser keeps them (`Cache-Control: private, max-age=31536000, immutable`,
an `ETag` from the upload's SHA-256, 304 on revalidation); a document is
never kept (`private, no-store`), so a deleted one, or one of a workspace
the reader has left, is gone from a shared device at once.

The file store keeps backend-kit's free-space reserve, `DISK_RESERVE_BYTES`
(plain bytes, 512 MiB by default): below it every upload answers 507
`insufficient_storage` before a byte is written, and `/api/ready` answers
503, so a deploy onto a full disk fails its smoke. Reads keep working; freeing
space is enough to recover. Deleting a photo, a document or a Thing (its
subtree too, with `children=delete_subtree`) removes the files once the
database change has committed; an upload whose database write fails removes
the file it had written, unless the row turns out to have committed after
all (a lost answer from the database), so a row never loses its file.

### Hard-linked files from an older build

Thinginator itself never puts a hard link in `thing-files`: a split or a
duplicate copies the bytes of each photo and document. A store that a build
from before 2026-11-26 left with links (a split made then) stops the start
with `UnsafeRuntimeStorage: thing-files contains a hard-linked file`. List
them, and break each link by copying the file over itself:

```bash
sudo find thing-files -type f -links +1
sudo find thing-files -type f -links +1 -exec sh -c 'cp -p "$1" "$1.tmp" && mv "$1.tmp" "$1"' _ {} \;
```

## Checking the files against the database

The database and `thing-files` are backed up by different means at different
moments, and a crash between a file write and its commit (or a removal that
failed after one) leaves bytes no row names. After restoring either, or when
the disk fills for no visible reason, run the check by hand:

```bash
docker compose exec -u 10001:10001 app /app/backend/.venv/bin/python -m scripts.files_reconcile
```

It compares `thing-files` with the photos and documents in the database, and
`thing-files/.imports` with the imports that are not done, and lists files no
row names, rows whose file is missing, stale `.tmp`/`.part` and multipart
spool leftovers, and anything it does not recognise. It changes nothing and
exits 1 when something is listed. Add `--delete` to remove the unreferenced
files and leftovers; files younger than an hour (`--grace-hours`) are never
touched, because an upload writes its bytes before its row. A row whose file
is missing is only reported: restore that file from the backup of
`thing-files` (same path) rather than deleting the photo or document. A
missing import archive (`.imports/<workspace>/<import>.zip`) is not worth
restoring: discard that import on the import page (or
`DELETE /api/imports/<id>`); what it already imported stays.
Unrecognised entries are never deleted. The check is not scheduled anywhere;
it is an operator's tool.

## Encrypted secrets

Each account's ntfy access token is stored encrypted (AES-256-GCM, backend-kit's
envelope, prefix `thinginator:enc:v1:`), never in clear. The key is a keyring
file, `DATA_ENCRYPTION_KEYRING_FILE` (`/app/data-secrets/keyring.json`), which
`docker-compose.yml` keeps in the named volume `data-encryption-keys`. The
migration step creates it on the first start of a database that has never
stored an encrypted token. From then on the database needs that
file: a start with a missing or another installation's keyring refuses and
says to restore the original instead of making a new key.

**Back the keyring up apart from the database**, once: a database backup
without it cannot be read back (the tokens are lost, nothing else is). For
example:

```bash
docker compose cp app:/app/data-secrets/keyring.json ./keyring-backup.json
docker compose cp app:/app/data-secrets/web-push-vapid.key ./web-push-vapid-backup.key
```

The same volume holds the Web Push key, `web-push-vapid.key`, which the API's
first start creates once (backend-kit's `ensure_vapid_key_file`). Every
device's notifications are bound to it: a lost key makes each device turn
notifications on again. `WEB_PUSH_VAPID_PRIVATE_KEY` and
`WEB_PUSH_VAPID_SUBJECT` override it; the subject defaults to
`BROWSER_SESSION_PUBLIC_ORIGIN`.

To check every stored token against the keyring, read-only:

```bash
docker compose exec -u 10001:10001 app /app/backend/.venv/bin/python -m scripts.secret_storage verify
```

The same script's `add-key --offline` and `reencrypt --offline` rotate the
key with the app stopped.
