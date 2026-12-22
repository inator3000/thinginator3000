# Classes

A **class** says what kind of Thing something is (Server, Phone, SIM card,
Radiator valve) and gives its Things fields of their own, such as a server's
RAM or a SIM card's expiry date. A Thing can carry several classes, and a
class can extend another.

![The Classes page](/screenshots/desktop-classes.webp){.shot}

**Classes** in the menu lists them as a tree, with how many Things each has.
A new workspace starts with a few classes: Desktop PC, Laptop, Server, Phone,
Display, Memory module and Drive.

::: info For administrators
To start new workspaces without these classes, set
`THING_STARTER_CLASSES=0` (see [Configuration](../install/configuration.md#workspaces)).
:::

## Create a class

1. On the **Classes** page, press **New class**.
2. Give it a **Name**. Optionally pick a class it **Extends**, a **Name
   template** and a **Description**.
3. Add fields. Each field has a name and a type:
   - **Text**;
   - **Number**, with an optional unit such as `GB`;
   - **Link**: an `http(s)` address that opens in a new tab;
   - **Date**: a day;
   - **Choice**: one of up to 100 options you list;
   - **Yes/No**.
4. Drag fields by their handle to set their order. The Thing's page, its form
   and the table's columns follow that order.

A field can also be required (a Thing missing it **needs attention**), have a
default value, and follow or copy the value of another field.

![The class editor](/screenshots/desktop-class.webp){.shot}

To search by a class field, name the class and the field: `drive.capacity>=4`,
`lens.mount:rf`, `sim.expiry<+60d`, or `!server.hostname` for an empty one. A
slot is searched by what is in it: `server.ram:*` is filled, `!server.ram`
empty.

## Slots

A field can be a **slot** that other Things fill: a server's RAM or power
supply, a camera's lens.

- A slot has a required minimum and an optional maximum.
- It lists the classes it accepts: Storage takes HDD, SSD and NVMe, and
  anything else is flagged.
- You fill slots from the Thing's page by picking a Thing you have. A Thing
  put in a slot moves inside that Thing. For a part you haven't added yet,
  add it first, then pick it.
- The list offers your stock first: Things of several, then loose ones.
  A single Thing already in another Thing's slot comes last, marked
  **will move**, with the slot it is in.

### Fill slots from a pack

Parts bought together, such as a 5-fan pack, can stay one Thing until you
fit them.

1. Add one Thing for all of them, for example **Arctic P12 Pro PST** with
   quantity **15**, and record the purchase once: three packs as a total
   price, with the receipt as a document.
2. On the server's page, fill a fan slot and pick that Thing. It leads the
   list, marked **×15** and **takes one**: one of the 15 goes into the slot,
   and the dialog says so before you confirm.
3. Repeat for every slot.

Each fan that goes into a slot becomes a Thing of its own:

- It gets the next free label number, so it can carry its own label.
- It keeps the same details, warranty date, photos and documents, receipt
  included.
- Its purchase is its share of the pack: one fan at the price of one. The
  pack's purchase keeps the rest, so together they cost what you paid. Where
  the total does not divide evenly, the price of one can differ by a cent.
- Its history says which Thing it was split from, and that Thing's history
  says where it went.

The rest stay together as one Thing with a smaller quantity. To take several
out somewhere other than a slot, use **Move** and say how many (see
[Move, split, duplicate and delete](./things-and-places.md#move-split-duplicate-and-delete)).

## Classes that extend a class

A class can extend one other class: SSD extends Storage.

- Its Things get the parent's fields first. On a Thing's page the SSD card
  names each field alone; hovering a field says "From Storage", and a screen
  reader reads it with the field.
- They count as Storage wherever a class is matched: `class:storage`, a slot
  that accepts Storage, the dashboard's class counts.
- A chain is at most 5 classes long.

## Kinds and properties

Two ways to give Things more fields, for two different things to say:

- **A kind of thing: extend a class.** An SSD is a kind of Storage, so SSD
  extends Storage. Its Things are Storage too: `class:storage` finds them, a
  slot that accepts Storage takes them, and they count under Storage on the
  dashboard.
- **A property any kind can have: add another class.** Being on Zigbee,
  running on batteries or having an extended warranty says nothing about
  what a Thing is. Make each a class of its own (Zigbee device, Battery
  powered, Extended warranty) and give it to the Things that have it, beside
  their kind. Each shows as a block of its own on the Thing's page, and
  `class:battery_powered` finds every battery device, whatever its kind.

If "X is a kind of Y" reads true, X extends Y; otherwise give the Thing both
classes. The [demo](../demo.md)'s radiator valves carry Radiator valve,
Zigbee device and Battery powered.

Why a Thing is gone is a property too. Its status says only owned, wanted or
gone; to record a sale, make an ordinary class such as **Sold** (Sold to,
Sold for, Sold on) and give it to what you sold. `class:sold` then finds
them, and the demo's sold devices carry it.

## Names from the class

You can leave a Thing's name empty and let its class's **name template** name
it. For example, `{class} {maker} {model} {Capacity}` gives
`HDD WD Red 4 TB`, and the name stays up to date as the values change. A name
you type by hand stays as typed. See [Name templates](../reference/name-templates.md).

## Counted stock

For consumables (filters, batteries, coffee), set the class's **Stock** to
**Counted**.

- A counted Thing's quantity gets **−** and **+** buttons on its page, in the
  Things table and under a maintenance rule.
- Each press is saved at once, down to 0 ("out of stock").
- Add a minimum field of your own, such as `keep`, and the search
  `class:consumable quantity<consumable.keep` finds what is running low. A
  [maintenance rule](./maintenance.md) can watch that search for you.

## Details and Purchase & warranty

Two built-in classes hold what every Thing may have:

- **Details**: quantity, manufacturer, model, serial number.
- **Purchase & warranty**: bought on, warranty until, shop, link, price.

A workspace can hide their fields (quantity and price always stay), add
fields of its own to them, and put all their fields in one order
(**Classes → Details → Order**). A single Thing can drop either block.

## When fields change

A value is never lost when its field disappears from a Thing: a class
removed, a field deleted, or a type changed to one the value does not fit.
The value is kept as an **archived value**, listed on the Thing's page under
**Archived fields**, and comes back when a field of that name returns.

## Share classes as a file

- **Export**: **Classes → ⋮ → Export** writes all custom classes, or the ones
  you pick, to a `.classes.yaml` file. It holds no Things and no values.
- **Import**: takes such a file and previews what it adds. For each class the
  workspace already has, choose **Replace**, **Keep both** or **Skip**.

## Default classes for new Things

Owners and editors can set **Default classes for new things** in **Settings →
General**. The Add thing form then starts with those classes picked.
