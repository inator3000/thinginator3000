# Thinginator3000

A household inventory: the things you own, where they are, and what they
belong to. The application is a FastAPI backend with a Vue 3 SPA.

- **Things inside things, without limit.** Rooms, shelves and boxes are
  Things marked as places, so where a thing is reads as its path from the top
  (Garage › Rack › eva-02). A move that would make a loop is refused; deleting
  a Thing that holds others asks whether they move up or go with it.
- **Classes and slots.** A class (Server, Phone, Camera) gives its Things
  fields and slots, such as a server's RAM or PSU, with how many it needs and
  holds; the dashboard lists what is missing. The built-in Details and
  Purchase & warranty blocks can be hidden or given fields of their own.
- **Photos and documents** for every Thing (manuals, receipts, warranty
  cards), kept on disk next to the app (see "Storage").
- **Purchase and warranty:** price and currency (each workspace has a
  default), warranties ending soon, and what everything inside a place cost.
- **Search** by name, maker, model, serial number, label number or a class
  field's value, in any case and any alphabet, and a query language on top:
  `class:server !server.motherboard`, `gpu.vram>=12`, `tag:lab OR place:garage`
  ([`docs/thing-query.md`](docs/thing-query.md)).
- **Labels** with QR codes, on a label maker's roll or A4 sheets, or straight
  to a Niimbot label printer over Bluetooth from Chrome or Edge
  ([`docs/niimbot.md`](docs/niimbot.md)).
- **History** of what happened to each Thing, **Wanted** and **Gone**
  (sold, given, thrown) next to what you own, and **import from Homebox**.
- **Workspaces** shared by invite, and API tokens for scripts.

## Self-hosted

Changes that matter to people who run their own Thinginator3000 are in
[`CHANGELOG.md`](CHANGELOG.md); read the new version's section before any
upgrade, and back up the database.

### Requirements

- **PostgreSQL is yours.** No Compose file here runs a database: create an
  empty database owned by its own role on PostgreSQL 16 or newer, and point
  `DATABASE_URL` at it. Releases are tested against PostgreSQL 18, the version
  production runs. The database must fold case beyond ASCII (a UTF-8 locale
  such as `en_US.utf8`, the `postgres` image's default): search matches a
  manufacturer, model or serial number such as "леново" to "Леново" through
  it. The app refuses to migrate or start on a database created with the `C`
  or `POSIX` locale and says so. An install already on such a database:
  dump it, create the database again with a UTF-8 locale
  (`CREATE DATABASE … TEMPLATE template0 ENCODING 'UTF8' LOCALE 'en_US.utf8'`), restore the
  dump, then update.
- Docker with Compose v2, and a reverse proxy in front of the app for HTTPS
  (see "Self-hosted network boundary").

### Setup

Copy `.env.example` to `.env`, replace every placeholder (`JWT_SECRET` needs at
least 32 bytes, or the app refuses to start), and expose read-only package
credentials while building:

```bash
export REGISTRY_USER=your-gitea-user
export REGISTRY_PASSWORD=your-package-read-token
docker compose -f docker-compose.yml -f docker-compose.build.yml build
docker compose up -d
```

The first account is the admin, and registers with a setup code you choose.
Against an empty database the app refuses to start until `BOOTSTRAP_CODE` is
set (in `.env`, like any secret; pick one with `openssl rand -hex 16`):

```text
no users yet: set BOOTSTRAP_CODE in the environment to the code the first account registers with
```

Open the Register page: it asks for the setup code instead of an invite.
Register, then remove `BOOTSTRAP_CODE` (once an account exists it is ignored,
and the app logs one warning while it is still set). Neither the code nor a
setup link is ever written to the logs.

Everything else is in Settings → Admin (admins only): the accounts (make or
remove an admin, reset a password with a one-time link, disable or enable),
the registration mode (invite only, open, closed) and who may create invites.
An invite lasts `INVITE_TTL_DAYS` days (7 when unset; set in the
environment, not in Settings). Invites read `THING-XXXX-XXXX-XXXX` and are
stored only as hashes: a code is shown once, when it is made.

The default `docker-compose.yml` is runtime-only; source builds explicitly add
`docker-compose.build.yml`. For a combined build and startup, use:

```bash
docker compose -f docker-compose.yml -f docker-compose.build.yml up -d --build
```

Ordinary `docker compose logs` and `ps` need only the runtime configuration, not
package-registry credentials or build metadata. An update is a rebuild of the
new source with the same two commands.

With `AUTO_MIGRATE` unset, the app waits for PostgreSQL, acquires a stable
database-scoped advisory lock, applies `alembic upgrade head`, validates the
head schema, and then starts the API. Concurrent app starts cannot migrate in
parallel, and a failed migration prevents the new API from starting.

Migrations only go forward. To roll back an update, stop the app, restore the
database backup taken before it (and the files, see Storage), and start the
earlier version; do not run `alembic downgrade` on a database with data.
Below `0030_dashboards_v2` a downgrade deletes every dashboard but each
workspace's first shared one, and on that one every chart, every group but the
first and every search not made from a list card. On a database with
workspaces that downgrade refuses and changes nothing;
`THING_DOWNGRADE_DELETES_DASHBOARDS=1` lets it run (with a warning in the log)
where the loss is meant, such as a scratch database.

Browser sign-in keeps access tokens in memory and refresh sessions in
host-only HttpOnly cookies. `BROWSER_SESSION_PUBLIC_ORIGIN` is required: set it
to the exact origin browsers use (for example `https://things.example.com`); the
app refuses to start without it. HTTPS and `Secure` cookies are the default. A
plain-HTTP local/LAN install must set both the exact public origin and the
explicit acknowledgement:

```dotenv
BROWSER_SESSION_PUBLIC_ORIGIN=http://192.168.1.20:8000
BROWSER_SESSION_ALLOW_INSECURE=1
```

Public HTTP origins are rejected at startup; only local/LAN hosts are accepted
in this mode. `HttpOnly`, `SameSite=Strict`, rotation, replay detection, and
server-side revocation stay enabled.

Creating an API token (`POST /api/tokens`, a signed-in session only) takes
`name`, `expiresIn` (`"<n>d"`, `"<n>y"` or `"never"`; 90 days when left out) and
an optional `workspaceId`: the workspace the token acts in, which the account
must be a member of (404 `workspace_not_found` otherwise); without it, the
request's workspace. No password is asked (an account that signs in through
OIDC has none; a `currentPassword` an older script sends is ignored).
`GET /api/tokens` lists the account's tokens of every workspace it is in, each
with its `workspace_id`.

