# Third-party notices

Thinginator3000 is licensed under the GNU Affero General Public License v3.0
(see [LICENSE](LICENSE)). This file lists material in this repository, or shipped
in its container image, that comes from elsewhere and keeps its own license.

## Vendored in this repository

### Public Suffix List

- File: `frontend/src/lib/publicSuffixList.dat` (the ICANN section of the list,
  comments and blank lines removed; the version and upstream commit are in the
  file's header).
- Upstream: <https://publicsuffix.org/list/public_suffix_list.dat>
- License: Mozilla Public License, v. 2.0 (<https://mozilla.org/MPL/2.0/>).
  The file keeps its MPL-2.0 notice; changes to it stay under MPL-2.0.
- Used by `frontend/src/lib/publicSuffix.ts` to tell a site's registrable domain
  from its subdomains.

## Shipped in the built frontend

The frontend bundle includes these direct dependencies, installed from npm at
build time:

| Package | License |
| --- | --- |
| `@inator/ui-kit` | published with the kit (see below) |
| `@mmote/niimbluelib` (Niimbot printer protocol) | MIT |
| `jsqr` (QR code reading) | Apache-2.0 |
| `lean-qr` (QR code drawing) | MIT |
| `pinia` | MIT |
| `vue` | MIT |
| `vue-router` | MIT |

Their own runtime dependencies come along, each under its license as recorded
in `frontend/package-lock.json`; among them `crc-32` (Apache-2.0), the
CodeMirror and Lezer packages of the text editor (`@codemirror/*`,
`@lezer/*`, `crelt`, `style-mod`, `w3c-keyname`,
`@marijn/find-cluster-break`: MIT), `js-yaml`, `async-mutex`,
`eventemitter3`, `@capacitor/core` and `@capacitor-community/bluetooth-le`
(MIT) and `tslib` (0BSD).

`@inator/ui-kit` ships the **Inter** and **JetBrains Mono** variable fonts,
which their authors publish under the SIL Open Font License 1.1; the app uses
them for its interface and for printed labels.

<!-- TODO(kit-license): name the kits' license here (MIT proposed) once ui-kit and backend-kit
     publish it with a LICENSE file, and repin to that version. -->
`@inator/ui-kit` and `inator-backend-kit` are this project's shared kits.
Their license is published with each kit.

## Backend dependencies

The backend's Python dependencies (`inator-backend-kit`, see above; FastAPI,
SQLAlchemy, Alembic, asyncpg and the rest of `backend/uv.lock`) are installed
from their package indexes at build time and keep their own licenses. The
container image contains them unmodified; their license files are in the
image's `site-packages`.
