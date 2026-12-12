import { firstQueryValue, useStoredChoice } from '@inator3000/ui-kit/v2'
import { computed, ref, watch } from 'vue'
import { type LocationQuery, useRoute, useRouter } from 'vue-router'
import type { ThingSortKey, ThingSummary } from '../api/contracts'
import { lineTotal } from './currency'
import type { Layout } from './thingQuery'
import { formatDate, thingTotal } from './things'

export type ThingView = 'rows' | 'tree' | 'cards' | 'table'
const THING_VIEWS: readonly ThingView[] = ['rows', 'tree', 'cards', 'table']

/**
 * A view as a page shows it: the Things page has a tree where every other
 * list has rows (one stored choice, one value in a saved view), and a list
 * without a table (a Thing's Inside) shows rows for it.
 */
export function shownView(view: ThingView, { table = true, tree = false } = {}): ThingView {
  if (view === 'rows' || view === 'tree') return tree ? 'tree' : 'rows'
  return !table && view === 'table' ? 'rows' : view
}

/** A view as a saved list keeps it: the tree is the Things page's rows. */
export function savedView(view: ThingView): Exclude<ThingView, 'tree'> {
  return view === 'tree' ? 'rows' : view
}

/**
 * Where the Things page remembers the view picked there: what it shows while
 * its search names no layout (`layout:`). The search says the view, as it
 * says the sort (`ThingsView`).
 */
const THINGS_VIEW_KEY = 'thinginator.view'
/**
 * Where a Thing's page remembers the view of its Inside and slots: one for
 * every Thing, apart from the Things page's, which offers a table and a tree
 * that a Thing's page shows as rows.
 */
const THING_PAGE_VIEW = {
  key: 'thinginator.thing.view',
  views: ['rows', 'cards'] as const satisfies readonly ThingView[],
}

function queryView(value: LocationQuery[string] | undefined): ThingView | null {
  const asked = firstQueryValue(value)
  return isOneOf(THING_VIEWS, asked) ? (asked as ThingView) : null
}

/** The Things page's remembered view (rows, the tree; cards; the table). */
export function useStoredThingsView() {
  return useStoredChoice<ThingView>(THINGS_VIEW_KEY, THING_VIEWS, 'rows')
}

/**
 * Where the Things page's tree once remembered its last Open all or Close
 * all. A Close all kept there closed every search after it, the way to the
 * matches too: the tree no longer remembers it, and the key goes.
 */
const OLD_TREE_SWEEP_KEY = 'thinginator.tree.sweep'

/** Forgets the Open all or Close all an earlier version kept (`OLD_TREE_SWEEP_KEY`). */
export function forgetTreeSweep() {
  try {
    globalThis.localStorage?.removeItem(OLD_TREE_SWEEP_KEY)
  } catch {
    // Storage refused (a private window's): nothing was kept there either.
  }
}

/** A `layout:` term's view on the Things page. */
export function layoutView(layout: Layout): ThingView {
  return shownView(layout, { tree: true })
}

/** A view as a `layout:` term says it: rows, the first view, are the tree. */
export function viewLayout(view: ThingView): Layout {
  return view === 'rows' ? 'tree' : view
}

/**
 * The layout an older address asked the Things page for (`?view=table`,
 * `?view=tree`), for the page to write into its query; null for none, or a
 * stale or hand-edited one.
 */
export function askedLayout(asked: LocationQuery): Layout | null {
  const view = queryView(asked.view)
  return view ? viewLayout(view) : null
}

/**
 * The view of a Thing's Inside and slots (rows; cards), remembered between
 * visits, one for every Thing and apart from the Things page's, so a choice
 * made on one never changes the other. `?view=cards` in the address is shown
 * (a shared link opens as it was sent, and so does Back) but not remembered:
 * only a choice made on the page is. Rows, the first, stays out of the address.
 */
export function useThingView() {
  const route = useRoute()
  const router = useRouter()
  const stored = useStoredChoice<ThingView>(THING_PAGE_VIEW.key, THING_PAGE_VIEW.views, 'rows')
  // What the address asks for, until a choice is made here.
  const asked = ref<ThingView | null>(queryView(route.query.view))
  watch(
    () => route.query.view,
    (value) => {
      asked.value = queryView(value)
    },
  )
  const view = computed<ThingView>({
    get: () => shownView(asked.value ?? stored.value, { table: false }),
    set: (next) => {
      stored.value = next
      asked.value = null
    },
  })
  watch(view, (next) => {
    const shown = next === 'rows' ? undefined : next
    if (route.query.view !== shown) {
      void router.replace({ query: { ...route.query, view: shown } })
    }
  })
  return { view }
}

