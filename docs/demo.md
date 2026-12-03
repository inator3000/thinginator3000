# Demo instance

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

## The demo's data and its reset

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
MIT (Copyright (c) 2018 Koen Kanters; `backend/scripts/demo/NOTICE`,
also listed in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)): each
device's vendor, model, description and what it exposes. Nothing from
zigbee2mqtt.io's documentation or pictures (GPL-3.0) is used, and the seed has
no pictures. The seed is generated, and committed so that a reset needs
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
reset has made the demo account it is ignored), `docker compose up -d`, then
the reset once by hand. No file store is needed beyond the empty directory
Compose mounts: the demo takes no uploads and the seed has no files.
