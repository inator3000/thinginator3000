# Demo

## Try it

**[demo.thing.inator3000.app](https://demo.thing.inator3000.app)** is a
shared instance anyone can use. Its sign-in page comes filled in with the
shared account (`demo`, password `thinginator3000`): just press **Sign in**.

It runs the latest release, the same image [the install](install/quick-start.md)
gives you, and moves to a new release within the hour it is published. What
is merged since then, and listed under **Unreleased** in the changelog,
reaches it with the next release.

- It holds a house of 428 Zigbee devices on four floors, with classes,
  nested tags, maintenance that is due, lists and a public wishlist.
- Uploads, sharing, account changes and administration are off.
  Notifications reach the bell only.

::: warning Shared and reset every hour
Everyone uses the same account, and the data is reset every hour. Don't
enter anything private.
:::

![The demo's sign-in page](/screenshots/desktop-demo-login.webp){.shot}

## Running a demo of your own

`THING_DEMO=1` turns an instance into a public demo, open to anyone through
one shared account. It is off by default (`0`); any value other than `0` or
`1` stops the app at startup.

### What demo mode changes

**Signing in.** The sign-in page comes filled in with the shared account
(`demo` / `thinginator3000`, also named under the form), so a visitor only
presses **Sign in**. It says "Demo — data resets every hour; don't enter
anything private" with the time of the next reset. There is no sign-up.

**While signed in**, a short line above the account says "Demo · resets
hourly · next at …", with the credits. It sits in the sidebar (a collapsed
sidebar keeps just "Demo"), and on a phone at the top of **More**, so no page
loses its top to it.

**Turned off**, each refused by the server with 403 `demo.disabled` (the
app's controls are off too, and say why):

| Feature | `params.feature` |
| --- | --- |
| Uploads: photos, documents, Homebox and Thinginator imports, account and workspace pictures | `uploads` |
| Account changes: sign-up, password, email, picture, linked sign-ins, the sessions list, signing out other devices | `account` |
| Invites and members | `sharing` |
| Public links: making a new one, and changing or turning off a list's link. The seeded Wishlist has one; the list itself can be edited like any other until the next reset | `links` |
| New API tokens | `tokens` |
| Deleting a workspace | `workspace_delete` |
| The instance's administration | `admin` |
| Web Push and ntfy (notifications reach the bell only; their test routes are refused) | `outgoing` |

Everything else works as it does anywhere.

### Set up a demo

1. Start with an empty database, and set in `.env`:
   - `THING_DEMO=1`;
   - `BOOTSTRAP_CODE` to any 16 characters or more (the app refuses to start on an empty
     database without it; once the reset has made the demo account, it is
     ignored);
   - optionally `THING_DEMO_RESET_MINUTES` (see [below](#reset-the-data)).
2. Set up the [picture cache](#the-demo-s-device-pictures) if you want
   device pictures.
3. Run `docker compose up -d`.
4. Fetch the pictures once (see below).
5. Run the [reset](#reset-the-data) once by hand, then schedule it.

The file store holds only the seeded pictures: the demo takes no uploads, and
each reset removes the previous one's files.

::: details The demo's API
`GET /api/demo` (no sign-in) says whether the instance is a demo, and if so
gives `reset_minutes`, `next_reset_at`, `username` and `password`. The
sign-in page reads the shared account from it, and it names the account only
on a demo, so no other instance's page holds the password.
:::

### Reset the data

```bash
docker compose exec -u 10001:10001 app /app/backend/.venv/bin/python -m scripts.demo_reset
```

The reset:

1. deletes every row of the app's tables: accounts, sessions and Things
   alike (visitors are signed out and sign in again);
2. makes the shared account with its workspace;
3. loads the seed, `backend/scripts/demo/seed.json`, through the app's own
   API, so the seed obeys every rule the app checks.

It takes about a minute (on PostgreSQL, with the picture cache, on two
vCPUs). Meanwhile the account takes no sign-in, and **Sign in** says "The demo
is being reset; try again in a minute". The account gets its public password
once the seed is in; a load that fails leaves it closed and the command exits
non-zero.

::: info Safe on a real instance
The reset refuses (exit code 2, nothing changed) unless `THING_DEMO=1`, and it
refuses a database holding any account besides `demo`, so it never wipes a
real instance.
:::

Run on the same day, it gives the same data. Its dates are counted back from
the day it runs, so what is overdue stays overdue.

#### Schedule the reset

`THING_DEMO_RESET_MINUTES` (default 60) is how often the data is reset,
counted from midnight UTC. It must divide a day (30, 60, 120, …), and the
reset's schedule must match it, since the demo tells visitors the next reset
time.

Hourly, with cron on the host:

```text
0 * * * * cd /srv/thing-demo && docker compose exec -T -u 10001:10001 app /app/backend/.venv/bin/python -m scripts.demo_reset
```

or with a systemd timer:

```ini
# /etc/systemd/system/thing-demo-reset.service
[Unit]
Description=Thinginator 3000 demo: reset the data to the seed
Requires=docker.service
After=docker.service

[Service]
Type=oneshot
WorkingDirectory=/srv/thing-demo
ExecStart=/usr/bin/docker compose exec -T -u 10001:10001 app /app/backend/.venv/bin/python -m scripts.demo_reset
TimeoutStartSec=15min

# /etc/systemd/system/thing-demo-reset.timer
[Unit]
Description=Thinginator 3000 demo: hourly reset at :00 UTC

[Timer]
OnCalendar=*-*-* *:00:00 UTC
AccuracySec=1s
Persistent=false

[Install]
WantedBy=timers.target
```

then turn the timer on:

```bash
systemctl daemon-reload
systemctl enable --now thing-demo-reset.timer
```

`AccuracySec=1s` keeps the reset on the hour the demo names.

::: tip About TimeoutStartSec
A oneshot has no start timeout by default. `TimeoutStartSec` gives a slow
reset room and ends a run that hangs, so the timer starts the next one. It
stops the `docker compose exec` client, not necessarily a reset still running
in the container: after a timeout, check `journalctl -u thing-demo-reset` and
the container.
:::

### The demo's device pictures

Each device in the demo shows the picture
[zigbee2mqtt.io](https://www.zigbee2mqtt.io/supported-devices/) shows for its
model. The pictures are never committed to this repository, its images or
its seed. Instead, `scripts.demo_photos` fetches them **once, on the demo's
host**, into a cache directory, and every reset reads them from there. A
reset never fetches anything.

To set it up:

1. Create the cache directory (the app runs as uid 10001):

   ```bash
   install -d -o 10001 -g 10001 -m 0700 demo-photos
   ```

2. Mount it into the container and name it with `THING_DEMO_PHOTOS_DIR`, for
   example in a `docker-compose.override.yml` beside the demo's Compose file:

   ```yaml
   services:
     app:
       volumes:
         - ./demo-photos:/app/demo-photos
       environment:
         THING_DEMO_PHOTOS_DIR: /app/demo-photos
   ```

3. Fetch the pictures once:

   ```bash
   docker compose exec -u 10001:10001 app /app/backend/.venv/bin/python -m scripts.demo_photos
   ```

It asks for one picture per model the seed names (about 430), one request a
second, under a generic User-Agent. If it stops partway, run it again: it
asks only for what is not cached yet. To fetch afresh (say, for a new seed
with new models), run it again; to drop a picture, delete its file.

::: warning Back up the cache
Keep the cache with the host's backups. It is the demo's only copy, and
filling it again means asking zigbee2mqtt.io again.
:::

zigbee2mqtt.io publishes its site and pictures under GPL-3.0. The demo
credits it, with the license and a link, on the sign-in page and in the line
above the account; `backend/scripts/demo/NOTICE` says where the pictures come
from.

::: details How the picture fetch and the reset handle pictures
- The fetch stops at the first answer that is neither a picture nor "not
  found" (a refusal, a rate limit, a server error, a redirect, a page that is
  not a picture, a broken connection), exits 1 and keeps what it has.
- A "not found" is remembered (`<model>.missing`) and not asked again, and
  so is a picture over 2 MiB or one the app's photo decoder would refuse
  (`<model>.refused`): only pictures an upload would take are cached.
- A picture is judged by its bytes, as an upload is: zigbee2mqtt.io serves a
  few `.png` pictures as WebP, and those are cached and shown as WebP.
- Without `THING_DEMO_PHOTOS_DIR` it exits 2, and the resets load the seed
  without pictures.
- The reset adds pictures through the app's own photo command (decoded and
  thumbnailed as an upload is; uploads themselves stay off). A model with no
  cached picture is loaded without one; a cached file the decoder refuses is
  skipped with a line on stderr; with the file store below its disk reserve,
  the seed loads without pictures.
:::

### The seed

The seed is a house of Zigbee devices:

- 454 Things: 428 devices; the house, its four floors, 19 rooms, a network
  cabinet and a box of spares that hold them, Things like any other; and a
  home server with its Zigbee coordinator and SSD in slots;
- 16 classes: a kind for each device (Sensor, Remote, Lock, Radiator valve,
  Light, Smart plug, Switch, Cover, Thermostat, Zigbee coordinator); beside
  it Zigbee device, and Battery powered on the ones that run on batteries;
  Home server, and SSD extending Storage; and Sold, on the devices that
  were sold, with who bought each, for how much and when;
- 47 nested tags (protocol, vendor, room);
- battery changes repeating with their history (some overdue, some due soon)
  and two battery rules (one muted);
- six lists, including a static Wishlist shared by a public link;
- two label templates, and wanted and gone Things.

Vendors' long model names and descriptions are kept as they are: the demo
also shows how pages hold long strings.

::: details Where the seed comes from
Device data comes from
[zigbee-herdsman-converters](https://github.com/Koenkk/zigbee-herdsman-converters),
MIT (Copyright (c) 2018 Koen Kanters; `backend/scripts/demo/NOTICE`, also
listed in the repository's `THIRD_PARTY_NOTICES.md`): each device's vendor,
model, description and what it exposes. No text from zigbee2mqtt.io's
documentation (GPL-3.0) is used, and the seed holds no pictures.

The seed is generated, and committed so that a reset needs neither npm nor
the network: `backend/scripts/demo/zigbee_extract.mjs` reads a pinned
converters release (26.139.0), and `build_seed.py` turns its devices into the
seed with a fixed random seed, so the same release gives the same file (both
scripts say how to run them).
:::
