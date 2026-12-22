# FAQ

## Is there a phone app?

The web app installs like one. Open your Thinginator in the phone's browser
and use **Add to Home Screen** (Install app in Chrome): it opens full-screen,
has its own icon, and can receive push notifications. Every page is laid out
for a phone, and **Scan** uses the camera to read labels.

<div class="phone-shots">

![The Things page on a phone](/screenshots/phone-things.webp)
![A Thing on a phone](/screenshots/phone-thing.webp)

</div>

## Does it need PostgreSQL?

Yes: PostgreSQL 16 or newer, with a UTF-8 locale. The setup
script runs one beside the app unless you give it your own. See [Requirements](./install/requirements.md).

## Does it run on a Raspberry Pi or an ARM NAS?

No. The image is built for amd64 (x86-64) only. See
[Requirements](./install/requirements.md).

## Can I run it without HTTPS?

On a LAN, yes, with `BROWSER_SESSION_ALLOW_INSECURE=1` and the exact
`http://` origin and without the camera, push
notifications and Bluetooth printing, which browsers keep for HTTPS. See
[Without HTTPS on a LAN](./install/reverse-proxy.md#without-https-on-a-lan).

## What do I back up?

Three things: the database, the `thing-files` directory (photos and
documents) and the `data-encryption-keys` volume (the keyring and the Web
Push key), plus your `.env`. See [Backup and restore](./install/backup-and-restore.md).

## Can several people use it?

Yes. Each account has its own workspace and can share it with others as an
owner, editor or viewer. A household usually shares one workspace. See
[Accounts and workspaces](./administration/accounts.md).

## I use Homebox. Can I move?

Yes: export from Homebox (Tools → Export) and import the ZIP. Locations,
items, photos, documents, tags and maintenance come along, and importing the
same export again adds nothing. See [Import from Homebox](./guides/import-homebox.md).

## Are prices converted between currencies?

No. A price keeps its currency, and totals are shown per currency.

## My phone's photos are HEIC. Do they work?

Phones convert photos to JPEG when a browser uploads them. A HEIC file
uploaded as it is is refused; JPEG, PNG, WebP and AVIF are accepted.

## Where are photos and documents stored?

In plain files under `thing-files` next to the Compose file, named by
generated ids; the uploaded names are kept in the database. See
[Backup and restore](./install/backup-and-restore.md#files).

## I lost access to the only admin account.

Another admin can reset its password with a one-time link
(Settings → Users). If single sign-on is down while password sign-in is off,
use the [break-glass setting](./administration/sso.md). With no admin left,
only the database can give the role back:
`UPDATE users SET is_admin = true WHERE username = '<name>';`

## How do I remove it, or start over?

See [Uninstall or start over](./install/uninstall.md): it says which commands
delete data.

## Can scripts use it?

Yes: everything the web app does goes through an HTTP API, with tokens per
workspace and an OpenAPI schema. See [API and tokens](./administration/api.md).

## What licence is it under?

The GNU Affero General Public License v3.0 (AGPL-3.0). If you run a modified
version for others over a network, offer them its source. The sidebar's **source**
link (`SOURCE_URL` in `frontend/src/App.vue`) is the place for it.

**licences**, beside it, opens the licence texts of the packages and fonts the
web app contains.
