import { firstQueryValue, useStoredChoice } from '@inator/ui-kit/v2'
import { computed, ref, watch } from 'vue'
import { type LocationQuery, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import type { ThingSortKey, ThingSummary } from '../api/contracts'
import { lineTotal } from './currency'
import { formatDate, thingTotal } from './things'

export type ThingView = 'rows' | 'cards' | 'table'
const THING_VIEWS: readonly ThingView[] = ['rows', 'cards', 'table']

/**
 * The rows/cards choice of every Things list (and the Things page's table):
 * remembered between visits, and `?view=cards` in the address (a shared link
 * opens as it was sent). A list without a table (`table: false`, a Thing's
 * Inside) shows rows while the remembered choice is the table.
 */
export function useThingView({ table = true }: { table?: boolean } = {}) {
  const route = useRoute()
  const router = useRouter()
  const stored = useStoredChoice<ThingView>('thinginator.view', THING_VIEWS, 'rows')
  const fromQuery = () => {
    const value = route.query.view
    if (isOneOf(THING_VIEWS, typeof value === 'string' ? value : null)) {
      stored.value = value as ThingView
    }
  }
  fromQuery()
  const view = computed<ThingView>({
    get: () => (!table && stored.value === 'table' ? 'rows' : stored.value),
    set: (next) => {
      stored.value = next
    },
  })
  watch(() => route.query.view, fromQuery)
  watch(view, (next) => {
    const shown = next === 'rows' ? undefined : next
    if (route.query.view !== shown) {
      void router.replace({ query: { ...route.query, view: shown } })
    }
  })
  return view
}

export type ThingSortField = 'name' | 'added' | 'bought' | 'price' | 'warranty'
export type ThingSortDirection = 'asc' | 'desc'
const SORT_FIELDS: readonly ThingSortField[] = ['name', 'added', 'bought', 'price', 'warranty']
const SORT_DIRECTIONS: readonly ThingSortDirection[] = ['asc', 'desc']
// Where a field starts when it is picked: A–Z, the newest, the last bought, the dearest, the one ending
// soonest.
const NATURAL_DIRECTION: Record<ThingSortField, ThingSortDirection> = {
  name: 'asc',
  added: 'desc',
  bought: 'desc',
  price: 'desc',
  warranty: 'asc',
}
// The built-in field a sort goes by, where the workspace may hide it (price always shows).
const SORT_COLUMNS: Partial<Record<ThingSortField, string>> = {
  bought: 'purchased_at',
  warranty: 'warranty_until',
}

function isOneOf<T extends string>(choices: readonly T[], value: string | null | undefined) {
  return (choices as readonly (string | null | undefined)[]).includes(value)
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
  const offered = computed(() =>
    SORT_FIELDS.filter((one) => {
      const column = SORT_COLUMNS[one]
      return !column || !hidden.value.includes(column)
    }),
  )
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

/** What SortControls changes. */
export type StoredSort = ReturnType<typeof useStoredSort>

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
export function isFieldSort(value: string | null | undefined): value is string {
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
 * How the Things list is sorted: remembered between visits, and `?sort=price&direction=asc`
 * in the address (a shared link opens as it was sent). A stale or hand-edited value is dropped.
 * A table's header may sort by any of its built-in columns (`?sort=maker`): that one holds for
 * the visit and the address, not between visits; picking a sort in the menu leaves it.
 * An address from before `sort:` (`?sort=server.ram`) leaves its class field in `fieldAsked`,
 * for the page to write into its query.
 */
export function useThingSort() {
  const route = useRoute()
  const sort = useStoredSort('thinginator.sort')
  const { field, direction } = sort
  /** A column sort from the table's header, over `field`. */
  const column = ref<string | null>(null)
  const pick = (next: ThingSortField) => {
    column.value = null
    sort.pick(next)
  }
  /** Sorts by a table column's `key` in `toward`. */
  const sortBy = (key: string, toward: ThingSortDirection) => {
    if (isOneOf(SORT_FIELDS, key)) {
      column.value = null
      field.value = key as ThingSortField
    } else if (isColumnSort(key)) {
      column.value = key
    } else {
      return
    }
    direction.value = toward
  }
  const key = computed(() => column.value ?? field.value)

  const askedField = firstQueryValue(route.query.sort)
  const askedDirection = firstQueryValue(route.query.direction)
  const fieldAsked = isFieldSort(askedField)
    ? {
        key: askedField.toLowerCase(),
        direction: (askedDirection === 'desc' ? 'desc' : 'asc') as ThingSortDirection,
      }
    : null
  if (isOneOf(SORT_FIELDS, askedField)) pick(askedField as ThingSortField)
  else if (isColumnSort(askedField)) sortBy(askedField, 'asc')
  if (!fieldAsked && isOneOf(SORT_DIRECTIONS, askedDirection))
    direction.value = askedDirection as ThingSortDirection

  /** For the address: nothing while the list is sorted as it is by default. */
  const query = computed(() =>
    key.value === 'name' && direction.value === 'asc'
      ? { sort: undefined, direction: undefined }
      : { sort: key.value, direction: direction.value },
  )
  /** For `GET /things`. */
  const api = computed(() => ({ ...apiSort(key.value), direction: direction.value }))
  // The address says how the list is sorted on a return visit too, and a menu link that would
  // drop it stays where it is instead of adding an entry the same as this one. A replace, because
  // the same guard sees a Back onto an older entry: redirected by a push, Back would never leave.
  const agrees = (asked: LocationQuery) =>
    asked.sort === query.value.sort && asked.direction === query.value.direction
  const page = route.path
  onBeforeRouteUpdate((to) => {
    if (to.path === page && !agrees(to.query)) {
      return { path: to.path, query: { ...to.query, ...query.value }, replace: true }
    }
  })
  if (!agrees(route.query)) {
    void useRouter().replace({ query: { ...route.query, ...query.value } })
  }
  return { ...sort, pick, sortBy, column, key, query, api, fieldAsked }
}