Optional settings, listed with their defaults at the end of `.env.example`:
Swagger UI at `/docs` and ReDoc at `/redoc` are on; `ENABLE_API_DOCS=0`
turns them off (`/openapi.json` is always served). `DB_POOL_SIZE` (5) and
`DB_MAX_OVERFLOW` (5) size the app's database pool;
`DB_STATEMENT_TIMEOUT_SECONDS` (30) and
`DB_IDLE_IN_TRANSACTION_TIMEOUT_SECONDS` (60) let PostgreSQL cancel a longer
statement and end a session left idle inside a transaction; `0` leaves
PostgreSQL's own setting (no limit by default).

## Single sign-on (OpenID Connect)

Thinginator can sign people in with an OpenID Connect provider, Authentik
first. It is off until `OIDC_ISSUER` and `OIDC_CLIENT_ID` are set. All of it is
configured in the environment (`.env`); Settings → Registration → Single
sign-on only shows the settings and has a **Test** button.

| variable | default | meaning |
|---|---|---|
| `OIDC_ISSUER` | unset | the provider's issuer URL, `https://` only, exactly as its discovery document names it |
| `OIDC_CLIENT_ID` | unset | the client ID at the provider |
| `OIDC_CLIENT_SECRET` | unset | the client secret; unset makes a public client (PKCE only). Never stored or shown |
| `OIDC_BUTTON_LABEL` | `SSO` | the provider's name on the login button: "Sign in with Authentik" |
| `OIDC_ENABLED` | `on` once configured | `off` hides the button and keeps the other values |
| `OIDC_AUTO_REGISTER` | `off` | `on` makes an account on the first sign-in of an identity nobody has linked |
| `PASSWORD_LOGIN` | `on` | `off` turns password sign-in off for everyone, but only once an admin has linked their own account |
| `PASSWORD_LOGIN_BREAK_GLASS` | `off` | emergency only, see below |
| `OIDC_SYNC_PICTURE` | `on` | the provider's picture becomes your avatar when you sign in, unless you uploaded one; `off` turns this off |
| `OIDC_PICTURE_ALLOWED_NETWORKS` | unset | networks the picture may come from besides the internet, e.g. `192.168.1.0/24` when the provider runs on your LAN |
| `OIDC_LOGOUT_AT_PROVIDER` | `on` | signing out of a single sign-on session also signs out at the provider (its "You've logged out" page); `off` signs out of Thinginator only |
| `OIDC_SYNC_EMAIL` | `off` | `on` copies the provider's verified e-mail to the account at each sign-in, unless another account has it |
| `OIDC_GROUPS_CLAIM` | `groups` | the ID token claim that lists the user's groups |
| `OIDC_ADMIN_GROUPS` | unset | comma-separated groups: at each single sign-on, a member is an admin and a non-member is not (see below) |
| `OIDC_ALLOWED_GROUPS` | unset | comma-separated groups: a single sign-on outside them is refused (see below) |

If a value cannot be used, the app does not start, and the log names the
variable.

In Authentik:

1. Go to *Applications → Providers → Create → OAuth2/OpenID Provider*. Set:
   - Client type: *Confidential*.
   - Redirect URI (strict): `https://<your origin>/api/auth/oidc/sso/callback`,
     the one the admin page shows.
   - **Signing Key: pick one.** The built-in self-signed certificate is enough.
     Without a key, Authentik signs ID tokens with HS256, and Thinginator
     refuses those (it accepts only RS*, PS*, ES* and EdDSA). Test then says
     "pick a signing key in the provider".
2. Go to *Applications → Create*, pick that provider, and bind the users or
   groups who may sign in.
3. Copy the provider's *OpenID Configuration Issuer* into `OIDC_ISSUER`, and
   its client ID and secret into `OIDC_CLIENT_ID` and `OIDC_CLIENT_SECRET`.
   Set `OIDC_BUTTON_LABEL=Authentik`, then restart.
4. As an admin, open Settings → Registration → Single sign-on and press
   **Test**.
