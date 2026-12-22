# Reverse proxy

The app speaks plain HTTP on port 9000. Anything beyond a LAN test needs a
reverse proxy with HTTPS in front of it: browser sessions use `Secure`
cookies by default, and the Scan page's camera and Bluetooth printing only
work over HTTPS.

## What the proxy must do

- **Serve the origin you named** in `BROWSER_SESSION_PUBLIC_ORIGIN`, exactly
  (scheme, host and port), and pass every path to the app: the web app, its
  API under `/api` and the public list links under `/l/` are one site.
- **Append or replace `X-Forwarded-For`** with the client's address, and set
  `X-Forwarded-Proto`. The app trusts these headers only from the addresses
  in `FORWARDED_ALLOW_IPS`.
- **Accept large uploads.** A photo or document may be up to 25 MiB
  (`THING_FILE_MAX_BYTES`), a Homebox or Thinginator import up to 1 GiB
  (`THING_IMPORT_MAX_BYTES`).

## Trusting the proxy

Compose binds the app's port to `127.0.0.1` (`APP_BIND_ADDRESS`), so a proxy
on the same host reaches it at `127.0.0.1:9000`.

`FORWARDED_ALLOW_IPS` trusts loopback and the default Docker bridge range
(`127.0.0.1,172.16.0.0/12`). Narrow it to the exact address or CIDR of your
proxy.

::: warning
Never set `FORWARDED_ALLOW_IPS=*` on an app port others can reach: anyone
could then claim any client address. Set `APP_BIND_ADDRESS=0.0.0.0` only for
an intentional direct or LAN exposure, such as a proxy on another machine.
:::

The default is meant for a port only this host can reach. Once you open the
port to a network, name the trusted addresses yourself: `127.0.0.1` when people
open the app directly, or your proxy's own address. A LAN can use `172.16.x` to
`172.31.x` addresses too. With the default, any device there could claim any
client address and so get round the sign-in limits.

## Caddy

```text
things.example.com {
    reverse_proxy 127.0.0.1:9000
}
```

Caddy gets the certificate, sets `X-Forwarded-For` and
`X-Forwarded-Proto`, and puts no limit on the request body.

## nginx

```nginx
server {
    listen 443 ssl;
    server_name things.example.com;
    # ssl_certificate and ssl_certificate_key as for your other sites

    client_max_body_size 1100m;   # imports up to 1 GiB

    location / {
        proxy_pass http://127.0.0.1:9000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Nginx Proxy Manager's default `client_max_body_size` is 2000m, enough for
the 1 GiB import limit.

## Without HTTPS on a LAN

A plain-HTTP install on a LAN must name its exact origin and acknowledge it:

```dotenv
APP_BIND_ADDRESS=0.0.0.0
FORWARDED_ALLOW_IPS=127.0.0.1
BROWSER_SESSION_PUBLIC_ORIGIN=http://192.168.1.20:9000
BROWSER_SESSION_ALLOW_INSECURE=1
```

Public HTTP origins are refused at start; only local and LAN hosts are
accepted in this mode.

## How sign-in uses the origin

If you move the app to another address, change
`BROWSER_SESSION_PUBLIC_ORIGIN` with it: sign-in and push notifications
depend on it.

::: details Cookies and tokens
Browser sign-in keeps access tokens in memory and refresh sessions in
host-only `HttpOnly`, `SameSite=Strict` cookies, `Secure` by default. The
origin is also the subject Web Push services see.
:::
