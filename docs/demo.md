# Demo instance

`THING_DEMO=1` makes an instance a public demo, open to anyone through one
shared account; it is off by default, and a value other than `0` or `1` stops
the app at startup. With it on:

- every page, the sign-in page too, says "Demo — data resets every hour;
  don't enter anything private" and the time of the next reset;
- the sign-in page has a **Try the demo** button and names the shared account
  (`demo`, password `thinginator3000`); there is no sign-up;
- the server refuses uploads (photos, documents, Homebox and Thinginator
  imports, account and workspace pictures), changes to the account (sign-up,
  password, email, picture, linked sign-ins, its sessions list, signing out
  other devices), invites and members, new API tokens, deleting a workspace
  and the instance's administration, each with 403 `demo.disabled`, a message
  and `params.feature` (`uploads`, `account`, `sharing`, `tokens`,
  `workspace_delete`, `admin`, `outgoing`). The app's controls for them are off
  and say why; the server is the guard;
- notifications reach the bell only: no Web Push, no ntfy, and their test
  routes are refused;
- everything else works as it does anywhere.

`GET /api/demo` (no sign-in) says whether the instance is a demo, and then
`reset_minutes`, `next_reset_at`, `username` and `password`.
`THING_DEMO_RESET_MINUTES` (60) is how often the data is reset, counted from
midnight UTC; it must divide a day (30, 60, 120, …), and the reset's schedule
must match it.
