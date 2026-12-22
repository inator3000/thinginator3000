# Thinginator 3000 documentation

This directory is the source of the documentation site, built with
[VitePress](https://vitepress.dev). The pages are plain Markdown and read
fine here too:

- [Overview](overview.md), [Demo](demo.md), [FAQ](faq.md)
- Install: [quick start with the setup script](install/quick-start.md),
  [requirements](install/requirements.md),
  [Docker Compose](install/docker-compose.md),
  [configuration](install/configuration.md),
  [reverse proxy](install/reverse-proxy.md),
  [backup and restore](install/backup-and-restore.md),
  [upgrading](install/upgrading.md),
  [uninstall or start over](install/uninstall.md)
- Guides: [things and places](guides/things-and-places.md),
  [search](guides/search.md), [classes](guides/classes.md),
  [tags](guides/tags.md), [lists](guides/lists.md),
  [dashboard](guides/dashboard.md), [maintenance](guides/maintenance.md),
  [notifications](guides/notifications.md), [labels](guides/labels.md),
  [Niimbot](guides/niimbot.md), [import from Homebox](guides/import-homebox.md),
  [export](guides/export.md)
- Administration: [accounts and workspaces](administration/accounts.md),
  [single sign-on](administration/sso.md), [API](administration/api.md)
- Reference: [query language](reference/query-language.md),
  [name templates](reference/name-templates.md),
  [dashboard YAML](reference/dashboard-yaml.md),
  [import and export format](reference/import-export.md),
  [development](reference/development.md)

`openapi.json` is the API schema the backend serves (checked against it in
CI). `history/` keeps the changes before 1.0.0 and is not part of the site.

## Building the site

```bash
cd docs
npm ci
npm run docs:dev     # a local preview with live reload
npm run docs:build   # static files in docs/.vitepress/dist
```

Screenshots live in `public/screenshots/` (WebP, from an instance loaded
with the demo's seed and its picture cache, so they show device pictures from
zigbee2mqtt.io under GPL-3.0; THIRD_PARTY_NOTICES.md at the repository root).
