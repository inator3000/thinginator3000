# Search

One search box finds Things by what you remember about them. Plain words
match a Thing's name, maker, model, serial number, label number or a class
field's value, in any case and any alphabet («кабель» finds «Кабель USB-C»,
«strasse» finds «Straße»); every word must match.

![A search with filters, as a table](/screenshots/desktop-search.webp){.shot}

## Search everything with `/`

Press `/` (outside a text field) or Ctrl K / ⌘K on any page to search Things,
places, lists, classes and the app's pages at once. Arrows and Enter open a
result; **See all** hands the text to the Things page. As you type, it
suggests keys (`cla` → `class:`) and the workspace's classes, tags and places
after `class:`, `tag:` and `place:`.

## The query language

The same box takes terms. A few to start with:

| Search | Finds |
| --- | --- |
| `class:server` | Things of the class Server (and of classes that extend it) |
| `class:server ram>=64` | Servers whose RAM field is 64 or more |
| `tag:lab OR place:garage` | Things tagged lab, or in the garage |
| `status:wanted` | the wishlist |
| `is:place` | the places |
| `in:"Gaming PC"` | anything inside a Thing called Gaming PC, at any depth |
| `warranty<+30d` | warranties that end within 30 days |
| `bought:2025` | bought in 2025 |
| `-tag:spare` | leave out what is tagged spare |
| `has:photo` | Things with a photo |
| `maintenance:overdue` | Things with overdue maintenance |
| `quantity<consumable.keep` | below their own minimum stock |
| `sort:price layout:table` | sorted by price, shown as a table |

Combine them with spaces (all must match), `OR`, parentheses and `-` to
leave out. Every key, operator and limit is in the
[query language reference](../reference/query-language.md).

## Where searches are used

A search is more than a box on the Things page:

- **Saved searches** are [lists](./lists.md) that find their Things anew each
  time they open.
- **Maintenance rules** watch a search and tell you when a Thing starts to
  match ([Maintenance](./maintenance.md)).
- **Dashboard cards** count, list, add up or chart what a search finds
  ([Dashboard](./dashboard.md)).
- **The default search** (Settings → General) lies under what you type on
  the Things page. At first it is `status:owned -is:place`: what you own,
  without the places. A typed `status:wanted` or `is:place` replaces its
  term about that key.
