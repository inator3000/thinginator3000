# Single sign-on (OpenID Connect)

Thinginator can sign people in with an OpenID Connect provider, Authentik
first. It is off until `OIDC_ISSUER` and `OIDC_CLIENT_ID` are set. All of it is
configured in the environment (`.env`, see [Configuration](../install/configuration.md)); Settings → Registration → Single
sign-on only shows the settings and has a **Test** button.

| variable | default | meaning |
|---|---|---|
| `OIDC_ISSUER` | unset | the provider's issuer URL, `https://` only, exactly as its discovery document names it |
| `OIDC_CLIENT_ID` | unset | the client ID at the provider |
| `OIDC_CLIENT_SECRET` | unset | the client secret; unset makes a public client (PKCE only). Never stored or shown |
| `OIDC_BUTTON_LABEL` | `SSO` | the provider's name on the login button: "Sign in with Authentik" |
| `OIDC_ENABLED` | `on` once configured | `off` hides the button and keeps the other values |
| `OIDC_AUTO_REGISTER` | `off` | `on` makes an account on the first sign-in of an identity nobody has linked |
| `PASSWORD_LOGIN` | `on` | `off` turns password sign-in off for everyone, but only once an admin has linked their own account |
| `PASSWORD_LOGIN_BREAK_GLASS` | `off` | emergency only, see below |
| `OIDC_SYNC_PICTURE` | `on` | the provider's picture becomes your avatar when you sign in, unless you uploaded one; `off` turns this off |
| `OIDC_PICTURE_ALLOWED_NETWORKS` | unset | networks the picture may come from besides the internet, e.g. `192.168.1.0/24` when the provider runs on your LAN |
| `OIDC_LOGOUT_AT_PROVIDER` | `on` | signing out of a single sign-on session also signs out at the provider (its "You've logged out" page); `off` signs out of Thinginator only |
| `OIDC_SYNC_EMAIL` | `off` | `on` copies the provider's verified e-mail to the account at each sign-in, unless another account has it |
| `OIDC_GROUPS_CLAIM` | `groups` | the ID token claim that lists the user's groups |
| `OIDC_ADMIN_GROUPS` | unset | comma-separated groups: at each single sign-on, a member is an admin and a non-member is not (see below) |
| `OIDC_ALLOWED_GROUPS` | unset | comma-separated groups: a single sign-on outside them is refused (see below) |

If a value cannot be used, the app does not start, and the log names the
variable.

In Authentik:

1. Go to *Applications → Providers → Create → OAuth2/OpenID Provider*. Set:
   - Client type: *Confidential*.
   - Redirect URI (strict): `https://<your origin>/api/auth/oidc/sso/callback`,
     the one the admin page shows.
   - **Signing Key: pick one.** The built-in self-signed certificate is enough.
     Without a key, Authentik signs ID tokens with HS256, and Thinginator
     refuses those (it accepts only RS*, PS*, ES* and EdDSA). Test then says
     "pick a signing key in the provider".
2. Go to *Applications → Create*, pick that provider, and bind the users or
   groups who may sign in.
3. Copy the provider's *OpenID Configuration Issuer* into `OIDC_ISSUER`, and
   its client ID and secret into `OIDC_CLIENT_ID` and `OIDC_CLIENT_SECRET`.
   Set `OIDC_BUTTON_LABEL=Authentik`, then restart.
4. As an admin, open Settings → Registration → Single sign-on and press
   **Test**.
5. Then go to Settings → Account → Link. This asks for your current password.
6. Signing out at Authentik too (on by default): leave the provider's
   *Post logout redirect URIs* **empty** (a registered one makes Authentik
   demand an ID token Thinginator does not keep), and set the application's
   *Launch URL* to `https://<your origin>/login` (its "Log back into" button).
7. Optional, so Authentik can end Thinginator sessions (sign-out at
   Authentik, a deleted session, a deactivated user): on the provider set
   *Logout URI* `https://<your origin>/api/auth/oidc/sso/backchannel-logout`
   and *Logout Method* **Back-channel** (Authentik 2025.8 or later).

**Roles from Authentik's groups.** Authentik sends the user's group names in
`groups` with the `profile` scope. With `OIDC_ADMIN_GROUPS` set, every
single sign-on makes the admin role match the groups exactly, also for the
last admin; a password sign-in never changes a role, so keep one
password-only admin if Authentik should not be able to take every admin
away. A token without the groups claim changes nothing (the log warns), and
each change is logged with the groups seen. With `OIDC_ALLOWED_GROUPS` set,
a single sign-on outside them, or without the groups claim, is refused at
the login page; list the admin groups there too. Unsetting
`OIDC_ADMIN_GROUPS` stops the syncing but gives no role back: another admin
gives it in Settings → Users, and with no admin left only the database can
(`UPDATE users SET is_admin = true WHERE username = '<name>';`).

Accounts are matched by the provider's subject only, never by e-mail.

The provider's picture: when the provider sends one (`picture`), it becomes
the account's avatar at sign-in, unless the account has a picture someone
uploaded; that one is never replaced, and removing it brings the provider's
picture back at the next sign-in. Thinginator fetches it itself, from
`https://` addresses on the internet only (or the networks in
`OIDC_PICTURE_ALLOWED_NETWORKS`), at most 5 MB and 5 seconds; if that fails,
the sign-in goes on and the log says why. Authentik sends the picture from
its Avatars setting (System → Settings, `gravatar,initials` by default):

- A Gravatar is used when the e-mail address has one. Without one, the
  account keeps its initials (Gravatar's default image is never used), and
  Gravatar is asked again the next day (UTC).
- Authentik's generated initials (an SVG picture) are never used: the app
  shows its own initials without a picture.
- A picture sent inline (`data:` PNG, JPEG, WebP or GIF) is used without a
  download, checked like any other (a GIF becomes its first frame).
- A picture uploaded into Authentik (for example a File field kept in a
  user attribute and sent as `picture` by a `profile` scope mapping) comes
  inline inside the sign-in token. Pictures up to about 550 KB work. A
  larger one makes the token too large: the sign-in fails, the login page
  says Authentik's answer could not be verified, and the log says the ID
  token is larger than 1048576 bytes.

An account made with `OIDC_AUTO_REGISTER=on` has no password. Its username
comes from `preferred_username`:

- Cyrillic is transliterated with Ukraine's national system ("Юлія Їжак" →
  `yuliia-yizhak`).
- It is cut to 64 characters, and `-2`, `-3` and so on are added when the
  name is taken.

Once an account is linked, its owner can remove its password in Settings →
Account. An admin's reset code gives the account a password again.

**Break-glass (emergency only).** If the provider is down while
`PASSWORD_LOGIN=off`:

1. Set `PASSWORD_LOGIN_BREAK_GLASS=1` and restart.
2. Sign in as an admin with your password.
3. Remove the variable and restart again.

The variable lets only admins in. Each use is logged.
