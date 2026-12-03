# Third-party notices

Thinginator3000 is licensed under the GNU Affero General Public License v3.0
(see [LICENSE](LICENSE)). This file lists material in this repository, or shipped
in its container image, that comes from elsewhere and keeps its own licence.

## Vendored in this repository

### Public Suffix List

- File: `frontend/src/lib/publicSuffixList.dat` (the ICANN section of the list,
  comments and blank lines removed; the version and upstream commit are in the
  file's header).
- Upstream: <https://publicsuffix.org/list/public_suffix_list.dat>
- Licence: Mozilla Public License, v. 2.0 (<https://mozilla.org/MPL/2.0/>).
  The file keeps its MPL-2.0 notice; changes to it stay under MPL-2.0.
- Used by `frontend/src/lib/publicSuffix.ts` to tell a site's registrable domain
  from its subdomains.

## Shipped in the built frontend

The frontend bundle includes these packages, installed from npm at build time:

| Package | Licence |
| --- | --- |
| `@inator/ui-kit` | MIT |
| `@mmote/niimbluelib` (Niimbot printer protocol) | MIT |
| `jsqr` (QR code reading) | Apache-2.0 |
| `lean-qr` (QR code drawing) | MIT |
| `pinia` | MIT |
| `vue` | MIT |
| `vue-router` | MIT |

`@inator/ui-kit` ships the **Inter** and **JetBrains Mono** variable fonts
(SIL Open Font License 1.1); the app uses them for its interface and for
printed labels.

## Backend dependencies

The backend's Python dependencies (FastAPI, SQLAlchemy, Alembic, asyncpg and the
rest of `backend/uv.lock`) are installed from their package indexes at build
time and keep their own licences. The container image contains them unmodified;
their licence files are in the image's `site-packages`.