export type ThingSortField = 'name' | 'added' | 'changed' | 'bought' | 'price' | 'warranty'
export type ThingSortDirection = 'asc' | 'desc'
/** The Sort menu's fields, in its order, each with the pill's word and the menu's line. */
export const SORT_MENU: readonly { value: ThingSortField; label: string; menuLabel: string }[] = [
  { value: 'name', label: 'Name', menuLabel: 'Name' },
  { value: 'added', label: 'Added', menuLabel: 'Recently added' },
  { value: 'changed', label: 'Changed', menuLabel: 'Recently changed' },
  { value: 'bought', label: 'Bought', menuLabel: 'Bought' },
  { value: 'price', label: 'Price', menuLabel: 'Price' },
  { value: 'warranty', label: 'Warranty', menuLabel: 'Warranty ends' },
]
const SORT_FIELDS: readonly ThingSortField[] = SORT_MENU.map((one) => one.value)
const SORT_DIRECTIONS: readonly ThingSortDirection[] = ['asc', 'desc']
// Where a field starts when it is picked: A–Z, the newest, the last edited, the last bought,
// the dearest, the one ending soonest.
const NATURAL_DIRECTION: Record<ThingSortField, ThingSortDirection> = {
  name: 'asc',
  added: 'desc',
  changed: 'desc',
  bought: 'desc',
  price: 'desc',
  warranty: 'asc',
}
// The built-in field a sort goes by, where the workspace may hide it (price always shows).
const SORT_COLUMNS: Partial<Record<ThingSortField, string>> = {
  bought: 'purchased_at',
  warranty: 'warranty_until',
}

/** Where a sort by `key` starts when it is picked (A to Z for any but the menu's own fields). */
export function naturalDirection(key: string): ThingSortDirection {
  return isOneOf(SORT_FIELDS, key) ? NATURAL_DIRECTION[key as ThingSortField] : 'asc'
}

function isOneOf<T extends string>(choices: readonly T[], value: string | null | undefined) {
  return (choices as readonly (string | null | undefined)[]).includes(value)
}

/** The menu's fields whose column the workspace's pages show (`hidden`, its columns left out). */
export function offeredSorts(hidden: readonly string[]): ThingSortField[] {
  return SORT_FIELDS.filter((one) => {
    const column = SORT_COLUMNS[one]
    return !column || !hidden.includes(column)
  })
}

/**
 * A sort of Things remembered between visits under `key` (`<key>.field`,
 * `<key>.direction`), offering only the fields whose column the workspace shows.
 */
export function useStoredSort(key: string) {
  const field = useStoredChoice<ThingSortField>(`${key}.field`, SORT_FIELDS, 'name')
  const direction = useStoredChoice<ThingSortDirection>(`${key}.direction`, SORT_DIRECTIONS, 'asc')
  const pick = (next: ThingSortField) => {
    field.value = next
    direction.value = NATURAL_DIRECTION[next]
  }
  /** The fields offered: not one whose column the workspace's pages leave out. */
  const hidden = ref<readonly string[]>([])
  const offered = computed(() => offeredSorts(hidden.value))
  /** Leaves out the sorts by these `columns`; a list sorted by one goes back to names. */
  const leaveOut = (columns: readonly string[]) => {
    hidden.value = columns
    if (!offered.value.includes(field.value)) pick('name')
  }
  return { field, direction, pick, offered, leaveOut }
}

/** What a price, bought or warranty sort goes by, where a list can show it beside the Thing (nothing for another sort). */
export function sortFigure(field: string, thing: ThingSummary): string {
  if (field === 'price') return thingTotal(thing)
  if (field === 'bought') return formatDate(thing.purchased_at)
  if (field === 'warranty') return formatDate(thing.warranty_until)
  return ''
}

/** A name as text to collate, not to compare by code unit. */
type Collated = { collate: string }
type SortKey = (string | bigint | number | Collated)[]

// Names compare as the server's database collation (en_US.UTF-8, glibc) orders
// them, as near as a browser gets: accents after the plain letter, punctuation
// ignored, Cyrillic after Latin with і and ґ in their alphabetical place.
const names = new Intl.Collator('en', { ignorePunctuation: true })

/** A total in whole cents, as the server compares it whatever the currency; null without a price. */
function totalCents(thing: Pick<ThingSummary, 'price' | 'quantity'>): bigint | null {
  if (thing.price === null) return null
  const total = lineTotal(thing.price, thing.quantity)
  return total ? BigInt(total.replace('.', '')) : null
}

/**
 * The sort keys the server orders `GET /things` by (`app/application/things/queries.py`),
 * each with its direction: a Thing with no price or no warranty after all the others
 * either way, then the value, then the id, so a list sorted here (a slot's Things,
 * which come with the Thing) reads close to the order the server gives one (Inside):
 * the same for prices, warranties and dates, and for names as near as `names` gets
 * to the database's collation.
 */
