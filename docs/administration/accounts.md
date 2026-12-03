# Accounts and workspaces

## Accounts

The first account registers with the server's `BOOTSTRAP_CODE` and is the
**admin** ([first start](../install/docker-compose.md#_4-create-the-first-account)).
Everyone else joins with an invite code, unless an admin opens registration.

**Settings → Invites** makes an invite code, `THING-XXXX-XXXX-XXXX`, for
someone to create an account here. It lasts `INVITE_TTL_DAYS` days (7 by
default) and is shown once: only its hash is stored.

### For admins

Admins see two more sections in Settings:

- **Users:** every account with when it joined and was last seen. Each row's
  ⋮ makes or removes an admin (the last admin stays), resets a password with
  a one-time link valid for 24 hours, or disables an account (signed out
  everywhere, its API tokens deleted, no sign-in) and enables it again. An
  admin cannot do these to their own account.
- **Registration:** the registration mode (invite only, open, closed), who
  may create invites (admins only, or everyone), and the
  [single sign-on](./sso.md) settings with a **Test** button.

### Your own account

**Settings → Account** has your profile, picture and password, and links a
single sign-on identity. **Settings → Sessions** lists every device you are
signed in on, and signs one out. **Settings → Preferences** sets your time
zone and date format.

## Workspaces

Everything (Things, places, classes, tags, lists, dashboards, label
templates) belongs to a **workspace**. Each account has its own; the account
menu switches between the workspaces it is in, and **New workspace** makes
another one.

### Roles

| Role | Can |
| --- | --- |
| **Owner** | everything an editor can, plus members, invites, import, renaming and deleting the workspace |
| **Editor** | add, change and delete Things, classes, tags, lists, label templates and shared dashboard pages; export |
| **Viewer** | look at everything, print labels, keep dashboard pages of their own |

### Sharing a workspace

Owners invite in **Settings → Member invites**: a link for someone with an
account on this server, as an editor or a viewer, valid 1 to 30 days and
shown once. They open it signed in. **Settings → Members** lists who is in
the workspace; owners change roles and remove members there.

Any member can leave a workspace, except its last owner; the API tokens that
act in it stop working. A workspace is deleted by an owner after typing its
name, with all its Things, photos and documents. Your own personal workspace
cannot be deleted or left.

### Workspace settings

**Settings → General** holds the workspace's name and picture, its default
currency, the warranty windows ("Warranty ends soon", 30 days; ended
warranties kept on the dashboard, 7 days), the default search, the default
classes for new things, and its contents: Import and Export.
