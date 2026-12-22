# Accounts and workspaces

One Thinginator server can hold many accounts, and each account can be in
several workspaces. A **workspace** is a separate inventory with its own
Things, places, classes, tags, lists, dashboards and label templates. You
share a workspace by inviting other accounts into it, each with a role.

## Accounts

The first account is created with the server's `BOOTSTRAP_CODE` and becomes
the **admin** (see [first start](../install/docker-compose.md#_4-create-the-first-account)).
Everyone else joins with an invite code, unless an admin opens registration.

### Invite someone to the server

1. Open **Settings → Invites** and create an invite code. It looks like
   `THING-XXXX-XXXX-XXXX`.
2. Copy it and send it: it is shown only once.
3. They use it to create an account on this server.

An invite code works for 7 days by default (`INVITE_TTL_DAYS`). The server
keeps only its hash.

### Your own account

| Page | What you can do |
| --- | --- |
| **Settings → Account** | Your profile, picture and password; link a [single sign-on](./sso.md) identity |
| **Settings → Sessions** | Every device you are signed in on; sign one out |
| **Settings → Preferences** | Your time zone and date format |

### For admins

Admins see two more sections in Settings.

**Users** lists every account, with when it joined and was last seen. A
row's **⋮** menu can:

- make an account an admin, or remove that (the last admin always stays);
- reset a password, with a one-time link valid for 24 hours. The account's API
  tokens keep working, unless you switch on **Also revoke all API tokens**: then
  they end when the link is used;
- disable an account (signed out everywhere, its API tokens deleted, no
  sign-in) and enable it again.

You can't do these to your own account.

**Registration** sets:

- the registration mode: invite only, open or closed;
- who may create invites: admins only, or everyone;
- the [single sign-on](./sso.md) settings, with a **Test** button.

### From the command line

The server's administrator can create accounts and set passwords in the app
container, from the directory with `docker-compose.yml`. This also works when
the only admin has lost their password. `docker compose exec` skips the
image's entrypoint, so run the app's own Python as the app's user:

```bash
# Create an account; --admin makes it an admin
docker compose exec --user 10001:10001 app /app/backend/.venv/bin/python \
  -m inator_backend_kit.accounts app.main:auth create --username casey [--admin]

# Give an account a new password
docker compose exec --user 10001:10001 app /app/backend/.venv/bin/python \
  -m inator_backend_kit.accounts app.main:auth set-password --username casey

# List the accounts: username, admin or -, created (UTC)
docker compose exec --user 10001:10001 app /app/backend/.venv/bin/python \
  -m inator_backend_kit.accounts app.main:auth list
```

- **create** follows the **Register** page's rules for names and passwords,
  without an invite whatever the registration mode. On a server with no
  account yet it makes the admin, and `BOOTSTRAP_CODE` stops working.
- **set-password** does what a reset link does: the account is signed out
  everywhere. Its API tokens keep working; add `--revoke-api-tokens` to end
  them too.

The password is asked twice and not shown; it is never an option on the
command line, where the process list and the shell history would keep it.
A script pipes it in instead, with `-T` and `--password-stdin`:

```bash
printf '%s\n' "$NEW_PASSWORD" | docker compose exec -T --user 10001:10001 app \
  /app/backend/.venv/bin/python -m inator_backend_kit.accounts app.main:auth \
  set-password --username casey --password-stdin
```

Each refusal has its own exit status: 3 the name is taken, 4 no such
account, 5 the name or password breaks the rules, 6 the database can't be
reached.

## Workspaces

Each account has its own personal workspace. Switch between your workspaces
in the account menu at the bottom of the sidebar, and press **New workspace**
there to make another one.

### Roles

| Role | Can |
| --- | --- |
| **Owner** | Everything an editor can, plus manage members and invites, import, and rename or delete the workspace |
| **Editor** | Add, change and delete Things, classes, tags, lists, label templates and shared dashboard pages; export |
| **Viewer** | Look at everything, print labels, and keep dashboard pages of their own |

### Share a workspace

Owners invite people who already have an account on this server:

1. Open **Settings → Member invites** and create an invite link.
2. Choose the role (**editor** or **viewer**) and how long it works (1 to 30
   days).
3. Copy the link and send it: it is shown only once. They open it while
   signed in.

**Settings → Members** lists who is in the workspace. Owners change roles and
remove members there. When an owner is removed, leaves or gets another role,
the invite links they made and nobody has used yet stop working. Disabling
an account ends its unused links too.

### Leave or delete a workspace

- **Leave**: any member can leave a workspace, except its last owner. Their
  API tokens stop working in it.
- **Delete**: an owner can delete a workspace after typing its name. All its
  Things, photos and documents are deleted with it.

::: info
Your own personal workspace can't be deleted or left.
:::

### Workspace settings

**Settings → General** holds the workspace's:

- name and picture;
- default currency;
- warranty windows: **Warranty ends soon** (30 days) and **Keep ended
  warranties on the dashboard** (7 days);
- default search and default classes for new Things;
- **Contents**: Import and Export.
