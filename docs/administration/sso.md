# Single sign-on (OpenID Connect)

Let people sign in to Thinginator with an OpenID Connect provider, such as
Authentik, instead of (or as well as) a password. The login page then shows a
**Sign in with …** button.

Single sign-on is off until `OIDC_ISSUER` and `OIDC_CLIENT_ID` are set. It is
configured entirely in the environment (`.env`, see
[Configuration](../install/configuration.md)). **Settings → Registration →
Single sign-on** only shows the settings and has a **Test** button.

## Set up with Authentik

1. **Create the provider.** In Authentik, go to *Applications → Providers →
   Create → OAuth2/OpenID Provider* and set:
   - Client type: *Confidential*.
   - Redirect URI (strict): `https://<your origin>/api/auth/oidc/sso/callback`
     (the admin page shows the exact one).
   - **Signing Key: pick one.** The built-in self-signed certificate is
     enough.
2. **Create the application.** Go to *Applications → Create*, pick that
   provider, and bind the users or groups who may sign in.
3. **Configure Thinginator.** Copy the provider's *OpenID Configuration
   Issuer* into `OIDC_ISSUER`, and its client ID and secret into
   `OIDC_CLIENT_ID` and `OIDC_CLIENT_SECRET`. Set
   `OIDC_BUTTON_LABEL=Authentik`, then restart.
4. **Test it.** As an admin, open **Settings → Registration → Single sign-on**
   and press **Test**.
5. **Link your account.** Go to **Settings → Account → Link**. It asks for
   your current password.
6. **Sign-out at Authentik** (on by default): leave the provider's *Post
   logout redirect URIs* **empty**, and set the application's *Launch URL* to
   `https://<your origin>/login` (Authentik's "Log back into" button).
7. **Optional: let Authentik end Thinginator sessions** when someone signs
   out at Authentik, a session is deleted or a user is deactivated. On the
   provider, set *Logout URI* to
   `https://<your origin>/api/auth/oidc/sso/backchannel-logout` and *Logout
   Method* to **Back-channel** (Authentik 2025.8 or later).

::: warning Pick a signing key
Without a signing key, Authentik signs ID tokens with HS256, and Thinginator
refuses those (it accepts only RS\*, PS\*, ES\* and EdDSA). **Test** then
says "pick a signing key in the provider".
:::

::: tip Why leave the post-logout redirect empty
A registered post-logout redirect URI makes Authentik demand an ID token,
which Thinginator does not keep.
:::

## Settings

| Setting | Default | What it does |
|---|---|---|
| `OIDC_ISSUER` | unset | The provider's issuer URL, `https://` only, exactly as its discovery document names it |
| `OIDC_CLIENT_ID` | unset | The client ID at the provider |
| `OIDC_CLIENT_SECRET` | unset | The client secret. Unset makes a public client (PKCE only). Never stored or shown |
| `OIDC_BUTTON_LABEL` | `SSO` | The provider's name on the login button: "Sign in with Authentik" |
| `OIDC_ENABLED` | `on` once configured | `off` hides the button and keeps the other values |
| `OIDC_AUTO_REGISTER` | `off` | `on` creates an account on the first sign-in of an identity nobody has linked |
| `PASSWORD_LOGIN` | `on` | `off` turns password sign-in off for everyone, but only once an admin has linked their own account |
| `PASSWORD_LOGIN_BREAK_GLASS` | `off` | Emergency only, see [Break-glass](#break-glass-emergency-only) |
| `OIDC_SYNC_PICTURE` | `on` | The provider's picture becomes the avatar at sign-in, unless one was uploaded; `off` turns this off |
| `OIDC_PICTURE_ALLOWED_NETWORKS` | unset | Networks the picture may come from besides the internet, e.g. `192.168.1.0/24` when the provider runs on your LAN |
| `OIDC_LOGOUT_AT_PROVIDER` | `on` | Signing out of a single sign-on session also signs out at the provider; `off` signs out of Thinginator only |
| `OIDC_SYNC_EMAIL` | `off` | `on` copies the provider's verified e-mail to the account at each sign-in, unless another account has it |
| `OIDC_GROUPS_CLAIM` | `groups` | The ID token claim that lists the user's groups |
| `OIDC_ADMIN_GROUPS` | unset | Comma-separated groups whose members are admins (see [Roles from groups](#roles-from-authentik-s-groups)) |
| `OIDC_ALLOWED_GROUPS` | unset | Comma-separated groups: a single sign-on outside them is refused |

If a value can't be used, the app does not start, and the log names the
variable.

Accounts are matched by the provider's subject only, never by e-mail.

## Roles from Authentik's groups

Authentik sends the user's group names in `groups` with the `profile` scope.

**`OIDC_ADMIN_GROUPS`**: at every single sign-on, the account's admin role is
set to match the groups exactly, also for the last admin.

- A password sign-in never changes a role. Keep one password-only admin if
  Authentik should not be able to take every admin away.
- A token without the groups claim changes nothing (the log warns).
- Each change is logged with the groups seen.
- Unsetting `OIDC_ADMIN_GROUPS` stops the syncing but gives no role back:
  another admin does that in **Settings → Users**.

**`OIDC_ALLOWED_GROUPS`**: a single sign-on outside these groups, or without
the groups claim, is refused at the login page. List the admin groups there
too.

::: details No admin left?
If no admin is left, only the database can make one:

```sql
UPDATE users SET is_admin = true WHERE username = '<name>';
```
:::

## Accounts made by single sign-on

With `OIDC_AUTO_REGISTER=on`, a new account has no password. Its username
comes from `preferred_username`:

- Cyrillic is transliterated with Ukraine's national system ("Юлія Їжак" →
  `yuliia-yizhak`).
- It is cut to 64 characters, and `-2`, `-3` and so on are added when the
  name is taken.

Once an account is linked, its owner can remove its password in **Settings →
Account**. An admin's password reset gives the account a password again.

## Profile pictures

When the provider sends a picture (`picture`), it becomes the account's
avatar at sign-in, unless someone uploaded a picture for the account. An
uploaded picture is never replaced; removing it brings the provider's picture
back at the next sign-in.

Authentik sends the picture chosen in its Avatars setting (*System →
Settings*, `gravatar,initials` by default):

- **Gravatar**: used when the e-mail address has one. Without one, the
  account keeps its initials, and Gravatar is asked again the next day (UTC).
  Gravatar's default image is never used.
- **Authentik's generated initials** (an SVG) are never used: the app shows
  its own initials instead.
- **A picture uploaded into Authentik** (for example a File field kept in a
  user attribute and sent as `picture` by a `profile` scope mapping) comes
  inside the sign-in token. Pictures up to about 550 KB work.

::: warning Large pictures break sign-in
A picture larger than about 550 KB makes the token too large: the sign-in
fails, the login page says Authentik's answer could not be verified, and the
log says the ID token is larger than 1048576 bytes.
:::

::: details How the picture is fetched
Thinginator downloads the picture itself, from `https://` addresses on the
internet only (or the networks in `OIDC_PICTURE_ALLOWED_NETWORKS`), at most
5 MB and within 5 seconds. If that fails, the sign-in goes on and the log
says why. A picture sent inline (`data:` PNG, JPEG, WebP or GIF) is used
without a download and checked like any other; a GIF becomes its first frame.
:::

## Break-glass (emergency only)

If the provider is down while `PASSWORD_LOGIN=off`:

1. Set `PASSWORD_LOGIN_BREAK_GLASS=1` and restart.
2. Sign in as an admin with your password.
3. Remove the variable and restart again.

::: warning
The variable lets only admins in, and each use is logged. Don't leave it set.
:::
