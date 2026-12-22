# Search

One search box finds Things by whatever you remember about them: a word from
the name, the maker, a serial number, a label number. Add a few terms and the
same box filters, sorts and switches the view.

![A search with filters, as a table](/screenshots/desktop-search.webp){.shot}

## Plain words

Type words, and every word must match. A word matches a Thing's name, maker,
model, serial number, label number or a class field's value.

Case and alphabet don't matter: «кабель» finds «Кабель USB-C», and «strasse»
finds «Straße».

## Search everything with `/`

Press `/` (outside a text field), or **Ctrl K** / **⌘K**, on any page to
search Things, places, lists, classes and the app's pages at once.

- Use the arrow keys and **Enter** to open a result.
- **See all** opens the Things page with your text.
- As you type, it suggests keys (`cla` → `class:`), and after `class:`,
  `tag:` and `place:` it suggests the workspace's classes, tags and places.

## Search terms

The same box takes terms. A few to start with:

| Search | Finds |
| --- | --- |
| `class:server` | Things of the class Server (and of classes that extend it) |
| `drive.capacity>=4` | Drives whose Capacity field is 4 (TB) or more: the class, a dot, the field |
| `tag:lab OR place:garage` | Things tagged lab, or in the garage |
| `status:wanted` | the wishlist |
| `has:children` | Things that hold Things: rooms, shelves, boxes |
| `in:"Gaming PC"` | anything inside a Thing called Gaming PC, at any depth |
| `warranty<+30d` | warranties that end within 30 days |
| `bought:2025` | bought in 2025 |
| `-tag:spare` | leave out what is tagged spare |
| `has:photo` | Things with a photo |
| `maintenance:overdue` | Things with overdue maintenance |
| `is:incomplete` | a required field or a slot is still empty |
| `sort:price layout:table` | sorted by price, shown as a table |
| `sort:changed:desc` | the last edited first (**Recently changed** in the Sort menu) |

To combine terms:

- a space between terms means all must match;
- `OR` means either may match;
- parentheses group terms;
- `-` in front of a term leaves its matches out.

Every key, operator and limit is in the
[query language reference](../reference/query-language.md).

## Where searches are used

A search is more than a box on the Things page:

- **Saved searches** are [lists](./lists.md) that find their Things anew each
  time they open.
- **Maintenance rules** watch a search and tell you when a Thing starts to
  match ([Maintenance](./maintenance.md)).
- **Dashboard cards** count, list, add up or chart what a search finds
  ([Dashboard](./dashboard.md)).

## The default search

The default search (**Settings → General**) applies under whatever you type
on the Things page. It starts as `status:owned`: what you own.

When you type a term about the same key, yours wins: typing `status:wanted`
replaces that part of the default search.
