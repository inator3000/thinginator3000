<p align="center">
  <img src="docs/public/logo.svg" width="120" alt="">
</p>

<h1 align="center">Thinginator 3000</h1>

<p align="center">
  A self-hosted household inventory: the things you own, where they are, and what needs doing to them.
</p>

<!-- TODO(links): the docs site (thing.inator3000.app, its host not chosen yet) and the demo are not live; check both answer before 1.0.0 is tagged. -->
<p align="center">
  <a href="https://thing.inator3000.app">Docs</a> ·
  <a href="https://demo.thing.inator3000.app">Demo</a> ·
  <a href="https://thing.inator3000.app/install/docker-compose.html">Install</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

![The dashboard](docs/public/screenshots/desktop-dashboard.webp)

## Quick start

You need Docker with Compose v2 and a PostgreSQL 16+ database with a UTF-8
locale.

<!-- TODO(image): the public image path is not final. Replace <owner> here and in docs/install/ once the release workflow publishes it. -->

```bash
mkdir thinginator && cd thinginator
curl -LO https://raw.githubusercontent.com/<owner>/thinginator3000/1.0.0/docker-compose.yml
curl -L -o .env https://raw.githubusercontent.com/<owner>/thinginator3000/1.0.0/.env.example
# set APP_IMAGE, DATABASE_URL, JWT_SECRET, BOOTSTRAP_CODE and BROWSER_SESSION_PUBLIC_ORIGIN in .env
docker compose up -d
```

Then follow [Install with Docker Compose](docs/install/docker-compose.md)
for the first account and the reverse proxy. Everything else is in the
[documentation](docs/README.md), also as a site:
`cd docs && npm ci && npm run docs:build`.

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
