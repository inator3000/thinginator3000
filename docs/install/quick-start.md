# Quick start with the setup script

The setup script, `install.sh`, asks a few questions, writes `.env` and
`docker-compose.yml` to its own directory, starts the app and creates the
first account. It needs Docker with Compose v2 on an amd64 machine
([Requirements](./requirements)), and says so on any other.

To set the app up by hand instead, follow [Docker Compose](./docker-compose).

## Download and run the script

```bash
mkdir thinginator && cd thinginator
curl -fsSLO https://raw.githubusercontent.com/inator3000/thinginator3000/v1.0.0/install.sh
sh install.sh
```

It is a plain shell script; you can [read it on GitHub](https://github.com/inator3000/thinginator3000/blob/v1.0.0/install.sh)
before you run it.
`curl -fsSL … | sh` works too, but runs the script without keeping a copy you can check.

## Questions

Each question shows a default value; press Enter to accept it.

| Question | Setting |
| --- | --- |
| **Address**: the URL people open in the browser, such as `https://things.example.com` | `BROWSER_SESSION_PUBLIC_ORIGIN`. An `http://` address must be [one on your own network](./reverse-proxy#without-https-on-a-lan) and also sets `BROWSER_SESSION_ALLOW_INSECURE=1` |
| **Other addresses**: more addresses people open, comma-separated, such as a second local network address; Enter for none, `-` to remove them on a re-run | `BROWSER_SESSION_ALLOWED_ORIGINS` ([Configuration](./configuration#accounts-and-sessions)) |
| **Listen address**: `127.0.0.1` when a [reverse proxy](./reverse-proxy) on the same machine forwards to the app, `0.0.0.0` to listen on all interfaces | `APP_BIND_ADDRESS` |
| **Port**, 9000 by default | `APP_PORT` |
| **Directory** for photos and documents, `./thing-files` by default; `~/` is your home directory | `THING_FILES_HOST_DIR` ([Configuration](./configuration#files)) |
| **Database**: `bundled` runs PostgreSQL next to the app; `external` asks for the URL of an empty database on your own server, `?sslmode=` included if it needs one ([Requirements](./requirements#the-database)) | `DATABASE_URL` |

The script then offers to start the app (`docker compose up -d`), waits
until `/api/ready` answers, and asks for the first account's username and
password (typed twice, not shown). This account is the instance admin. The
script creates it with the app's
[account command](../administration/accounts#from-the-command-line), which
follows the same rules as the **Register** page; the password reaches the
command on stdin, so it never shows in the process list. Last, the script
removes `BOOTSTRAP_CODE` from `.env` and restarts the app.

If Docker still has the database of an earlier install in a directory of the
same name, the script stops before it starts anything:
[Uninstall or start over](./uninstall#an-earlier-install-s-database).

The script does not ask about optional features. Single sign-on
([Single sign-on](../administration/sso)), ntfy, Web Push and the rest can be
added to `.env` later; see [Configuration](./configuration).

## Files it creates

| File | Contents |
| --- | --- |
| `docker-compose.yml` | The release's own Compose file, unchanged |
| `docker-compose.postgres.yml` | Only with the bundled database: PostgreSQL next to the app, its data in the `pgdata` volume ([Requirements](./requirements#no-postgresql-yet)). `COMPOSE_FILE` in `.env` makes Compose read both files |
| `.env` | Your answers and the generated secrets: `JWT_SECRET`, `BOOTSTRAP_CODE` and, with the bundled database, `POSTGRES_PASSWORD`. Readable only by you (mode 600). The script never prints a secret |

`APP_IMAGE` is set to `ghcr.io/inator3000/thinginator3000:1.0.0`, the
version the script belongs to. Back up the database, the photo and document
directory and the `data-encryption-keys` volume:
[Backup and restore](./backup-and-restore).

## Running it again

Run the script again in the same directory to see or change the settings:

```bash
sh install.sh
```

It shows the current values (secrets hidden) and asks whether to change
any. It keeps every secret and leaves your data alone. It does not change
the bundled database's password: the database keeps the one it was created
with, and the app could no longer connect. It does not switch between the
bundled and an external database either; to move your data, use
[Backup and restore](./backup-and-restore). The script does not upgrade the
app; see [Upgrading](./upgrading).

## Without questions

With `--yes`, the script asks nothing. Each setting comes from an option or
an environment variable, then from the current `.env`, then from the
default. `sh install.sh --help` lists every option.

```bash
THING_ADMIN_PASSWORD='a long password' \
  sh install.sh --yes --url https://things.example.com --admin alice
```

| Option | Environment | |
| --- | --- | --- |
| `--url URL` | `THING_URL` | The address |
| `--other-urls LIST` | `THING_OTHER_URLS` | Other addresses, comma-separated; `-` for none |
| `--bind ADDRESS` | `THING_BIND` | The listen address |
| `--port PORT` | `THING_PORT` | The port |
| `--files DIR` | `THING_FILES_HOST_DIR` | The photo and document directory |
| `--database bundled\|external` | `THING_DATABASE` | The database |
| | `THING_DATABASE_URL` | An external database's URL; it implies `external` |
| `--image IMAGE` | `THING_IMAGE` | Another image or version |
| `--source DIR\|URL` | `THING_SOURCE` | Where the Compose files and `.env.example` come from (default: the script's checkout, otherwise the `v1.0.0` tag) |
| `--admin NAME` | `THING_ADMIN` | The first account's username |
| | `THING_ADMIN_PASSWORD` | Its password |
| `--dir DIR` | | Write into DIR instead of the script's directory |
| `--no-start` | | Write the files only |

The database URL and the password can only come from the environment,
because options show in the process list. Unless both `--admin` and
`THING_ADMIN_PASSWORD` are set, `--yes` creates no account; the script then
says how to register on the web page with the setup code, and you can also
create the account later
[from the command line](../administration/accounts#from-the-command-line).