5. Then go to Settings → Account → Link. This asks for your current password.
6. Signing out at Authentik too (on by default): leave the provider's
   *Post logout redirect URIs* **empty** (a registered one makes Authentik
   demand an ID token Thinginator does not keep), and set the application's
   *Launch URL* to `https://<your origin>/login` (its "Log back into" button).
7. Optional, so Authentik can end Thinginator sessions (sign-out at
   Authentik, a deleted session, a deactivated user): on the provider set
   *Logout URI* `https://<your origin>/api/auth/oidc/sso/backchannel-logout`
   and *Logout Method* **Back-channel** (Authentik 2025.8 or later).

**Roles from Authentik's groups.** Authentik sends the user's group names in
`groups` with the `profile` scope. With `OIDC_ADMIN_GROUPS` set, every
single sign-on makes the admin role match the groups exactly, also for the
last admin; a password sign-in never changes a role, so keep one
password-only admin if Authentik should not be able to take every admin
away. A token without the groups claim changes nothing (the log warns), and
each change is logged with the groups seen. With `OIDC_ALLOWED_GROUPS` set,
a single sign-on outside them, or without the groups claim, is refused at
the login page; list the admin groups there too. Unsetting
`OIDC_ADMIN_GROUPS` stops the syncing but gives no role back: another admin
gives it in Settings → Users, and with no admin left only the database can
(`UPDATE users SET is_admin = true WHERE username = '<name>';`).

Accounts are matched by the provider's subject only, never by e-mail.

The provider's picture: when the provider sends one (`picture`), it becomes
the account's avatar at sign-in, unless the account has a picture someone
uploaded; that one is never replaced, and removing it brings the provider's
picture back at the next sign-in. Thinginator fetches it itself, from
`https://` addresses on the internet only (or the networks in
`OIDC_PICTURE_ALLOWED_NETWORKS`), at most 5 MB and 5 seconds; if that fails,
the sign-in goes on and the log says why. Authentik sends the picture from
its Avatars setting (System → Settings, `gravatar,initials` by default):

- A Gravatar is used when the e-mail address has one. Without one, the
  account keeps its initials (Gravatar's default image is never used), and
  Gravatar is asked again the next day (UTC).
- Authentik's generated initials (an SVG picture) are never used: the app
  shows its own initials without a picture.
- A picture sent inline (`data:` PNG, JPEG, WebP or GIF) is used without a
  download, checked like any other (a GIF becomes its first frame).
- A picture uploaded into Authentik (for example a File field kept in a
  user attribute and sent as `picture` by a `profile` scope mapping) comes
  inline inside the sign-in token. Pictures up to about 550 KB work. A
  larger one makes the token too large: the sign-in fails, the login page
  says Authentik's answer could not be verified, and the log says the ID
  token is larger than 1048576 bytes.

An account made with `OIDC_AUTO_REGISTER=on` has no password. Its username
comes from `preferred_username`:

- Cyrillic is transliterated with Ukraine's national system ("Юлія Їжак" →
  `yuliia-yizhak`).
- It is cut to 64 characters, and `-2`, `-3` and so on are added when the
  name is taken.

Once an account is linked, its owner can remove its password in Settings →
Account. An admin's reset code gives the account a password again.

**Break-glass (emergency only).** If the provider is down while
`PASSWORD_LOGIN=off`:

1. Set `PASSWORD_LOGIN_BREAK_GLASS=1` and restart.
2. Sign in as an admin with your password.
3. Remove the variable and restart again.

The variable lets only admins in. Each use is logged.

## Storage

Photos and documents of Things are stored under `THING_FILES_DIR`,
`/app/thing-files` inside the container. `docker-compose.yml` bind-mounts it
from `THING_FILES_HOST_DIR`, by default `./thing-files` next to the compose
file, so the files live in a plain host directory: back it up together with
the database. Files are named by generated ids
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
Thinginator itself never puts a hard link there: a split or a duplicate
copies the bytes of each photo and document. A store an earlier build left
with links (a split before 2026-11-26) stops the start with
`UnsafeRuntimeStorage: thing-files contains a hard-linked file`;
`find thing-files -type f -links +1` lists them, and copying each over
itself (`cp -p "$f" "$f.tmp" && mv "$f.tmp" "$f"`) breaks the link.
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

### Checking the files against the database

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

### Encrypted secrets

Each account's ntfy access token is stored encrypted (AES-256-GCM, backend-kit's
envelope, prefix `thinginator:enc:v1:`), never in clear. The key is a keyring
file, `DATA_ENCRYPTION_KEYRING_FILE` (`/app/data-secrets/keyring.json`), which
`docker-compose.yml` keeps in the named volume `data-encryption-keys`. The
migration step creates it on the first start of a database that has never
stored an encrypted token, and migration `0037_encrypted_ntfy_tokens`
encrypts the tokens stored before it. From then on the database needs that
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

`python -m scripts.secret_storage verify` (inside the container) checks every
stored token against the keyring, read-only; `add-key --offline` and
`reencrypt --offline` rotate the key with the app stopped.

### ntfy on your own network

Topic URLs reach public addresses only, over https. For a self-hosted ntfy on
a private network, name the network in `.env`:

