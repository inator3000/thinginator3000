# Searching Things: the query language

The search box on the Things page takes plain words and **terms** such as
`drive.capacity>=4` or `warranty<+30d`. The same language drives saved
lists, maintenance rules, dashboard cards and the API (`GET /api/things?q=`),
so a search means the same everywhere.

This page lists every key and operator. For a gentle start, see the
[Search](../guides/search.md) guide.

## Words

Plain words find a Thing whose name, maker, model, serial number or label
number (`000-001`, `000001` or `1`) has them, in any case, or one of whose
class fields (text, link, number, date or choice; a yes/no answer is no word) does. A number word also finds a number
field equal to it (`24` finds a GPU with 24 GB). Each word must match,
anywhere it can: `asus rog` finds a Thing made by Asus whose motherboard
field says ROG. Quote a phrase to match it as one piece: `"rack 2"`.

## Keys

| Query | Finds |
| --- | --- |
| `class:server` | Things of the class Server or of a class that extends it (`class:storage` finds a Thing of SSD when SSD extends Storage) |
| `class:*`, `!class` | Things with any class, with none |
| `status:owned`, `status:owned\|wanted` | Things of that status (owned, wanted, gone); `\|` is "either" |
| `tag:lab`, `tag:*`, `!tag` | Things with the tag (whole name, any case) or with a tag below it (`tag:electronics` finds what is tagged Cables when Cables sits under Electronics), any tag, none |
| `place:garage` | Things anywhere inside a Thing whose name has "garage"; `place=garage` for the whole name |
| `!place`, `place:*` | Things at the top level, inside nothing (`has:children !place`: the top-level Things that hold Things); Things inside something |
| `list:"Wish list"`, `list=gifts` | The Things of the list of that name, whole, any case: a static list's items, or what a dynamic list's search and filters find now; `-list:gifts` the rest |
| `in:"Gaming PC"`, `in=rack` | Things anywhere inside a Thing whose name has the text (`=`: is the whole name), however deep (below) |
| `parent:rack`, `parent="rack 2"` | Things directly inside a Thing of that name (one level, not deeper) |
| `!parent`, `parent:*` | At the top level, inside nothing; inside something (the same as `!place` and `place:*`) |
| `is:incomplete`, `-is:incomplete` | Things a class of theirs asks for what they lack: a required field left empty, or a slot with fewer Things in it than its minimum (what the dashboard's Needs attention counts); the rest |
| `has:photo`, `-has:photo` | Things with at least one photo (a document is no photo); without one |
| `has:children`, `-has:children` | Things with something directly inside them (in a slot or not): the rooms, shelves and boxes that hold Things; with nothing inside |
| `maintenance:due` | Things with maintenance planned for a day at most 30 days from today, or one already passed (what Maintenance due and the Maintenance page's "30 days" count) |
| `maintenance:overdue` | Things with maintenance planned for a day that has passed |
| `maintenance:*`, `!maintenance` | Things with any maintenance planned (a day or none), with none |
| `name:rack`, `name="rack 2"` | Name has the text, name is the text |
| `maker:`, `model:`, `serial:`, `shop:`, `link:`, `notes:` | The same for those fields; `maker:*` filled, `!maker` empty |
| `currency:eur`, `currency=EUR` | The price's currency, the whole ISO 4217 code (`currency:eu` is refused); `!currency` none |
| `qty>1`, `quantity:2..10`, `qty=1` | The quantity as a number (`qty` and `quantity` are one key); every Thing has one |
| `added:2026-11`, `added>2026-10-01` | Added in that year, month or on that day, as `bought:` reads them; a day is a UTC day |
| `changed>-7d`, `changed:2026-11` | Last changed (any edit of the Thing), read as `added:` |
| `added>-7d`, `added:-7d`, `bought<-12m`, `added:-1y..-1m`, `warranty<+30d` | A relative date: so many days (`d`), weeks (`w`), months (`m`) or years (`y`) ago, or with `+` that long ahead (`warranty:-30d..+30d`); a month or year is a calendar one (a month from the 31st is the next month's last day); `:` is from then on, as `>=`; `=` and `!=` are refused. For `added` and `changed` it is that moment, for `bought`, `warranty` and a date field that day counted from today |
| `warranty<today`, `warranty<=today`, `bought:today`, `warranty:today..+30d` | Today, a day like `2026-11-30`: `<today` has passed, `<=today` takes today in, `>today` is after it. Today is your day: the time zone chosen in Preferences, else the one your browser reported, else UTC. A shared list's link counts from the day of whoever shared it. On `added` and `changed` it is that day as a UTC day, as `added:2026-11-30` reads |
| `asset:000-123`, `asset:123`, `!asset` | That asset id, whole (`asset:12` is not 123); `asset:*` any, `!asset` none; `=` and `!=` too |
| `price>1000`, `price<=500`, `price:400` | The price compared as a number (`price:>1000` says the same); `price:*`, `!price` |
| `bought:2025`, `bought:2025-06`, `bought=2025-06-14` | Bought in that year, month or on that day |
| `bought>2025-06`, `warranty<2026-01` | After the month (from July), before it; `>=` and `<=` take it in |
| `!warranty`, `!warranty:*`, `warranty:*` | No warranty date, one |
| `price:100..500`, `bought:2025-01..2025-06`, `gpu.vram:8..16` | Between the two, both ends counted (a year or month at either end is all of its days); after `:` or `=` only |
| `price>1000eur`, `price<500usd`, `price:100..500eur` | In that currency alone (any case); without one, the amount in any currency |

`class`, `status`, `tag`, `is`, `has` and `maintenance` also take `a|b|c`
(`has:photo|children`: either).

`in:` and `place:` find the same: what is inside a Thing of that name,
however deep (`in:"Gaming PC"` finds the motherboard and the RAM on it). The
Place filter writes `place=`; `in:` is typed. Neither finds the Thing named
itself. The suggestions offer the names of the Things that hold Things after
`place:`, `in:` and `parent:`; any Thing's name is taken.

Maintenance is planned while nobody has done or skipped it; one with no
day is planned but never due. Today is your day, as for `today` (the time
zone chosen in Preferences, else the one your browser reported, else UTC),
as the Maintenance due card and the Maintenance page count. `maintenance:` says nothing
of the Thing's status: Maintenance due and the Maintenance page count owned
Things only, as `status:owned maintenance:due` does.

`is:incomplete` is the dashboard's Needs attention: its count is what
`status:owned is:incomplete` finds (the card's own search with
`is:incomplete`, which its header opens).

A price is the amount as entered, for one of the Thing (`sort:price`
orders by the pieces there are now at that price). A plain amount compares in any
currency; a currency written after it (`1000eur`) keeps that one alone, as
`purchase.currency=eur` does. A range is in one currency: `1eur..5usd` is
refused, and so is a code that is no ISO 4217 currency (`1000eru`,
"Unknown currency") unless a Thing in the workspace is still priced in it
(saved before only ISO codes were taken); a real one no Thing is priced in
finds nothing. A quoted value is one value, never a range, so `price:"1..2"` is refused. A date is written `2025`, `2025-06` or `2025-06-14`.

## Details and Purchase & warranty

The built-in classes are named like a class (below): `details.<field>` and
`purchase.<field>`, any case, for their own fields and for those the
workspace added to them (Classes → Details), with the operators of the
field's type.

| Query | Is the same as |
| --- | --- |
| `details.manufacturer:"AMD"`, `details.maker:amd` | `maker:AMD` |
| `details.model:`, `details.serial_number:` (`details.serial:`) | `model:`, `serial:` |
| `details.quantity>=2` | `qty>=2` |
| `purchase.price>1000` | `price>1000` |
| `purchase.bought_on:2025` (`purchase.bought:`) | `bought:2025` |
| `purchase.warranty_until<2026` (`purchase.warranty<`) | `warranty<2026` |
| `purchase.shop:aliexpress` (`purchase.vendor:`) | `shop:aliexpress` |
| `purchase.currency=eur`, `purchase.link:ikea` | `currency=eur`, `link:ikea` |
| `details.firmware:1.2`, `purchase.order>5` | a field the workspace added, as a class field |

Each built-in field's key and the other names the search reads as it, as
the field declares them (`backend/app/application/builtin_fields.py`); the
search, `sort:`, the table, the suggestions and this table all read them from
there:

<!-- builtin-fields:start (scripts/export_builtin_fields.py writes this table) -->
| Field | Key | Also read as | `sort:` |
| --- | --- | --- | --- |
| Details → Quantity | `quantity:` | `qty:` | `sort:quantity` |
| Details → Manufacturer | `maker:` | `manufacturer:` | `sort:maker` |
| Details → Model | `model:` | — | `sort:model` |
| Details → Serial number | `serial:` | `serial_number:` | `sort:serial` |
| Purchase & warranty → Bought on | `bought:` | — | `sort:bought` |
| Purchase & warranty → Warranty until | `warranty:` | — | `sort:warranty` |
| Purchase & warranty → Shop | `shop:` | `vendor:` | `sort:shop` |
| Purchase & warranty → Link | `link:` | — | — |
| Purchase & warranty → Price | `price:` | — | `sort:price` |
<!-- builtin-fields:end -->

A term about a built-in field is the same key however it is written:
`maker:any` lets go of `details.manufacturer:amd`. A field the workspace
added to a block counts for a Thing that shows the block.

`details` and `purchase` are reserved: a class cannot be created, renamed
or imported under a name the search reads as either (`Details`, `PURCHASE`,
`details!`; `class.name_reserved`, "Reserved for the built-in Details
section"). An import brings such a class in as `Details (2)`. So
`details.*` and `purchase.*` always mean the built-in classes.

### `key:any`: no filter on a key

Every key, a class field's too, takes `any`: `status:any`, `is:any`,
`class:any`, `tag:any`, `place:any`, `name:any`, `maker:any`, `model:any`,
`serial:any`, `shop:any`, `qty:any`, `server.hostname:any`. It is no filter on that key, and it
lets go of the terms before it about that key alone: `status:wanted
status:any` finds every status (a term after it narrows again). It is how a
search undoes the workspace's default search for a key (below).

- `key:*` is different: the key has a value (`tag:*`, any tag).
- `key:"any"`, quoted, is the value "any" (`name:"any"`).
- `-key:any` leaves nothing out and is refused; so is `key=any`.

## The default search

The Things page lays what you type over the workspace's **default search**
(**Settings → General**; owners and editors change it). It starts as
`status:owned`: what you own.

- A typed term about a key replaces the default's terms about that key:
  `status:wanted` replaces `status:owned`, and `status:any` drops it. The
  default's other terms stay.
- An empty default searches everything.
- Saved searches, dynamic lists and links with a query of their own (`?q=`)
  search by that query alone.

When the default filters a typed search down to nothing, the page says what
each of the default's filters hides ("3 Wanted or Gone · Show them", "1
outside tag:home · Show it", or "Search without defaults" when there are
several). Each link puts that filter's `key:any` term into the box
(`tag:home` is dropped by `tag:any`). Terms on one key count as one filter;
a `sort:` or `layout:` term filters nothing and gets no link.

## Sorting: `sort:`

A `sort:` term orders what the rest of the query finds; it finds every
Thing itself.

- `sort:price` sorts from the smallest (earliest, A first); `sort:price:desc`
  from the largest, `sort:price:asc` says the first.
- The keys: `name`, `added` (when it was added), `changed` (when it was
  last edited), `bought`, `price` (its quantity at that price),
  `warranty`, `status`, `quantity` (`qty`), `maker`, `model`, `serial`, `shop`, `asset` (the asset id), `class` (the
  first applied) and `place` (the one it is directly in), or a class field
  named as in a field filter: `sort:drive.capacity:desc` (a number field as a
  number, a date as a date, a choice in the order of its options, a yes/no
  No before Yes, text in any case; a slot has no value and is refused).
  A built-in field sorts as its key (`sort:purchase.price` is
  `sort:price`, `sort:details.manufacturer` is `sort:maker`), one added to a
  built-in class as a class field (`sort:details.firmware`); the link and
  the currency have no sort. `sort:sum(price)` sorts by what a Thing and
  everything inside it add up to (Sums, below; `sort:total(price)` is the same).
- Things without the value come last either way; equal ones by name, then
  in a fixed order, so pages hold together.
- More `sort:` terms break ties in the order written:
  `sort:drive.capacity:desc sort:name`.
- `sort:` stands on its own at the top of the query: in `( )` (even around
  the whole query), beside `OR` or after `-` it is refused. `sort:any` lets
  go of the sorts before it.
- It comes before the list's own sort (`sort=` beside the query).
- In the default search it sorts the page until a typed `sort:` replaces it
  or `sort:any` drops it.
- A dynamic list keeps its sort in its query. A static list keeps its own
  order: it has no query.

**On the Things page**, the search is the one truth for the sort:

- The **Sort** menu offers **Name**, **Recently added**, **Recently
  changed**, **Bought**, **Price** and **Warranty ends**; Bought and
  Warranty ends only while the workspace shows those fields. Each starts the
  way you would look first: names A to Z, the newest added or the last
  edited first (`sort:changed:desc`), the last bought, the dearest, the
  warranty that ends soonest. The other sorts (status, quantity, class,
  place, maker, model, serial, shop, asset id, a class field) come from the
  table's headers or a typed term.
- The menu and its arrow show the first `sort:` term of the search
  (the default search's while the box has none; Name A to Z without any). A
  class field's or a column's sort shows as *Custom*, with its term in a tip.
- Picking a sort, or clicking a table header, writes the term into the box;
  the other `sort:` terms stay as tie-breakers. Picking the order the page
  has with nothing typed takes the typed terms out. The controls never write
  `sort:any`.
- The sort is not remembered apart from the search. A sort by a built-in
  field the workspace hides (`sort:warranty`) still orders the list, and the
  menu shows it as Custom.

::: details Older links and lists
An older address's `?sort=price&direction=desc` opens as that term. A dynamic
list saved sorted by a class field before `sort:` existed (`sort=field`)
opens with that sort in its search. A list kept with one of the older
one-way sorts (`created_desc`, `updated_desc`) was moved to `added` or
`changed`, newest first, when the database was upgraded; the API no longer
takes those two.
:::

## How the list shows: `layout:`

A `layout:` term says how the Things page shows what the rest of the query
finds, by the words of its view switcher: `layout:tree`, `layout:cards` or
`layout:table`, any case. A list with no tree (a list's own page, its public
link) shows `layout:tree` as rows. It finds every Thing itself.

- It stands on its own at the top of the query, as `sort:` does: in `( )`,
  beside `OR` or after `-` it is refused. So is any other value
  (`layout: takes tree, cards or table, not "grid"`) or operator
  (`layout=table`, `layout:*`).
- The last one written counts; `layout:any` lets go of those before it.
- The default search may hold one (`status:owned layout:cards`); a typed
  term replaces it, as for any key.
- A list with no table (a Thing's **Inside**) shows rows for `table`. A
  Thing's page keeps its own Rows / Cards choice, apart from the Things
  page's.
- The table's columns are not in the query (**Columns**, `?cols=`).

**On the Things page**, the search is the one truth for the view, as for the
sort:

- The view switcher (Tree, Cards, Table) shows the layout of the search (the
  default search's while what is typed names none), and picking a view writes
  the `layout:` term into the box. Picking the view the page has with nothing
  typed takes the typed term out.
- A layout changes how the list shows, not what it finds: the page asks the
  server nothing for it.
- Where nothing names a layout (the box emptied, a link, or a default search
  without one), the page shows the view last picked there, remembered in the
  browser. A pick inside a saved search changes that search alone.

**Dynamic lists** keep their view as the term in their search, and
**Update** saves the view the page shows. The server keeps a list's `view` in
step with its search's term, so the Lists page and the public link show the
list as the Things page does.

::: details Older links and lists
- A list saved before `layout:` existed (or whose search names none) opens
  with the view saved beside it written in as the term
  (`tag:lab layout:table`).
- An older address's `?view=table` (`?view=tree` or `?view=rows` mean
  `layout:tree`) opens as the term in the search, unless the search names
  its own; the address then says it in `q`.
- `layout:rows`, the term's older name, was rewritten as `layout:tree` in
  every stored search, and is now refused.
:::

## Class fields

A class field is written `<class>.<field>`, in any case, with every run of
spaces or punctuation in a name written as one `_`:

| Class | Field | In a search |
| --- | --- | --- |
| Memory module | Capacity | `memory_module.capacity` |
| Node.js box | Size (in) | `node_js_box.size_in` |

- Naming a field limits the search to Things of its class.
- A name with no letter in it (a field called "2024") can't be named; the
  suggestions leave such names out.
- So that each can be named, two classes, or two fields of one class, can't
  have names that differ only in case, spaces or punctuation ("Node js box"
  beside "Node.js box"); an import gives such a class a number. Where two
  were saved before that rule, `class:"Node.js box"` finds the class of that
  very name.

Server, Drive and Memory module, in the examples here, are classes a new
workspace starts with. GPU, Lens, SIM and Consumable stand for classes you
make yourself.

| Query | Finds | Field types |
| --- | --- | --- |
| `server.hostname:nas` | the value has "nas", in any case | text, link |
| `server.hostname="nas 01"` | the value is exactly that, in any case | text, link |
| `server.hostname!=nas` | filled, with another value | text, link, number, date, choice |
| `gpu.vram=12`, `gpu.vram:12` | the number equals 12 | number |
| `gpu.vram>=12`, `>`, `<`, `<=` | compared as numbers; the field's unit may follow (`12GB`), a comma is a decimal point | number |
| `lens.serviced:2025`, `:2025-06`, `=2025-06-14` | the date is within that year, month or day | date |
| `lens.serviced>2025-01-01`, `>=`, `<`, `<=`, `:-30d`, `:2024..2025` | compared as dates, as `bought` is: a period's whole days count, `-30d` is from 30 days ago on | date |
| `sim.expiry<today`, `sim.expiry<=today`, `sim.expiry<+60d`, `sim.expiry:today..+60d` | passed, passed or today, before 60 days from today, from today to 60 days on | date |
| `lens.mount:rf`, `lens.mount=RF`, `lens.mount!=RF` | the option is that one, in any case; one the field does not have is refused, naming its options | choice |
| `lens.stabilised:yes`, `:no`, `!=yes` | answered yes, answered no (`true`/`false` read the same); unanswered is `!lens.stabilised` | yes/no |
| `server.hostname:*` | filled | any |
| `!server.hostname` | empty: no value at all, or a blank one | any |
| `server.gpu:*`, `!server.gpu` | a slot with something in it, an empty slot | slot |
| `server.gpu:4090` | something in the slot whose name has "4090" (`=` for the whole name) | slot |

`!=` keeps only Things whose field is filled: an empty field is not "another
value". To keep the empty ones too (and Things of other classes), negate:
`-server.hostname=nas`.

## One field against another

After `<`, `<=`, `>` or `>=`, a value written as a field is that field of
the same Thing: each Thing is compared with itself.

| Query | Finds |
| --- | --- |
| `quantity<consumable.keep` | Things with fewer than their own Keep: low stock, one minimum per Thing |
| `class:consumable quantity<=consumable.keep` | the same, at the minimum too |
| `warranty<consumable.restock_by` | the warranty ends before the Restock by day |
| `bought<warranty`, `purchase.bought<purchase.warranty` | two built-in fields |

- A number is compared with a number (the quantity, the price, a number
  field, whatever its unit) and a date with a date (`bought`, `warranty`, a
  date field); anything else is refused, pointing at the field that does not
  fit. `added` and `changed` are moments: compare them with a date written out.
- A Thing without either value is not found: one with no Keep is not low.
  A class field counts only on Things of its class. `-quantity<consumable.keep`
  finds every Thing the term leaves out, those without a Keep too.
- Only the field's name: `"consumable.keep"` in quotes is text, and a word
  that is no field (`today`, `1000eur`) is a value as before.
- `:`, `=` and `!=` keep their value as written: `notes:quantity` finds the
  word. `key:<field` reads as `key<field`, as with a number.
- `sum(...)` is compared with a number only.

A maintenance rule with such a search (`class:consumable
quantity<consumable.keep`) lists every Thing below its own minimum; as it
compares no date, each is due today for as long as the rule finds it.

## Sums: `sum(...)` (also `total(...)`)

`sum(price)` is what a Thing and everything inside it add up to: the
Thing itself and every Thing below it, however deep, in a slot or not. It
is a key like any number's, a sort and a table column. `total(price)` is
the same key under its first name: searches, lists and links written with
it keep working, and a term about one is a term about the other
(`sum(price):any` lets go of `total(price)>1000`).

| Query | Finds or does |
| --- | --- |
| `sum(price)>2000`, `sum(price):500..2000`, `sum(price):>2000` | Things whose total compares so; every number operator and a range, as `price` takes them |
| `sum(price)>2000eur` | Compares the part priced in that currency alone (below) |
| `sum(price):*`, `!sum(price)` | Something in it (itself included) has a price; nothing has |
| `sum(qty)>=10` (`sum(quantity)`) | The pieces: its quantity and that of everything inside |
| `sum(memory_module.capacity)>=128`, `sum(memory_module.capacity)>=128GB` | A number field, as `memory_module.capacity` takes it, unit and all |
| `sort:sum(price):desc`, `sort:sum(drive.capacity)` | Sorts by the sum; those with none come last both ways, as any sort's |
| `-sum(price)>2000`, `sum(price):any` | Leaves out what it finds; no filter on it (it is a key of its own: `price:any` lets go of `price`, not of `sum(price)`) |

What counts:

- **What was paid.** `sum(price)` adds up every purchase of a Thing, each in
  its own currency: four sticks of RAM bought for 200 add 200, and still do
  when one is used up. A Thing with a price and no purchase recorded counts
  its price times its quantity.
- **Every piece.** A number field counts times the Thing's quantity (two sticks
  of 32 GB add 64), and `sum(qty)` counts pieces.
- **The Thing's own status.** A Thing below counts when it has the status of
  the Thing totalled: an owned server's total is what it and its owned
  contents cost (the value its page shows with itself), not the upgrade
  wanted for it; a wanted build's is its wanted parts; a sold PC's what went
  with it.
- **A number field** counts for the Things that have its class (a field
  added to Details or Purchase: that show the block) and a value. A Thing
  with nothing to add up has no total: `!sum(...)` finds it.
- **Numbers only.** `sum( )` adds up `price`, `qty` and number fields; any
  other key, a text or link field and a slot are refused, in the name written (`sum( ) adds up
  numbers: Server.Hostname is a text field`). There is no `max( )` or
  `min( )`.
- **Currencies are never added together**, nor converted. Where everything
  priced in a Thing's subtree is in one currency, that sum is its total.
  Where several are (a box in euros holding a cable bought in dollars), it
  has no one total: no amount finds it (`sum(price)>50`, in any currency
  added up), it sorts after every total, and `sum(price):*` still finds it.
  A currency after the amount compares that currency's part alone:
  `sum(price)=107eur` finds the box by what is in euros,
  `sum(price)>20usd` by what is in dollars. A range is in one currency, as
  for `price`.

`sum(` only reads as one with a whole field inside and nothing between:
`sum(ram OR cpu)` is still the word "sum" and a group. A total with
nothing to compare it with is refused (`sum(price) is compared, as in
sum(price)>1000, or sorted by: sort:sum(price)`).

In the table and on the cards, **Price (sum)** (Columns, right after Price) shows
`sum(price)`, each currency apart (`€1,760 + $30.50`); a sort by
`sum(drive.capacity)` brings in **Capacity (sum)** while it sorts, and the
address can name any sum as a column (`?cols=name,sum(qty)`; a link or a
saved list with `total(qty)` opens with the same column). Its
header sorts by the term, from the largest first. A CSV of the table has
the column too, headed `Price (sum)`, as `1760.00 EUR + 30.50 USD`.

The server reads every `sum(...)` of a query, its filters and its sorts,
from one recursive walk of the workspace's tree (each Thing with itself and
what is below it), summed per Thing and joined, not walked once per Thing;
on 10,000 Things four levels deep a page sorted by `sum(price)` comes in
under 200 ms on PostgreSQL. A table's total columns are read for the page's
Things alone.

## Combining

- A space between terms: all of them (`class:server !server.gpu`).
- `OR`, upper case: either. It binds tighter than the space, so
  `class:gpu OR class:server status:wanted` is wanted GPUs and servers.
- Parentheses group: `(class:gpu status:wanted) OR server.gpu:*`.
- A leading `-` leaves out what the term or group finds: `-tag:old`,
  `-(a OR b)`. A run of dashes counts once per dash: `--tag:old` keeps
  what `tag:old` finds, `---tag:old` leaves it out.
- Quotes keep spaces and the language's characters as text:
  `server.hostname:"nas (old)"`, `"12:30"`. Inside quotes `\"` is a
  quote and `\\` a backslash.
  A quote is never text on its own, even right after a word: an inch mark
  is written `"3.5\""` (or `name:"3.5\""`). `3.5"` opens a quote that is
  never closed, and the message says how to write it.
  One quoted phrase is plain text, whatever it holds; the place
  picker sends what is typed in its search that way.

A word that only looks like a key stays text: a key has a letter in it, so
`12:30` and `1:2` search for those characters. `foo:bar` with no key `foo`
is a mistake (quote it to search for it).

## Mistakes and limits

A query the server can't read answers 422:

```json
{"detail": {"code": "thing.query_invalid",
            "message": "There is no class \"srv\"",
            "params": {"start": 6, "end": 9}}}
```

`start` and `end` are the span of the query the message is about, counted in
Unicode code points, end exclusive. On the Things page, that span is
underlined in red and the message shows under the search box while it is
focused or under the pointer; **Escape** or a click elsewhere puts it away.
The "N things" line keeps the last count meanwhile.

| Limit | Value |
| --- | --- |
| Length | 500 characters (a NUL in one answers 422) |
| Terms | 40 |
| Levels of parentheses | 8 |

Class and field names resolve only within the workspace asked about, and
every value reaches the database as a bound parameter.

**Renames.** Renaming a class, one of its fields or a list writes the new name
into every search the workspace keeps: maintenance rules, dynamic lists (with
their columns and sort), dashboard cards and tiles, and the default search.

- Names are found as the search reads them, so `class:SIM`, `sim.expiry`,
  `sort:sim.expiry`, `sum(sim.cost)` and `quantity<sim.keep` all follow, and
  `sim_tray.depth` or the plain word `sim` stays.
- A name of several words is written in quotes after `class:` and `list:`, and
  with `_` before a dot (`memory_module.speed`). `list:tools|gifts` becomes
  `(list:"Hand tools" OR list:gifts)`, since a quoted name does not go beside `|`.
- A search that would go past 500 characters keeps the old name, and says that
  it no longer reads.
- A search in an address you bookmarked or in a file you exported is not the
  workspace's to change.

**Lists in a query.** `list:` names a list by its name. Once the list is
deleted, the query names no list and answers `There is no list "…"` (a
dashboard card shows that and offers to edit its query).

- A dynamic list's own search can't name a list (saving one answers 422), so
  a list never reads itself.
- One saved some other way is refused where it is named, as is a list whose
  search no longer reads (`The search of the list "…": …`, at the `list:`
  term).

::: details Accessibility of the error
The search field is `aria-invalid` and described by the message, and a polite
live region speaks the message as it comes.
:::

## The filter bar and the Filters panel

The Things page's filters are the query's own terms: a filter shows the term
it finds in the search box, and a pick writes the term into it. The panel and
the box always read the same, both ways.

### Class, Status, Tag and Place

Each shows the one top-level `class:`, `status:`, `tag:` or `place=` term that
names one value (not negated, not in a group or an `OR`), and writes it into
the box.

- **Place** writes `place=` with the place's whole name. A place that shares
  its name with another is searched by its id instead (`?place=<id>`), so only
  the path you picked comes.
- A `place:` term finds what is inside every Thing whose name holds the
  value, and shows no place picked.
- Each filter set shows as a chip under the toolbar; its **×** takes the term
  out.

### The Filters panel

On a desktop the panel has two columns: Class, Status, Place, Tag,
Incomplete and Photo; then Price, the four dates and Maintenance. A phone
shows one column in that order. A window too short for the panel scrolls it.

| Control | Shows and writes |
| --- | --- |
| Only: Incomplete | `is:incomplete` |
| Photo: Any, With, Without | none, `has:photo`, `-has:photo` (beside `has:children`, which stays); both terms at once, or `has:photo\|children`, show Any |
| Maintenance | Any, Planned `maintenance:*`, Due in 30 days `maintenance:due`, Overdue `maintenance:overdue`, None planned `!maintenance` |
| Price From/To | `price:100..500`, `price>=100`, `price<=500` (one term) |
| Bought, Warranty, Added, Changed From/To | `bought:2025-03-01..2025-04-30`, `bought:2025-03-01` (one day), `bought>=2025-03-01`, `bought<=2025-04-30` |

How the From/To fields read the search:

- A year or a month shows as its first and last day (`bought:2025` is
  2025-01-01 to 2025-12-31); `>` and `<` show as the day after or before.
  Several terms on one key show together (`added>=… added<=…`).
- A term the two fields can't say leaves them empty: a relative date
  (`added>-7d`), an amount in one currency (`price>100eur`), `price>100`,
  `*`, a quoted value, or two terms for one end.
- A negated term, one in a group or an `OR`, and `!=` are not the panel's:
  they are not shown, and a pick keeps them. For example,
  `bought>=2025-01-01 -bought:2025-06` shows From 2025-01-01, and a To picked
  writes `bought:2025-01-01..… -bought:2025-06`.
- A pick replaces the key's top-level terms with its one. Each From bounds
  its To and the other way round (a Price From over its To comes back down
  to it).

**Reset** takes these out too, and the **Filters** button counts each.

The panel has no control for:

- the keys the box's plain words already find (`name`, `maker`, `model`,
  `serial`, `shop`, `notes`, `link`, `asset`);
- `in:` and `parent:` (the **Place** filter does that), `list:` (the list
  switcher opens a list) and `currency` (`price>100eur`);
- `sort:` and `layout:`, whose Sort menu and view switcher sit beside the
  panel.

### What the address says

The page opens on `status:owned` when its address says nothing of
what to find: no `q`, `status`, `tag`, `place` or `list`. That address leaves
the default query out (unless a place is picked by its id, `?place=`). Any
other query is written in the address, the empty one too (`?q=`, as **All
things** writes it), so a reload or **Back** keeps it. A dynamic list opened
by `?list=<id>` is applied before the page asks for any Thing.

An older link's `?status=` and `?tag=` come in as those terms; a
`?place=<id>` still searches within that place until another is picked.

## For other lists (a table view, dynamic lists, dashboard cards)

::: info For developers
This section is for code that reads queries. The server parses every query in
`backend/app/application/thing_query`, so every list that takes a query means
the same by it.
:::

`app.application.thing_query` is the one reader:

```python
from app.application import thing_query

node = thing_query.parse(text)                       # QueryError(message, start, end)
catalog = await thing_query.load_catalog(db, workspace_id)
catalog.lists.update(await thing_query.load_lists(db, workspace_id, thing_query.named_lists(node)))
where = thing_query.compile_query(node, catalog, workspace_id)  # a condition on Thing
statement = select(Thing).where(Thing.workspace_id == workspace_id, where)
# or, in one step:
where = await thing_query.condition(db, workspace_id, text)
```

`parse` needs no database, so a dynamic list can be checked when it is saved;
`thing_query.referenced_fields(node, catalog)` lists the class fields a query
names, in order (the columns a table of its results would show first).

The Things table names its class-field columns the same way
(`thing_query.find_path(catalog, "drive.capacity")`):

- `GET /things?fields=drive.capacity` returns each Thing's value of that field.
- `sort=field&sort_field=drive.capacity` (or `sort:drive.capacity` in the query,
  `thing_query.sort_terms(node, catalog)`) sorts by it: a number field as a
  number, a date as a date, a choice in its options' order, a yes/no No
  before Yes, text in any case, and Things without a value last in both
  directions.
- `fields=sum(price)` (or `sum(qty)`, `sum(drive.capacity)`; `total(...)` alike,
  each keyed as asked) returns each Thing's sum as text: `1760.00 EUR`, each
  currency apart as `107.00 EUR + 30.00 USD`, a number without trailing
  zeros, and `null` with nothing to add up.
- A list ordered by a query's `sort:` terms is read with
  `query_order(terms, workspace_id, query.totals)` and
  `queries.joined(statement, order)`, so its totals' sums share the walk of
  its filters.
- A built-in column's path (`sort_field=details.manufacturer`) sorts as that
  column does (`thing_query.builtin_sort`), as `sort:details.manufacturer`
  does; one with no sort of its own (`purchase.link`) sorts by name.
- A dynamic list keeps its query as text, and its columns and sort by the same
  paths. A field deleted since shows as an empty column and sorts by name.
