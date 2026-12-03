# Notifications

Thinginator tells you when maintenance is due or overdue, when a
[rule](./maintenance.md#rules) finds a Thing, and once a day in a digest. It
sends in the app, over Web Push to your browsers and phones, and over ntfy.

![Settings → Notifications](/screenshots/desktop-notifications.webp){.shot}

## Channels

The bell at the top of the sidebar (the top bar on a phone) is the account's
inbox. **Settings → Notifications** chooses, per event (maintenance due,
overdue, a rule finding a Thing, the daily digest) and channel, what is sent:

- **In the app:** the bell.
- **Push:** Web Push to the browsers and phones listed under Devices. Install
  the app from the browser (Add to Home Screen on a phone) for push on
  mobile; each device turns notifications on for itself, and can be renamed,
  tested or removed there.
- **ntfy:** each account sets its own topic URL (`https://ntfy.sh/<topic>`,
  or a server of your own; Generate fills a random ntfy.sh topic) and an
  optional access token, which is stored encrypted and never shown again.

**Quiet hours** hold push and ntfy (never the in-app list) until they end.

## The daily digest

Off until an account turns it on. At the time the account picks (09:00 by
default), on its time zone from Settings → Preferences, it sends one
notification per workspace with something overdue or due today ("2 overdue,
1 due today"), which opens the Maintenance page. It also says once when a
rule newly finds a Thing. Each day's digest replaces the one before, and a
restart never sends a day's twice.

## For the server's operator

Web Push needs no setting: the first start creates the install's key,
`web-push-vapid.key`, in the `data-encryption-keys` volume. **Back it up with
the keyring** ([Backup and restore](../install/backup-and-restore.md)): a new key
makes every device turn notifications on again.

### ntfy on your own network

Topic URLs reach public addresses only, over https. For a self-hosted ntfy on
a private network, name the network in `.env`:

```dotenv
NTFY_ALLOWED_NETWORKS=192.168.1.0/24
# optional: refused even inside it
# NTFY_BLOCKED_NETWORKS=192.168.1.1/32
```

Plain http is accepted only to an IP address inside a listed network
(`http://192.168.1.20/things`); a name needs https. Loopback is reachable only
when `127.0.0.0/8` or `::1` is listed, cloud metadata addresses never, and
IPv4-mapped or NAT64 IPv6 addresses count as the IPv4 address they carry. An
invalid entry stops the start with a message naming the variable.