```dotenv
NTFY_ALLOWED_NETWORKS=192.168.1.0/24
# optional: refused even inside it
# NTFY_BLOCKED_NETWORKS=192.168.1.1/32
```

Plain http is accepted only to an IP address inside a listed network
(`http://192.168.1.20/things`); a name needs https. Loopback is reachable only
when `127.0.0.0/8` or `::1` is listed, cloud metadata addresses never, and
IPv4-mapped or NAT64 IPv6 addresses count as the IPv4 address they carry. An
invalid entry stops the start with a message naming the variable.

## Import from Homebox

Settings → General → Contents → Import → Homebox export (.zip) takes
Homebox's collection export (Homebox 0.27: Tools → Export, a ZIP with
`manifest.json` schema version 1); "Import from a file" on an empty Things
page and in the Add thing dialog (from Things, the dashboard, Places or a
label's page; not "Add inside") opens the same import. Only the workspace's
owners see Import. The import runs on the server: closing the dialog leaves
it running, and Import opens again on an import that is not finished. The upload is the ZIP itself as the request body
(`POST /api/imports/homebox`, `application/zip`), streamed to
`thing-files/.imports/<workspace id>/<import id>.zip` under the same disk
reserve as the files; at most `THING_IMPORT_MAX_BYTES` (1 GiB, 413 above).
The archive is never extracted: only the export's own entries are read, each
with a bounded read, other names (`../`, other folders) are ignored, and an
archive with more than `THING_IMPORT_MAX_ENTRIES` (20,000) entries or more
than `THING_IMPORT_MAX_UNCOMPRESSED_BYTES` (4 GiB) unpacked is refused (413).
The entries are counted in the ZIP's central directory before the archive is
indexed, so one of a million empty entries costs a read of its directory, not
the memory of indexing it.
The export's JSON files are parsed whole, which costs up to ~25 times their
size in memory, so together they may hold at most
`THING_IMPORT_MAX_JSON_BYTES` (16 MiB, some 10,000 Homebox items) and
`THING_IMPORT_MAX_JSON_CONTAINERS` (100,000 objects and arrays), counted
before parsing, and at most `THING_IMPORT_MAX_THINGS` (20,000) items and
locations (413 `import.export_too_complex`). Every such refusal names the
limit it passed in `params.limit` and says what to do: import the export in
parts, or raise that limit on the server. One export is read at a time
(the upload through its preview, the worker while it parses); a parse peaks
under ~200 MiB and what a run keeps of it is some tens of MiB. An upload that
waits more than 30 seconds for its turn is refused with 503 `import.busy` and
`Retry-After: 60` (its archive is removed; upload it again).

The upload answers a preview (places, things, photos, documents, tags,
maintenance entries, asset ids already taken, Things an earlier run already
imported, warnings); nothing is imported until the owner starts it. The app's
background worker then imports one Thing per transaction (the lease on the
import is extended before each of its files, so a slow Thing is not taken
over), with its tags, photos (through the upload pipeline's checks and
thumbnails), documents, history and the import's progress; a crash or a deploy
mid-run leaves whole Things only, and the next attempt carries on with the
Things no attempt has handled yet (imported or skipped), each counted once.
Each Thing records its Homebox id, so importing the same export
again adds nothing. After the last Thing the tags get Homebox's tree (each
under the tag Homebox put it under, `tag_children`), icons (the kit's icon
that draws the same thing; one with no match is left out with a warning) and
colours (the nearest of the app's named colours), only where a tag has none
yet; a tag no imported Thing carries and none sits under is not made. A file that is not what it claims is skipped with a
warning. An attachment listed more than once is imported once, with the first
Thing that lists it, and an import stores at most
`THING_IMPORT_MAX_UNCOMPRESSED_BYTES` (originals and thumbnails,
`result.stored_bytes`): a file beyond that is skipped with a warning. A Thing
whose asset id is taken gets the next free number above the export's own
(default) or is skipped (its contents go to the nearest imported place above).
Mapping: locations are places, the parent link is kept, archived or sold
Things are `gone`, prices are in the currency picked at the start (the
workspace's default when none is picked), and what Thinginator has no field for
(description, warranty details, lifetime warranty, insured, the sale, custom
fields) goes into the notes; maintenance entries become the Thing's
maintenance entries (done on their completed date, else planned for their
scheduled date; cost in the import's currency; at most 500 a Thing).
Workspaces that imported from Homebox before maintenance entries existed got
each one as a `maintenance` history entry: migration `0014_maintenance_records`
turns those into maintenance entries (a done one keeps no planned day: the
history entry had none) and leaves only those whose Thing is gone. A
Thinginator export made before it still carries them as history; its import
turns them into entries by the same rules. Values beyond a Thing's own bounds (quantity up to 1,000,000,
200-character names and details, 20,000-character notes, 32 tags) are clamped
to them with a warning, so every imported Thing can be edited and saved as it
is.

A reverse proxy in front must accept the upload's size: Nginx Proxy Manager's
default `client_max_body_size` is 2000m, enough for the 1 GiB limit.

## Export

⋮ → Export on a Thing's page exports it with everything inside it (or, with
"Without what's inside", alone: `GET /api/things/<id>/export?contents=false`);
Settings → General → Contents → Export, the whole workspace (`GET /api/export`);
Export in the Things page's selection bar, the Things picked (`POST
/api/things:export` with `{ids, contents, hide_outside_names}`, up to 200, no
lists; one the workspace does not have fails it, 404). For the
workspace's owners and editors, at most `THING_EXPORT_RATE_PER_MINUTE` (6) per
client (429 with `Retry-After`). The answer is a ZIP:

- `manifest.json`: `format` (`thinginator-export`), `version` (4), `export_id`,
  `exported_at`, `app_version`, `default_currency`.
- `things.json`: `classes` (those the exported Things carry, in the whole
  workspace's export those its lists name too, and those their slots accept: name, description, fields with type, unit, required, slot
  limits), `builtin` (the workspace's hidden built-in fields and custom fields)
  and `things`, parents before what they hold: status, quantity, maker, model,
  serial number, purchase, warranty, notes, tags, asset id, classes and values,
  slot and slot limits, which built-in blocks show, photos (the cover first),
  documents, repeating maintenance (`maintenance_series`, since version 3:
  each an `id` of the export's own (`s1`), title, notes, cost and currency,
  `every` with its `unit`, `anchor` and `starts_on`), maintenance entries
  (`maintenance`: title, notes, cost and currency, `scheduled_on`, `done_on`,
  since version 3 `skipped_on` and the `series` it belongs to; an export made
  before maintenance existed has none, one before version 3 only one-off
  entries, and both import as before), purchases (`purchases`: each time
  it was bought, in the order recorded, with `purchased_at`, `vendor`, `link`,
  `quantity`, `total` and `currency`, its receipt not named; the Thing's own
  purchase fields are the latest one, and an export without `purchases` makes
  them its one purchase; an import adds nothing to the quantity) and history.
  Since version 4, `tags`:
  the Things' tags and every tag above one, parents first, each with `name`
  and, when it has them, `parent` (the tag it sits under, by name), `icon` and
  `color`; an import fills them in only where a tag of that name here has
  none, and an older export's tags come in at the top as before.
- `lists.json` (the whole workspace's export only, since version 2): `lists`,
  by name, each with `name`, `kind`, `view`, `columns`, `sort` and, when set,
  `sort_field`, `direction` and `description` (plain text, at most 2000
  characters; an export without one imports as before). A dynamic list adds its search and filters as
  saved (`q`, `status`, `tag`, and `place`: the place's export id, `null` for a
  place deleted since, which finds nothing); a static one its `items` in its own
  order, each a `thing` (`t3`) with its `note`. Columns, sort fields and the
  search name class fields by their names as stored (`server.ram`).
- `files/`: each photo's and document's bytes as uploaded. Thumbnails are made
  again on import.
- `missing.json`, last and only when there is one: `files`, the entries
  `things.json` names that the ZIP does not hold, because the file was deleted
  while the export was being written. An import skips them with a warning.

Things, classes and fields name each other by ids that mean something in that
export only (`t1`, `c1`, `f1`). No row id, workspace, user, email or token is
in it; history entries keep their names and values without the ids.

### CSV for a spreadsheet

Export CSV in the Things page's list menu (the list's name at the head of
the results, while the list finds something) writes every Thing it finds,
with its search and order (`GET /api/things.csv`, the parameters of
`GET /api/things` without `limit` and `cursor`, plus `columns`); Export → Export
CSV in the selection bar, the Things picked in their order (`POST
/api/things.csv` with `{ids, columns}`, up to 200); ⋮ → Export inside as CSV on
a Thing that holds others, everything inside it at any depth with a last row per
currency of what the owned ones cost (`GET /api/things.csv?within=<id>&totals=true`,
404 for a Thing the workspace does not have; the bill of materials).

`columns` are the Things table's own, in its order (`name`, `class`, `place`,
`status`, `quantity`, `maker`, `model`, `serial`, `price`, `bought`, `warranty`,
`added`, or a class field as the search names it, `server.ram`; at most 40,
422 `thing.columns_invalid` otherwise); the app sends the ones the table shows.
Every row starts with its label number and also has its place (`Place`, the
places above it joined by an ASCII ` / `: `House / Rack`), status, quantity,
price with its total (price × quantity) and currency, purchase date and
warranty end; one of those the workspace hides only when asked for. A class
field's header names its class and unit (`Server · RAM (GB)`). Dates are ISO
(`2026-01-02`), prices plain numbers (`100.50`); a price that names no currency
is in the workspace's.

The file is UTF-8 with a byte order mark (Excel opens Cyrillic as it is),
RFC 4180 (commas, double quotes doubled, CRLF), and a cell that starts with
`=`, `+`, `-` or `@` and is not a plain number gets a leading `'`, so no
spreadsheet runs it as a formula. It is sent as it is read, 200 Things at a
time, each page in a transaction of its own closed before it is sent: the file
is no snapshot. A Thing is in it at most once; one whose place in the order
moves back past a page already sent while the file is read (renamed, under the
name sort) is left out, of the totals too. The same
owners and editors as the ZIP, at most `THING_EXPORT_RATE_PER_MINUTE` (6) per
client, counted apart from the ZIP's.

A Thing's export (`/api/things/<id>/export`) carries no lists: a list is the
workspace's, and a part of it would hold Things that are not in the export.

A list's public link and its reservations stay where they were made: neither
the link, nor who reserved what, nor whether the link takes reservations is
in the export. A static list comes in with reservations `off`; its owners
share it again, and turn reservations on, where it is imported.

The body is written as it is sent (a ZIP without seeking), a chunk of a file at
a time: a 64 MiB export of 310 Things and 40 photos adds about 3 MiB to the
server's memory. Only the JSON is read ahead, one export at a time (another one
waiting more than 30 seconds gets 503 `export.busy`), from one snapshot of the
database, and no transaction stays open while a client reads. That JSON is held
in memory until it is compressed, so it may be at most
`THING_EXPORT_MAX_JSON_BYTES` (64 MiB); more is
refused before the first byte with 413 `export.too_large`, whose message says to
export a part (a place with what it holds, or the Things picked) or raise the
limit. Files count for nothing there, and neither do the import's limits: a
backup of a workspace larger than one import takes is still written, and a
Thing whose files pass `THING_IMPORT_MAX_BYTES` still exports. Such an archive
is refused by an import with the limit it passes named (`params.limit`, e.g.
`THING_IMPORT_MAX_JSON_CONTAINERS`) and what to do: import it in parts, or raise
that limit on the server that imports it. The browser
collects the download before saving it, so a very large one on a phone may run
out of its memory: export it from a computer, or in parts.

