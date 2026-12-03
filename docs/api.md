# API and tokens

Everything the web app does goes through the same HTTP API, under `/api`.
Scripts reach it with an API token.

## Reference

- Swagger UI at `/docs` and ReDoc at `/redoc` on your install (on unless
  `ENABLE_API_DOCS=0`).
- `/openapi.json`, always served; the same schema is in this repository as
  [`openapi.json`](openapi.json).

## Tokens

Create one in **Settings → API tokens**: a name, when it expires (90 days by
default, or a number of days or years, or never) and the workspace it acts
in (the open one preselected). A token acts as its account with that
account's role in that one workspace, so a viewer's token can only read. The
token is shown once; copy it then.

The list shows the account's tokens of every workspace it is in, when each
expires and when it was last used. Revoke one there. Leaving a workspace
stops the tokens that act in it, and a password change can revoke all of
them ("Also revoke all API tokens").

## Calling the API

Send the token in `X-API-Token`:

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
  --data-urlencode 'q=class:server ram>=64' --data-urlencode 'limit=50'

# One Thing by its label number
curl -H "X-API-Token: $TOKEN" https://things.example.com/api/things/by-asset/000-042

# The whole workspace as a ZIP (owners and editors)
curl -H "X-API-Token: $TOKEN" -o export.zip https://things.example.com/api/export
```

A signed-in browser session picks its workspace with the `X-Workspace-ID`
header; a token needs none, since it belongs to one workspace.

Tokens are managed with a signed-in session only (`POST /api/tokens` takes
`name`, `expiresIn` as `"<n>d"`, `"<n>y"` or `"never"`, and an optional
`workspaceId`; `GET /api/tokens` lists, `DELETE /api/tokens/{id}` revokes).
Account routes (password, notifications, sessions, the account's picture)
refuse workspace tokens.

## Errors and limits

An error answers JSON whose `detail` holds a stable `code`
(`thing.not_found`, `import.busy`, …), a `message` and, where it helps,
`params`: `{"detail": {"code": "thing.has_children", "params": {"children_count": 2}, …}}`. Busy or limited
routes answer 429 or 503 with `Retry-After`: exports (6 a minute per
client), the `/` search (120 a minute per member), uploads and imports
under load, and the public list routes (see [configuration.md](configuration.md#public-list-links)).