function sortKey(
  field: ThingSortField,
  direction: ThingSortDirection,
  thing: ThingSummary,
): { key: SortKey; directions: ThingSortDirection[] } {
  if (field === 'added')
    return { key: [thing.created_at, thing.id], directions: [direction, direction] }
  if (field === 'changed')
    return { key: [thing.updated_at, thing.id], directions: [direction, direction] }
  if (field === 'price') {
    const cents = totalCents(thing)
    return {
      key: [cents === null ? 1 : 0, cents ?? 0n, thing.id],
      directions: ['asc', direction, direction],
    }
  }
  if (field === 'warranty') {
    return {
      key: [thing.warranty_until === null ? 1 : 0, thing.warranty_until ?? '', thing.id],
      directions: ['asc', direction, direction],
    }
  }
  // As the server's column sorts: no date after the others either way, then
  // the date, then the name and the id from the start.
  if (field === 'bought') {
    return {
      key: [
        thing.purchased_at === null ? 1 : 0,
        thing.purchased_at ?? '',
        { collate: thing.name.trim().toLowerCase() },
        thing.id,
      ],
      directions: ['asc', direction, 'asc', 'asc'],
    }
  }
  return {
    key: [{ collate: thing.name.trim().toLowerCase() }, thing.id],
    directions: [direction, direction],
  }
}

/** `things` in the order a list sorted by `field` and `direction` shows them. */
export function sortThings<T extends ThingSummary>(
  things: readonly T[],
  field: ThingSortField,
  direction: ThingSortDirection,
): T[] {
  const keyed = things.map((thing) => ({ thing, ...sortKey(field, direction, thing) }))
  keyed.sort((a, b) => {
    for (let i = 0; i < a.key.length; i++) {
      const [x, y] = [a.key[i], b.key[i]]
      const order =
        typeof x === 'object' && typeof y === 'object'
          ? names.compare(x.collate, y.collate)
          : x === y
            ? 0
            : x < y
              ? -1
              : 1
      if (order) return a.directions[i] === 'desc' ? -order : order
    }
    return 0
  })
  return keyed.map(({ thing }) => thing)
}

/** A sort of Things remembered between visits (a Thing's Inside, a class's slots). */
export type StoredSort = ReturnType<typeof useStoredSort>

/** What SortControls shows and changes: a stored sort, or the Things page's `sort:` term. */
export interface SortModel {
  /** A field of the menu's, or any other sort key (`maker`, `server.ram`). */
  field: { readonly value: string }
  direction: { value: ThingSortDirection }
  /** The menu's fields on offer. */
  offered: { readonly value: readonly string[] }
  pick(value: string): void
}

// A table's column sorts beside the menu's: its built-in columns. A class field's
// (`server.ram`) is a `sort:` term in the query.
const COLUMN_SORTS: readonly string[] = [
  'status',
  'quantity',
  'maker',
  'model',
  'serial',
  'class',
  'place',
]
const FIELD_PATH = /^[\p{L}\p{N}_-]{1,200}\.[\p{L}\p{N}_-]{1,200}$/u

/** Whether a sort key is a class field's (`server.ram`). */
function isFieldSort(value: string | null | undefined): value is string {
  return !!value && FIELD_PATH.test(value)
}

/** A sort only the table's headers give: a built-in column's (`maker`). */
function isColumnSort(value: string | null | undefined): value is string {
  return !!value && COLUMN_SORTS.includes(value)
}

/** What `GET /things` is asked for to sort by `key`. */
export function apiSort(key: string): { sort: ThingSortKey; sort_field?: string } {
  if (FIELD_PATH.test(key)) return { sort: 'field', sort_field: key }
  return { sort: key as ThingSortKey }
}

/**
 * The sort an address from before `sort:` asked for (`?sort=price&direction=desc`,
 * `?sort=maker`, `?sort=server.ram`), for the page to write into its query: null
 * for none, the default order (names A to Z), or a stale or hand-edited one.
 */
export function askedSort(
  asked: LocationQuery,
): { key: string; direction: ThingSortDirection } | null {
  const key = firstQueryValue(asked.sort)?.toLowerCase()
  if (!key || !(isOneOf(SORT_FIELDS, key) || isColumnSort(key) || isFieldSort(key))) return null
  const way = firstQueryValue(asked.direction)
  const direction = isOneOf(SORT_DIRECTIONS, way)
    ? (way as ThingSortDirection)
    : naturalDirection(key)
  return key === 'name' && direction === 'asc' ? null : { key, direction }
}
