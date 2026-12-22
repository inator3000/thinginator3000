---
layout: home

hero:
  name: Thinginator 3000
  text: Everything you own, and where it is
  tagline: A self-hosted household inventory. Things inside things, classes with their own fields, maintenance that reminds you, QR labels and a search that answers.
  image:
    src: /logo.svg
    alt: Thinginator 3000
  actions:
    - theme: brand
      text: Get started
      link: /install/quick-start
    - theme: alt
      text: Try the demo
      link: https://demo.thing.inator3000.app
    - theme: alt
      text: What it is
      link: /overview

features:
  - icon: 📦
    title: Things inside things
    details: Rooms, shelves and boxes are Things, and any Thing holds others, without a depth limit. Where a thing is reads as its path, Garage › Rack › Box 3.
    link: /guides/things-and-places
  - icon: 🧩
    title: Classes and slots
    details: A class gives its Things fields of their own (text, number, date, choice, yes/no, link) and slots, such as a server's RAM, with how many it needs.
    link: /guides/classes
  - icon: 🔎
    title: A search that answers
    details: Plain words in any case and alphabet, or a query language, <code>drive.capacity&gt;=4</code> or <code>warranty&lt;+30d</code>. Lists, rules and dashboard cards all use it.
    link: /guides/search
  - icon: 🔧
    title: Maintenance and rules
    details: Planned and repeating maintenance with costs, rules that watch a search, and a daily digest in the app, over Web Push or ntfy.
    link: /guides/maintenance
  - icon: 🏷️
    title: Labels and Scan
    details: QR labels on A4 sheets or label-maker rolls, your own label templates, blank labels printed ahead, and printing to a Niimbot over Bluetooth.
    link: /guides/labels
  - icon: 🎁
    title: Lists and wishlists
    details: Saved searches and hand-picked lists. Share any list with a read-only link, and let friends reserve what they will bring.
    link: /guides/lists
---

<div class="home-shots">

![The dashboard on a desktop](/screenshots/desktop-dashboard.webp){.shot}

</div>

<div class="home-phones">

![The dashboard on a phone](/screenshots/phone-dashboard.webp)
![A Thing's page on a phone](/screenshots/phone-thing.webp)
![Maintenance on a phone](/screenshots/phone-maintenance.webp)

</div>

<div class="home-more">

## Runs on your own server

One container next to PostgreSQL, the bundled one or your own. Workspaces shared by invite with
owner, editor and viewer roles, single sign-on with OpenID Connect, an
installable web app with push notifications, and an HTTP API with tokens.
Import your Homebox export, and take everything out again as a ZIP or a CSV.

[Install with Docker Compose →](/install/docker-compose)

</div>
