# Demo

## Try it

**[demo.thing.inator3000.app](https://demo.thing.inator3000.app)** is a
shared instance anyone can use. Its sign-in page comes filled in with the
shared account (`demo`, password `thinginator3000`): press **Sign in**.

- It holds a house of 428 Zigbee devices in 26 places on four floors, with classes,
  nested tags, maintenance that is due, lists and a public wishlist.
- Everyone uses the same account, and the data is **reset every hour**: do
  not enter anything private.
- Uploads, sharing, account changes and administration are off; notifications
  reach the bell only.

![The demo's sign-in page](/screenshots/desktop-demo-login.webp){.shot}

## Running a demo of your own

`THING_DEMO=1` makes an instance a public demo, open to anyone through one
shared account; it is off by default, and a value other than `0` or `1` stops
the app at startup. With it on:

- the sign-in page comes filled in with the shared account (`demo`, password
  `thinginator3000`, named under the form too), so a visitor only presses
  **Sign in**; it says "Demo — data resets every hour; don't enter anything
  private" with the time of the next reset; there is no sign-up. The
  account's name and password come from `GET /api/demo`, which names them
  only on a demo, so no other instance's page holds them;
- signed in, a short line above the account says "Demo · resets hourly ·
  next at …" with the credits: in the sidebar (a collapsed one keeps "Demo",
  the whole sentence as its title), and on a phone at the top of **More**,
  so no page loses its top to it;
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
a minute (on PostgreSQL, with the picture cache below, on two vCPUs), during which the account takes no sign-in (it gets its public
password once the seed is in; a load that fails leaves it closed, and the
command exits non-zero); meanwhile **Sign in** with the shared account says
"The demo is being reset; try again in a minute". It refuses (exit code 2, nothing changed) unless
`THING_DEMO=1`, and refuses a database holding any account besides `demo`, so
it never wipes a real instance. Run on the same day it gives the same data;
its dates are counted back from the day it runs, so what is overdue stays
overdue.

The seed is a house of Zigbee devices: 454 Things (428 devices, 26 places on
four floors, a home server with its Zigbee coordinator and SSD in slots), 15
classes (a kind for each device: Sensor, Remote, Lock, Radiator valve, Light,
Smart plug, Switch, Cover, Thermostat, Zigbee coordinator; beside it Zigbee
device, and Battery powered on the ones that run on batteries; Home server,
and SSD extending Storage), 47 nested tags (protocol, vendor, room), battery changes repeating
with their history (some overdue, some due soon), two battery rules (one
muted), six lists (a static Wishlist shared by a public link), two label
templates, wanted and gone Things. Vendors' long model names and descriptions
are kept as they are: the demo also shows how pages hold long strings.

Device data from [zigbee-herdsman-converters](https://github.com/Koenkk/zigbee-herdsman-converters),
MIT (Copyright (c) 2018 Koen Kanters; `backend/scripts/demo/NOTICE`,
also listed in the repository's `THIRD_PARTY_NOTICES.md`): each
device's vendor, model, description and what it exposes. No text from
zigbee2mqtt.io's documentation (GPL-3.0) is used, and the seed holds no
pictures (the device pictures are fetched on the demo's host, below). The seed is generated, and committed so that a reset needs
neither npm nor the network: `backend/scripts/demo/zigbee_extract.mjs` reads
a pinned converters release (26.139.0) and `build_seed.py` turns its devices
into the seed with a fixed random seed, so the same release gives the same
file (both scripts say how to run them).

Schedule the reset at the interval `THING_DEMO_RESET_MINUTES` names, counted
from midnight UTC (the next reset the demo names). Hourly, with cron on the host:

```text
0 * * * * cd /srv/thing-demo && docker compose exec -T -u 10001:10001 app /app/backend/.venv/bin/python -m scripts.demo_reset
```

or a systemd timer:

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

A oneshot has no start timeout by default: `TimeoutStartSec` gives a slow
reset room and ends a run that hangs, so the timer starts the next one. It
stops the `docker compose exec` client, not necessarily a reset still running
in the container: after a timeout, look at `journalctl -u thing-demo-reset`
and the container. `AccuracySec=1s` keeps it on the hour the demo names.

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
GPL-3.0: the demo credits it with the license and a link on the sign-in page
and in the line above the account, and `backend/scripts/demo/NOTICE` says where they come from.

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
server error, a redirect, a page that is no picture, a broken connection),
exiting 1 and keeping what it has. Run again, it asks only for what is not
cached yet. A "not found" is remembered (`<model>.missing`) and not asked
again, and so is a picture over 2 MiB or one the app's photo decoder would
refuse (`<model>.refused`): only pictures an upload would take are cached. A
picture is judged by its bytes, as an upload is: zigbee2mqtt.io serves a few
`.png` pictures as WebP, and those are cached and shown as the WebP they are.
Without `THING_DEMO_PHOTOS_DIR` it
exits 2 and the resets load the seed without pictures. To fetch afresh
(a new seed with new models, say), run it again; to drop a picture, delete
its file. Keep the cache with the host's backups: it is the only copy the
demo has, and filling it again means asking zigbee2mqtt.io again.