## Import of a Thinginator export

Settings → General → Contents → Import → Thinginator export (.zip) takes what an Export made,
in this or another Thinginator, through the same pipeline as a Homebox export:
owners only, streamed upload (`POST /api/imports/thinginator`), never extracted,
the same limits (`THING_IMPORT_MAX_*`), a preview before anything happens, a
background run of one transaction per Thing that survives a restart and can be
closed. It may come from anyone, so everything in it is checked again: ids must
be this format's, texts lose NUL and lone surrogates and are cut to a Thing's
bounds, and each photo is decoded again through the upload pipeline. A file that
fails is skipped with a warning; a format `version` above 3 is refused with 422
`import.unsupported_version`. A version 1 export has no lists and imports as
before (a `lists.json` in one is not read).

The preview adds the classes: one with the same name and the same fields (name
and type in any case, unit to the letter, in any order) is used as it is, any other is created, with
a number after its name (`Server (2)`) when that name is taken by a class with
other fields, or by one whose name the search reads the same (`Node js box`
beside `Node.js box`). A unit counts because `32 GB` must not read `32 MB`, nor `5 mW` read
`5 MW`, so `gb` is not `GB` and a field with no unit is not one with a unit.

The built-in classes are the workspace's own, so a part of another one changes
little: into a workspace with Things, an export brings only the custom fields
its Things hold a value in, not required, and none of its hidden fields. A
workspace with no Things yet takes the fields it does not have as they are, and
the hidden fields too if it never changed that block, like a move. Custom fields
match per field, by the same rule, and the preview names what the import changes.

