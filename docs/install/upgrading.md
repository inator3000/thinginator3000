# Upgrading

Releases are tagged `vX.Y.Z` and published as the image
`ghcr.io/inator3000/thinginator3000:X.Y.Z`. Each has a section in the
[changelog](https://github.com/inator3000/thinginator3000/blob/main/CHANGELOG.md):
read the sections between your version and the new one before you upgrade,
above all their **Upgrading** notes. `/api/version` says which version runs.

## With the published image

1. **Back up** the database, `thing-files` and the keys
   ([Backup and restore](./backup-and-restore.md#backup)).
2. Set the new version in `.env`:
   `APP_IMAGE=ghcr.io/inator3000/thinginator3000:X.Y.Z`. Compare
   `docker-compose.yml` and `.env.example` with those of the new tag and take
   over what changed.
3. Pull and restart:

   ```bash
   docker compose pull
   docker compose up -d
   docker compose logs -f app
   ```

With `AUTO_MIGRATE=1` (the default), the new version migrates the database
on start and starts the API only when the schema is right. A failed
migration rolls back, keeps the API down, and is retried on each restart;
`docker compose logs app` says why.

To migrate as a separate step instead, set `AUTO_MIGRATE=0` and run
`docker compose --profile migration run --rm migrate` before `up -d`.

## From source

With the new version's tag (they start with a `v`):

```bash
git fetch --tags && git checkout vX.Y.Z
docker compose -f docker-compose.yml -f docker-compose.build.yml up -d --build
```

## Rolling back

Migrations only go forward. To go back to an earlier version:

1. Stop the app.
2. [Restore](./backup-and-restore.md#restore) the backup taken before the
   upgrade.
3. Start the earlier image.

::: warning Don't downgrade the database
Do not run `alembic downgrade` on a database with data: some downgrades drop
data (below migration `0030`, every dashboard but each workspace's first
shared one). The app refuses those on a database with workspaces unless
`THING_DOWNGRADE_DELETES_DASHBOARDS=1`.
:::

## Upgrading an install from before 1.0.0

An install built from source before 1.0.0 upgrades like any other: back up,
then start the new version on the same database, `thing-files` and
`data-encryption-keys` volume, and it migrates on start. Point `APP_IMAGE`
at the published image, or keep building from source with `APP_IMAGE` set to
a local name such as `thinginator3000:local`: unset, the build is now named
after the published image, and a later `docker compose pull` would replace
it ([Building from source](docker-compose.md#building-from-source)). Nothing
else in `.env` needs to change; the six `THING_PUBLIC_*` limits for public
list links are new in the reference
([Configuration](configuration.md#public-list-links)) and keep their
defaults when unset.

If the start stops with `thing-files contains a hard-linked file`, the file
store has links an older build made; see
[Hard-linked files from an older build](./backup-and-restore.md#hard-linked-files-from-an-older-build).
