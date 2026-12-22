# API and tokens

Everything the web app does goes through the same HTTP API, under `/api`.
Your own scripts can use it too, with an API token that acts in one
workspace.

## API reference

- **Swagger UI** at `/docs` and **ReDoc** at `/redoc` on your install. Both
  are on unless the server sets `ENABLE_API_DOCS=0`.
- **`/openapi.json`** is always served. The same schema is in the repository
  as `docs/openapi.json`.

## Create a token

1. Open **Settings → API tokens** and create a token.
2. Give it a name, and choose when it expires: 90 days by default, a number
   of days or years, or never.
3. Choose the workspace it acts in (the open one is preselected).
4. Copy the token: it is shown only once.

A token acts as your account, with your role in that one workspace. A
viewer's token can only read.

## Manage tokens

The list in **Settings → API tokens** shows your tokens for every workspace
you are in, when each expires and when it was last used. Revoke a token
there.

Tokens also stop working when:

- you leave the workspace they act in;
- you change your password and tick **Also revoke all API tokens**.

## Call the API

Send the token in the `X-API-Token` header:

```bash
TOKEN=thing_...
curl -H "X-API-Token: $TOKEN" https://things.example.com/api/tokens/whoami
```

`whoami` answers the token's account (`username`), `token_name`,
`token_expires_at` and `workspace_id`. Every other route then acts in the
token's workspace, for example:

```bash
# Things the query language finds, 50 at a time (follow next_cursor for more)
curl -G -H "X-API-Token: $TOKEN" https://things.example.com/api/things \
  --data-urlencode 'q=drive.capacity>=4' --data-urlencode 'limit=50'

# One Thing by its label number
curl -H "X-API-Token: $TOKEN" https://things.example.com/api/things/by-asset/000-042

# The whole workspace as a ZIP (owners and editors)
curl -H "X-API-Token: $TOKEN" -o export.zip https://things.example.com/api/export
```

The `q` parameter takes the [query language](../reference/query-language.md).

::: details Sessions, token routes and account routes
- A signed-in browser session picks its workspace with the `X-Workspace-ID`
  header. A token needs none, since it belongs to one workspace.
- Tokens are managed with a signed-in session only: `POST /api/tokens` takes
  `name`, `expiresIn` (`"<n>d"`, `"<n>y"` or `"never"`) and an optional
  `workspaceId`; `GET /api/tokens` lists them; `DELETE /api/tokens/{id}`
  revokes one.
- Account routes (password, notifications and their devices, the daily
  digest, sessions, the account's picture) refuse workspace tokens.
:::

## Errors and limits

An error answers JSON whose `detail` holds a stable `code` (`thing.not_found`,
`import.busy`, …), a `message` and, where it helps, `params`:

```json
{"detail": {"code": "thing.has_children", "params": {"children_count": 2}, "message": "…"}}
```

Busy or rate-limited routes answer 429 or 503 with `Retry-After`. A client is
an IPv4 address, or an IPv6 network (/64), which one household or server has
to itself:

| Route | Limit |
| --- | --- |
| Exports | 6 a minute per client |
| The `/` search | 120 a minute per member |
| Uploads and imports | When the server is under load |
| Public list routes | See [Configuration](../install/configuration.md#public-list-links) |