A slot keeps its Thing while the parent carries the class and the slot has room;
otherwise the Thing still comes, outside the slot, with a warning. Asset ids
already taken go to the next free numbers; a Thing that had none stays without
one.

`destination_id` on start (Put it in) is where the top-level Things go; the top
level by default. Their history comes as it was, on its dates, plus one
`imported` entry; its maintenance entries come as they were (at most 500 a
Thing; a cost whose currency cannot be read takes the export's default
currency, with a warning that a detail was left out). Every Thing records the export it came from
(`thinginator:<export_id>:<its id there>`), so importing the same export again
adds nothing and makes no new classes. Currency stays what the export says; run
tags work as for Homebox.

Lists come last, all in one transaction once every Thing is in; the preview
says how many (`counts.lists`), the result how many were made and found
(`lists_created`, `lists_matched`). A static list's Things are the ones this
import made, or an earlier import of the same export; an item whose Thing is
not in the archive is left out with a preview warning (`list_item_missing`),
and one whose Thing was not imported (skipped for its asset id) with a warning
of the run. A dynamic list's place filter points at the imported place; one
whose place is not here finds nothing, as it did there. A class the import
brings under another name (`Server (2)`) is named by that name in the lists'
searches, columns and sorts (`class:server_2`, `server_2.ram`), with a warning,
so a list finds the imported Things and not the workspace's own class of the
old name; a search that would no longer fit in 500 characters stays as it
was. Names follow the
classes' rule: a list of the same name (in any case) and the same settings —
for a static one the same Things in the same order with the same notes — is
that list and stays as it is; any other comes with a number after its name
(`Wishlist (2)`), so a run that carries on, or the same export imported again,
makes no list twice. A workspace holds at most 100 lists: past that a list is
left out with a warning. What is in `lists.json` is checked like the rest:
names, searches, tags and notes lose NUL and lone surrogates, become one line
and are cut to a list's bounds; a view, column, sort or status the API would
refuse is left out (a sort becomes the list's default) with a warning; unknown
fields are ignored; a list without a kind or a name, a second one of the same
name and those past 100 are left out, and so are items named twice or past 500
on a list.

A 64 MiB export of 310 Things with 40 photos took 0.4 s to upload and preview and
14 s to import (with thumbnails), the server's peak at 121 MiB.

## Demo instance

`THING_DEMO=1` makes an instance a public demo, open to anyone through one
shared account; it is off by default, and a value other than `0` or `1` stops
the app at startup. With it on:

- every page, the sign-in page too, says "Demo — data resets every hour;
  don't enter anything private" and the time of the next reset;
- the sign-in page has a **Try the demo** button and names the shared account
  (`demo`, password `thinginator3000`); there is no sign-up;
- the server refuses uploads (photos, documents, Homebox and Thinginator
  imports, account and workspace pictures), changes to the account (sign-up,
  password, email, picture, linked sign-ins, its sessions list, signing out
  other devices), invites and members, new API tokens, deleting a workspace
  and the instance's administration, each with 403 `demo.disabled`, a message
  and `params.feature` (`uploads`, `account`, `sharing`, `tokens`,
  `workspace_delete`, `admin`, `outgoing`). The app's controls for them are off
  and say why; the server is the guard;
- notifications reach the bell only: no Web Push, no ntfy, and their test
  routes are refused;
- everything else works as it does anywhere.

`GET /api/demo` (no sign-in) says whether the instance is a demo, and then
`reset_minutes`, `next_reset_at`, `username` and `password`.
`THING_DEMO_RESET_MINUTES` (60) is how often the data is reset, counted from
midnight UTC; it must divide a day (30, 60, 120, …), and the reset's schedule
must match it.

### The demo's data and its reset

```bash
docker compose exec -u 10001:10001 app /app/backend/.venv/bin/python -m scripts.demo_reset
```

deletes every row of the app's tables (accounts, sessions and Things alike:
visitors are signed out and sign in again), makes the shared account with its
workspace, and loads the seed, `backend/scripts/demo/seed.json`, through the
app's own API, so the seed obeys every rule the app checks. It takes about
half a minute, during which the account takes no sign-in (it gets its public
password once the seed is in; a load that fails leaves it closed, and the
command exits non-zero); meanwhile **Try the demo** says "The demo is being
reset; try again in a minute". It refuses (exit code 2, nothing changed) unless
`THING_DEMO=1`, and refuses a database holding any account besides `demo`, so
it never wipes a real instance. Run on the same day it gives the same data;
its dates are counted back from the day it runs, so what is overdue stays
overdue.

