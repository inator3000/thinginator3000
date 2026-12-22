# Notifications

Thinginator tells you when maintenance is due or overdue, when a
[rule](./maintenance.md#rules) finds a Thing, and once a day in a digest if
you want one. Notifications arrive in the app, as push notifications on your
browsers and phones, and through ntfy.

![Settings → Notifications](/screenshots/desktop-notifications.webp){.shot}

## Choose what you get, and where

The bell at the top of the sidebar (the top bar on a phone) is your inbox in
the app.

In **Settings → Notifications**, choose for each event (maintenance due,
overdue, a rule finding a Thing, the daily digest) which channels it goes to:

- **In the app**: the bell.
- **Push**: push notifications to the browsers and phones listed under your
  devices.
- **ntfy**: your own [ntfy](https://ntfy.sh) topic.

**Quiet hours** hold push and ntfy notifications until they end. The bell
always gets them right away.

## Turn on push notifications

1. On a phone, first install the app from the browser (**Add to Home Screen**).
2. Open **Settings → Notifications** on that device and turn notifications on
   for it.
3. The device appears in your list of devices, where you can rename it, send
   a test, or remove it.

Each device turns notifications on for itself.

## Use ntfy

1. In **Settings → Notifications**, enter your topic URL:
   `https://ntfy.sh/<topic>`, or a topic on a server of your own.
   **Generate** fills in a random ntfy.sh topic.
2. If your topic needs one, add an access token. It is stored encrypted and
   never shown again.

## The daily digest

The digest is off until you turn it on. Once a day, at the time you pick
(09:00 by default, in the time zone from **Settings → Preferences**), it sends
one notification for each workspace where:

- something is overdue or due today, or
- a rule that is not muted finds a Thing, whether or not it is new.

For example: "2 overdue, 1 due today, 5 matching rules (1 new)". A Thing that
several rules find counts once. It opens the Maintenance page, and each day's
digest replaces the one before.

While a rule goes on finding a Thing, the digest comes every day.
[Snooze or ignore the Thing, or mute the rule](./maintenance.md#snooze-ignore-or-mute)
to stop that.

## For the server's operator

### Web Push key

Web Push needs no setting: the first start creates the server's key,
`web-push-vapid.key`, in the `data-encryption-keys` volume.

::: warning Back up the push key
Back it up together with the keyring ([Backup and restore](../install/backup-and-restore.md)).
With a new key, every device has to turn notifications on again.
:::

### ntfy on your own network

Topic URLs can reach only public addresses, over https. For a self-hosted
ntfy on a private network, list that network in `.env`:

```dotenv
NTFY_ALLOWED_NETWORKS=192.168.1.0/24
# optional: refused even inside it
# NTFY_BLOCKED_NETWORKS=192.168.1.1/32
```

- Plain http is accepted only to an IP address inside a listed network
  (`http://192.168.1.20/things`); a host name needs https.
- Loopback is reachable only when `127.0.0.0/8` or `::1` is listed.
- Cloud metadata addresses are never reachable.
- IPv4-mapped and NAT64 IPv6 addresses count as the IPv4 address they carry.
- An invalid entry stops the server from starting, with a message naming the
  variable.
