<p align="center">
  <img src="docs/public/logo.svg" width="120" alt="">
</p>

<h1 align="center">Thinginator 3000</h1>

<p align="center">
  A self-hosted household inventory: the things you own, where they are, and what needs doing to them.
</p>

<p align="center">
  <a href="https://thing.inator3000.app">Docs</a> ·
  <a href="https://demo.thing.inator3000.app">Demo</a> ·
  <a href="https://thing.inator3000.app/install/docker-compose.html">Install</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

![The dashboard](docs/public/screenshots/desktop-dashboard.webp)

<sub>Device pictures in the screenshots: [zigbee2mqtt.io](https://www.zigbee2mqtt.io/supported-devices/) (GPL-3.0).</sub>

## Quick start

You need an amd64 (x86-64) machine with Docker and Compose v2. In an empty directory, download the setup
script and run it:

```bash
mkdir thinginator && cd thinginator
curl -fsSLO https://raw.githubusercontent.com/inator3000/thinginator3000/v1.0.0/install.sh
sh install.sh
```

You can [read the script on GitHub](https://github.com/inator3000/thinginator3000/blob/v1.0.0/install.sh)
before you run it.

The script asks for the address, the port, the photo directory and the
database (PostgreSQL beside the app, or your own server), writes `.env` and
`docker-compose.yml`, starts the app and creates the first account with the
app's [account command](https://thing.inator3000.app/administration/accounts#from-the-command-line)
(the same command resets a forgotten password). See
[Quick start](https://thing.inator3000.app/install/quick-start).

To set the app up by hand instead (you need a PostgreSQL 16+ database with a
UTF-8 locale, or the bundled one: [No PostgreSQL yet](https://thing.inator3000.app/install/requirements#no-postgresql-yet)):

```bash
mkdir thinginator && cd thinginator
curl -LO https://raw.githubusercontent.com/inator3000/thinginator3000/v1.0.0/docker-compose.yml
curl -L -o .env https://raw.githubusercontent.com/inator3000/thinginator3000/v1.0.0/.env.example
# in .env: APP_IMAGE=ghcr.io/inator3000/thinginator3000:1.0.0, DATABASE_URL,
# JWT_SECRET, BOOTSTRAP_CODE and BROWSER_SESSION_PUBLIC_ORIGIN
docker compose up -d
```

and follow [Install with Docker Compose](docs/install/docker-compose.md)
for the first account and the reverse proxy. Everything else is in the
[documentation](https://thing.inator3000.app), whose source is in
[docs/](docs/README.md).

## License

[AGPL-3.0](LICENSE). Third-party parts are listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Credits

Built on [FastAPI](https://fastapi.tiangolo.com), [Vue](https://vuejs.org)
and [PostgreSQL](https://www.postgresql.org); docs with
[VitePress](https://vitepress.dev). The demo's devices come from
[zigbee-herdsman-converters](https://github.com/Koenkk/zigbee-herdsman-converters)
(MIT) and their pictures from [zigbee2mqtt.io](https://www.zigbee2mqtt.io)
(GPL-3.0), fetched on the demo's host.