The seed is a house of Zigbee devices: 454 Things (428 devices, 26 places on
four floors, a home server with its Zigbee coordinator in a slot), 14 classes
(Zigbee device › Battery device › Sensor, Remote, Lock, Radiator valve; Light,
Smart plug, Switch, Cover, Thermostat, Zigbee coordinator; Home server and
Drive), 47 nested tags (protocol, vendor, room), battery changes repeating
with their history (some overdue, some due soon), two battery rules (one
muted), six lists (a static Wishlist shared by a public link), two label
templates, wanted and gone Things. Vendors' long model names and descriptions
are kept as they are: the demo also shows how pages hold long strings.

Device data from [zigbee-herdsman-converters](https://github.com/Koenkk/zigbee-herdsman-converters),
MIT (Copyright (c) 2018 Koen Kanters; `backend/scripts/demo/NOTICE`): each
device's vendor, model, description and what it exposes. No text from
zigbee2mqtt.io's documentation (GPL-3.0) is used, and the seed holds no
pictures (the device pictures are fetched on the demo's host, below). The seed is generated, and committed so that a reset needs
neither npm nor the network: `backend/scripts/demo/zigbee_extract.mjs` reads
a pinned converters release (26.139.0) and `build_seed.py` turns its devices
into the seed with a fixed random seed, so the same release gives the same
file (both scripts say how to run them).

Schedule the reset at the interval `THING_DEMO_RESET_MINUTES` names, counted
from midnight UTC (the banner's next reset). Hourly, with cron on the host:

```cron
0 * * * * cd /srv/thing-demo && docker compose exec -T -u 10001:10001 app /app/backend/.venv/bin/python -m scripts.demo_reset
```

or a systemd timer:

```ini
# /etc/systemd/system/thing-demo-reset.service
[Service]
Type=oneshot
WorkingDirectory=/srv/thing-demo
ExecStart=/usr/bin/docker compose exec -T -u 10001:10001 app /app/backend/.venv/bin/python -m scripts.demo_reset

# /etc/systemd/system/thing-demo-reset.timer
[Timer]
OnCalendar=*-*-* *:00:00 UTC
Persistent=false
[Install]
WantedBy=timers.target
```

A new demo: an empty database, `THING_DEMO=1` and `BOOTSTRAP_CODE` set to
anything (the app refuses to start on an empty database without it; once the
reset has made the demo account it is ignored), the picture cache below,
`docker compose up -d`, the pictures fetched once, then the reset once by
hand. The file store Compose mounts holds only the seeded pictures: the demo
takes no uploads, and each reset removes the previous one's files.

### The demo's device pictures

Each device in the demo shows the picture
[zigbee2mqtt.io](https://www.zigbee2mqtt.io/supported-devices/) shows for its
model. The pictures are not in this repository, its images or its seed, and
are never committed: `scripts.demo_photos` fetches them **once, on the demo's
host**, into a cache directory there, and every reset reads them from that
cache only. A reset never fetches, so the hourly resets never ask
zigbee2mqtt.io for anything; a model with no picture there, or none in the
cache, is loaded without one. The pictures enter on the server's side through
the app's own photo command (decoded and thumbnailed as an upload is; uploads
themselves stay off); a cached file the decoder refuses is skipped with a
line on stderr, and with the file store below its disk reserve the seed loads
without pictures. zigbee2mqtt.io publishes its site and pictures under
GPL-3.0: the demo's banner credits it with the license and a link on every
page, and `backend/scripts/demo/NOTICE` says where they come from.

The cache is a persistent directory of the host, mounted into the container
(whose own file system is read-only) and named by `THING_DEMO_PHOTOS_DIR`,
for example in a `docker-compose.override.yml` beside the demo's Compose file:

```yaml
services:
  app:
    volumes:
      - ./demo-photos:/app/demo-photos
    environment:
      THING_DEMO_PHOTOS_DIR: /app/demo-photos
```

(`install -d -o 10001 -g 10001 -m 0700 demo-photos` first: the app runs as
10001.) Then, once:

```bash
docker compose exec -u 10001:10001 app /app/backend/.venv/bin/python -m scripts.demo_photos
```

It asks for one picture per model the seed names (about 430), one request at
a time a second apart, under a generic User-Agent, and stops at the first
answer that is neither a picture nor "not found" (a refusal, a rate limit, a
server error, a redirect, a page that is no PNG, a broken connection),
exiting 1 and keeping what it has. Run again, it asks only for what is not
cached yet. A "not found" is remembered (`<model>.missing`) and not asked
again, and so is a PNG over 2 MiB or one the app's photo decoder would
refuse (`<model>.refused`): only pictures an upload would take are cached.
Without `THING_DEMO_PHOTOS_DIR` it
exits 2 and the resets load the seed without pictures. To fetch afresh
(a new seed with new models, say), run it again; to drop a picture, delete
its file. Keep the cache with the host's backups: it is the only copy the
demo has, and filling it again means asking zigbee2mqtt.io again.

## Managed releases

The pinned `ci-kit` workflow builds and tests the exact commit against a
disposable PostgreSQL database. It then sets `AUTO_MIGRATE=0`, runs the
read-only `migration-preflight` and one-shot `migrate` services, starts the
long-running app, and verifies `/api/ready` plus the declarative smoke
contract.

The managed deploy requires an established deploy-state with
`APP_DEPLOY_STATUS=ready` and enforces immutable
`backend/db/migrations/versions` history in both the release gate and the
locked production deploy.

A `<version>` tag (`X.Y.Z` or `X.Y.Z-rc.N`, optionally with a `v` prefix) on
the deployed tip of `main` is deployed like a push, so `/api/version` reports
the exact version. No image is published: Thinginator has no public release
workflow yet.

## Local verification

The checks pull-request CI runs, from the pinned `ci-kit` (`CI_KIT_ROOT` is a
checkout of `inator3000/ci-kit` at the revision the workflows pin):

```bash
cd backend
uv sync --locked --extra dev
uv run ruff check app db scripts tests
uv run ruff format --check app db scripts tests
uv run pytest
uv lock --check

cd ../frontend
npm ci
npx biome ci .
npm run typecheck
npm test
npx playwright install chromium   # once
npm run test:e2e   # the specs that look at pixels, in Chromium
CI_KIT_ROOT=/path/to/ci-kit npm run api:check
npm run build
CI_KIT_ROOT=/path/to/ci-kit npm run audit   # node-check's audit: the kit's gate at low
npm run knip
```

CI also checks the frontend bundle budget after the build and audits the
backend's locked dependencies with `pip-audit`. The release gate, on pull
requests and deploys, migrates disposable databases on the PostgreSQL major
production runs: fresh, repeated, in parallel, and through a failed migration
that must roll back and then succeed. It then runs the suite's PostgreSQL leg
(the tests with `postgresql` in their id). Locally that leg runs with
`INATOR_TEST_POSTGRES_URL=postgresql+asyncpg://user:password@host/postgres`,
a server the user may create databases on: each test gets its own database,
dropped afterwards. Without the variable those tests are skipped.

Each SQLite test builds its schema in a file under the temporary directory, so
the suite's speed follows that disk: a `TMPDIR` on a copy-on-write or synced
file system (ZFS) takes several times longer than `TMPDIR=/tmp uv run pytest`
on tmpfs.

`backend/uv.lock` holds only releases at least 3 days old, transitive ones
included (`[tool.uv] exclude-newer = "3 days"`, the age Renovate waits for
the releases it proposes); `inator-backend-kit` is exempt.

## Self-hosted network boundary

Compose binds the app port to loopback by default and restarts the app until it
is stopped (`APP_RESTART_POLICY`), so a failing startup migration is retried on
every restart; `docker compose logs app` shows why. Set `APP_BIND_ADDRESS=0.0.0.0` only for an
intentional direct/LAN exposure. `FORWARDED_ALLOW_IPS` trusts loopback and the
default Docker bridge range; narrow it to the exact reverse-proxy address/CIDR
when possible. The proxy must append or replace client-supplied
`X-Forwarded-For`; never use `*` on an externally reachable app port.

## Code format

The fleet formats one way and the rules live in `ci-kit`: Ruff 0.16.8 for Python and
Biome 2.5.14 for the frontend. Enable the shared pre-commit hook once per clone:

```bash
git config core.hooksPath .githooks
```

It formats staged files, and refuses a commit whose compiled `.vue` render code changed.
