# Uninstall or start over

Run these in the directory with `docker-compose.yml` and `.env`.

::: danger These commands delete data
`docker compose down -v` deletes the bundled database and the keys, and
`rm -rf thing-files` the photos and documents. There is no undo. Make a
[backup](./backup-and-restore.md#backup) first if you may want any of it back.
:::

## Stop it and keep the data

```bash
docker compose down
```

This removes the containers. The database, the photos and documents and the
keys stay, and `docker compose up -d` starts the same install again.

## Uninstall

```bash
docker compose down -v      # the containers, the bundled database and the keys
sudo rm -rf thing-files     # the photos and documents (THING_FILES_HOST_DIR)
```

Then delete the directory itself: its `.env` holds the secrets. Do that last,
because Compose needs both files to know what to remove.

An external database is not touched. To delete it too, as a superuser of that
server:

```sql
DROP DATABASE thinginator;
DROP ROLE thinginator;
```

## Start over

To begin again with nothing in it, uninstall as above, then
[install](./quick-start) in an empty directory. Deleting the directory alone is
not enough: the bundled database is in a Docker volume, not in the directory.

## An earlier install's database

Compose names volumes after the directory, so an install in
`thinginator/` uses the volume `thinginator_pgdata`. PostgreSQL keeps the
password it was created with. A new `.env` has a new password, and the app
can't connect. That is why the setup script stops when it finds such a volume
and there is no `.env`.

- **To keep that data**, put the old `.env` back beside the Compose files, from
  your backup, and run the script again.
- **To delete it**, remove the volumes of that install, then run the script
  again:

  ```bash
  docker volume ls --filter name=thinginator_
  docker volume rm thinginator_pgdata thinginator_data-encryption-keys
  ```

- **To have both**, install in a directory with another name.
