# Development

The backend is FastAPI on Python 3.14 or newer (CI and the image run 3.15),
the frontend Vue 3 with Vite on Node 26. Both use two shared packages,
[`inator-backend-kit`](https://pypi.org/project/inator-backend-kit/) from PyPI
and [`@inator3000/ui-kit`](https://www.npmjs.com/package/@inator3000/ui-kit)
from npm, which install with no account or registry setting; the CI workflows
come from `ci-kit`. See [Building from source](../install/docker-compose.md#building-from-source).

## Running it locally

```bash
cd backend
uv sync --locked --extra dev
mkdir -p ../data/thing-files ../data/secrets && chmod 700 ../data/secrets
DATABASE_URL=postgresql+asyncpg://user:password@localhost/thinginator \
  JWT_SECRET=$(openssl rand -hex 32) BOOTSTRAP_CODE=development-setup-code \
  THING_FILES_DIR=../data/thing-files \
  DATA_ENCRYPTION_KEYRING_FILE=../data/secrets/keyring.json \
  BROWSER_SESSION_PUBLIC_ORIGIN=http://localhost:5173 BROWSER_SESSION_ALLOW_INSECURE=1 \
  uv run python -m scripts.entrypoint --port 8000   # migrates, then serves the API

cd ../frontend
npm ci
npm run dev   # http://localhost:5173, /api proxied to port 8000
```

The setup code (`BOOTSTRAP_CODE`) registers the first account and has at least
16 characters. `JWT_SECRET` is new on each start here, which signs you out: put
a fixed one in your shell to stay signed in. `data/` is not in git.

## Checks

The checks pull-request CI runs, from the pinned `ci-kit` (`CI_KIT_ROOT` is a
checkout of `inator3000/ci-kit` at the revision the workflows pin):

```bash
cd backend
uv sync --locked --extra dev
uv run ruff check app db scripts tests
uv run ruff format --check app db scripts tests
uv run pytest
uv lock --check

cd ../frontend
npm ci
npx biome ci .
npm run typecheck
npm test
npx playwright install chromium   # once
npm run test:e2e   # the specs that look at pixels, in Chromium
CI_KIT_ROOT=/path/to/ci-kit npm run api:check
npm run build
CI_KIT_ROOT=/path/to/ci-kit npm run audit   # node-check's audit: the kit's gate at low
npm run knip
```

CI also checks the frontend bundle budget after the build and audits the
backend's locked dependencies with `pip-audit`. The release gate, on pull
requests and deploys, migrates disposable databases on the PostgreSQL major
production runs: fresh, repeated, in parallel, and through a failed migration
that must roll back and then succeed. It then runs the suite's PostgreSQL leg
(the tests with `postgresql` in their id). Locally that leg runs with
`INATOR_TEST_POSTGRES_URL=postgresql+asyncpg://user:password@host/postgres`,
a server the user may create databases on: each test gets its own database,
dropped afterwards. Without the variable those tests are skipped.

Each SQLite test builds its schema in a file under the temporary directory, so
the suite's speed follows that disk: a `TMPDIR` on a copy-on-write or synced
file system (ZFS) takes several times longer than `TMPDIR=/tmp uv run pytest`
on tmpfs.

`backend/uv.lock` holds only releases at least 3 days old, transitive ones
included (`[tool.uv] exclude-newer = "3 days"`, the age Renovate waits for
the releases it proposes); `inator-backend-kit` is exempt.

## Releases

The pinned `ci-kit` workflow builds and tests the exact commit against a
disposable PostgreSQL database. It then sets `AUTO_MIGRATE=0`, runs the
read-only `migration-preflight` and one-shot `migrate` services, starts the
long-running app, and verifies `/api/ready` plus the declarative smoke
contract.

The managed deploy requires an established deploy-state with
`APP_DEPLOY_STATUS=ready` and enforces immutable
`backend/db/migrations/versions` history in both the release gate and the
locked production deploy.

A `<version>` tag (`X.Y.Z` or `X.Y.Z-rc.N`, optionally with a `v` prefix) on
the deployed tip of `main` is deployed like a push, so `/api/version` reports
the exact version; the commits after it report `X.Y.Z+<commits>.g<sha>`.

A public release is a `vX.Y.Z` tag (`vX.Y.Z-rc.N` for a prerelease) on such a
commit, with `version` in `backend/pyproject.toml` set to the same `X.Y.Z`, a
`## X.Y.Z` section in `CHANGELOG.md`, and the install page's download links
and image tag naming the new version. On GitHub,
`.github/workflows/release.yml` then:

1. checks that the tag names a commit on `main` and the version in
   `pyproject.toml`;
2. builds the `runtime` stage of `Dockerfile.dev` for linux/amd64, as the
   deploy does, and pushes `ghcr.io/inator3000/thinginator3000:X.Y.Z` (and
   `latest`, unless it is a prerelease);
3. checks that the pushed image reports the version, and attests its build
   provenance;
4. makes the GitHub release, with the changelog section as its notes and the
   tag's `install.sh`, `docker-compose.yml`, `docker-compose.postgres.yml`
   and `.env.example` (as `env.example`).

It runs no tests: every check ran on Gitea against the same commit. Anyone
can check an image against the attestation:

```bash
gh attestation verify oci://ghcr.io/inator3000/thinginator3000:1.0.0 --owner inator3000
```

The [public demo](../demo.md) runs the latest release, not `main`: the
image GitHub's release marked latest, pulled from ghcr.io like any user's,
with that release's `docker-compose.yml`. Before each hourly reset its host
asks GitHub for the latest release and moves to it when it is new, so a
release reaches the demo at the first full hour after `release.yml` has
published it, and the reset then loads that version's seed. A change merged
to `main` shows on the demo only with the next release. The documentation
site follows `main`.

## Code format

Formatting rules live in `ci-kit`: Ruff 0.16.8 for Python and
Biome 2.5.14 for the frontend. Enable the shared pre-commit hook once per clone:

```bash
git config core.hooksPath .githooks
```

It formats staged files, and refuses a commit whose compiled `.vue` render code changed.
