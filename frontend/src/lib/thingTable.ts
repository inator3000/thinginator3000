import { type ColumnPickerOption, type DataTableColumn, pinnedOrder } from '@inator3000/ui-kit/v2'
import { computed, ref, watch } from 'vue'
import { type LocationQueryRaw, useRoute, useRouter } from 'vue-router'
import { workspaceStore } from '../api/client'
import type { BuiltinClass, ThingClass, ThingListItem } from '../api/contracts'
import { everyBuiltinField } from './builtinFields'
import { formatMoney } from './currency'
import { fieldValueText } from './fieldValues'
import { refName, sumKey } from './thingQuery'
import { formatDate, STATUS_LABELS, thingTotal } from './things'

/**
 * The Things table's columns: a built-in one by its key (`maker`), a class
 * field by the path the search names it by (`server.ram`). Each built-in key
 * is also the sort its header asks the server for.
 */
interface BuiltinColumn {
  label: string
  align?: 'end'
  /** The built-in field whose hiding by the workspace leaves the column out. */
  hiddenWith?: string
  /** The direction a first press on the header sorts in. */
  first?: 'asc' | 'desc'
}

// The built-in fields the table has a column for, by key, with its header
// when it is shorter than the field's name; they stand in the spec's order
// (`builtinFields`: Details' then Purchase & warranty's), each left out with
// the field the workspace hides.
const FIELD_COLUMNS: Record<string, Omit<BuiltinColumn, 'hiddenWith'>> = {
  quantity: { label: 'Qty', align: 'end' },
  maker: { label: 'Maker' },
  model: { label: 'Model' },
  serial: { label: 'Serial' },
  bought: { label: 'Bought' },
  warranty: { label: 'Warranty' },
  price: { label: 'Price', align: 'end', first: 'desc' },
}

const BUILTIN_COLUMNS: Record<string, BuiltinColumn> = {
  name: { label: 'Name' },
  class: { label: 'Class' },
  place: { label: 'Place' },
  status: { label: 'Status' },
  ...Object.fromEntries(
    everyBuiltinField()
      .filter((field) => field.key in FIELD_COLUMNS)
      .map((field) => [
        field.key,
        { ...FIELD_COLUMNS[field.key], ...(field.hideable ? { hiddenWith: field.column } : {}) },
      ]),
  ),
  added: { label: 'Added', first: 'desc' },
  changed: { label: 'Changed', first: 'desc' },
}
export const DEFAULT_COLUMNS: readonly string[] = ['name', 'class', 'place', 'status', 'quantity']
/** At most this many columns, and class fields a list asks values of (the server's own limit). */
export const MAX_COLUMNS = 40
/** At most this many columns are pinned after Name, held at the table's left edge (the server's own limit). */
const MAX_PINS = 2
/** A hand-picked list's `#` column: its own order, and the table's sort by it. */
export const ORDER_COLUMN = '__order'
const FIELD_PATH = /^[\p{L}\p{N}_-]{1,200}\.[\p{L}\p{N}_-]{1,200}$/u
/** `sum(price)`, `sum(qty)`, `sum(server.ram)`: what a Thing and everything inside it add up to.
 * `total(...)` is the same column, read as `sum(...)` (`sumKey`). */
const TOTAL_PATH = /^(?:sum|total)\(([\p{L}\p{N}_-]{1,200}(?:\.[\p{L}\p{N}_-]{1,200})?)\)$/iu
/** The sums of built-in fields, as columns the picker offers. */
const BUILTIN_TOTALS: Record<string, BuiltinColumn> = {
  'sum(price)': { label: 'Price (sum)', align: 'end', first: 'desc' },
  'sum(qty)': {
    label: 'Qty (sum)',
    align: 'end',
    hiddenWith: 'quantity',
    first: 'desc',
  },
}

/** The field a `sum(...)` column adds up (`price`, `server.ram`), or null for another column. */
function totalOf(key: string): string | null {
  return TOTAL_PATH.exec(key)?.[1]?.toLowerCase() ?? null
}

/** A column whose values the list asks the server for: a class field, or a total. */
function isFieldColumn(key: string): boolean {
  return FIELD_PATH.test(key) || TOTAL_PATH.test(key)
}

/** A built-in column, a built-in total among them. */
function builtinColumn(key: string): BuiltinColumn | undefined {
  return BUILTIN_COLUMNS[key] ?? BUILTIN_TOTALS[sumKey(key)]
}

/** A column's label: its own, a class field's, or `RAM (sum)` for that field's sum. */
function columnLabel(key: string, fields: ReadonlyMap<string, FieldInfo>): string | undefined {
  const builtin = builtinColumn(key)
  if (builtin) return builtin.label
  const summed = totalOf(key)
  if (summed) {
    const label = fields.get(summed)?.label
    return label ? `${label} (sum)` : undefined
  }
  return fields.get(key)?.label
}

/** The field a column shows: its own, or the one a total adds up. */
function columnField(key: string, fields: ReadonlyMap<string, FieldInfo>): FieldInfo | undefined {
  return fields.get(totalOf(key) ?? key)
}

/** The columns `text` names (`name,class,server.ram`): known shapes only, each once, Name always. */
function parseColumns(text: string | null | undefined): string[] | null {
  if (!text) return null
  const keys = [
    ...new Set(
      text
        .split(',')
        .map((key) => key.trim())
        .filter((key) => key in BUILTIN_COLUMNS || isFieldColumn(key))
        .map((key) => (TOTAL_PATH.test(key) ? sumKey(key) : key)),
    ),
  ].slice(0, MAX_COLUMNS)
  if (!keys.length) return null
  return keys.includes('name') ? keys : ['name', ...keys.slice(0, MAX_COLUMNS - 1)]
}

/** The pins `text` names (`status,server.ram`): known shapes only, each once, never Name, two at most. */
export function parsePins(text: string | null | undefined): string[] {
  const keys = (text ?? '')
    .split(',')
    .map((key) => key.trim())
    .filter((key) => key !== 'name' && (key in BUILTIN_COLUMNS || isFieldColumn(key)))
    .map((key) => (TOTAL_PATH.test(key) ? sumKey(key) : key))
  return [...new Set(keys)].slice(0, MAX_PINS)
}

/** The `pins` among `columns`, in their order: a table holds only columns it shows, and keeps no others. */
export function shownPins(columns: readonly string[], pins: readonly string[]): string[] {
  return pinnedOrder(columns, pins, ['name']).pinned
}

/** The class fields among `columns`, which the list asks the server for. */
export function fieldColumns(columns: readonly string[]): string[] {
  return columns.filter(isFieldColumn)
}

export interface FieldInfo {
  label: string
  className: string
  unit: string | null
  number: boolean
  /** `text`, `number`, `url`, `date`, `choice` or `boolean`: how its cells read. */
  type: string
}

/** Every value field of the workspace's classes by its column key (slots have no
 * value to show), then the fields it added to Details and Purchase (`details.firmware`). */
export function classFieldColumns(
  classes: readonly ThingClass[],
  builtins: readonly Pick<BuiltinClass, 'key' | 'name' | 'custom_fields'>[] = [],
): Map<string, FieldInfo> {
  const out = new Map<string, FieldInfo>()
  const added = builtins.map((block) => ({
    name: block.key,
    label: block.name,
    fields: block.custom_fields,
  }))
  for (const cls of [...classes, ...added]) {
    for (const field of cls.fields) {
      if (field.type === 'item') continue
      const key = `${refName(cls.name)}.${refName(field.name)}`
      if (!out.has(key)) {
        out.set(key, {
          label: field.name,
          className: 'label' in cls ? cls.label : cls.name,
          unit: field.unit ?? null,
          number: field.type === 'number',
          type: field.type,
        })
      }
    }
  }
  return out
}

/** What the Columns picker offers: the built-in columns the workspace shows, then each class's fields. */
export function pickerOptions(
  fields: ReadonlyMap<string, FieldInfo>,
  hidden: readonly string[],
): ColumnPickerOption[] {
  // Price (sum) right after Price.
  const ordered = Object.entries(BUILTIN_COLUMNS).flatMap(([key, column]) =>
    key === 'price'
      ? [[key, column] as const, ['sum(price)', BUILTIN_TOTALS['sum(price)']] as const]
      : [[key, column] as const],
  )
  const builtin = ordered
    .filter(
      (entry): entry is readonly [string, BuiltinColumn] =>
        !!entry[1] && (!entry[1].hiddenWith || !hidden.includes(entry[1].hiddenWith)),
    )
    .map(([key, column]) => ({
      key,
      label: column.label,
      // Name stays at the table's left edge, first in Columns, before the pinned.
      ...(key === 'name' ? { locked: true, held: true } : {}),
    }))
  return [
    ...builtin,
    ...[...fields].map(([key, info]) => ({ key, label: info.label, group: info.className })),
  ]
}

/** The table's header for `columns`; a field another shown class also has is named with its class. */
export function tableColumns(
  columns: readonly string[],
  fields: ReadonlyMap<string, FieldInfo>,
): DataTableColumn[] {
  const labels = columns.map((key) => columnLabel(key, fields) ?? key)
  return columns.map((key, index) => {
    const builtin = builtinColumn(key)
    const label = labels[index] ?? key
    const twice = labels.filter((one) => one === label).length > 1
    const info = columnField(key, fields)
    return {
      key,
      label: twice && info ? `${info.className} ${label}` : label,
      sortable: true,
      align: builtin?.align ?? (info?.number ? 'end' : undefined),
      firstDirection: builtin?.first ?? (totalOf(key) ? 'desc' : 'asc'),
      minWidth: key === 'name' ? '12rem' : undefined,
    }
  })
}

/** At most this many of a class's fields come into the table on their own. */
const AUTO_FIELDS = 4

/**
 * What the query the list was loaded by does to the table: the one class it
 * finds (`class:server`) brings its first value fields (`auto`, in the
 * class's order), and a built-in column it fixes to one value (`fixed`:
 * Status under `status:owned`) has nothing to tell apart, so it is left out,
 * with what that one value is. Class is not fixed by `class:server`: a Thing
 * may have other classes too, and whether one does cannot be told from the
 * pages loaded so far. It stays, each cell naming the Thing's classes as
 * applied (the order a sort by Class goes by), the searched one dimmed
 * (`leftOut`).
 */
export interface QueryColumns {
  /** The class it finds alone, by its search name; null for none or several. */
  classRef: string | null
  auto: string[]
  fixed: Map<string, string>
  /** The class each Class cell dims, being every Thing's; null for none. */
  leftOut: { id: string; name: string } | null
}

export function queryColumns(
  classValue: string | null,
  status: ThingListItem['status'] | '',
  classes: readonly ThingClass[],
): QueryColumns {
  const fixed = new Map<string, string>()
  if (status) fixed.set('status', `all ${STATUS_LABELS[status]}`)
  const ref = classValue ? refName(classValue) : ''
  const cls = ref ? classes.find((one) => refName(one.name) === ref) : undefined
  if (!cls) return { classRef: null, auto: [], fixed, leftOut: null }
  const auto = cls.fields
    .filter((field) => field.type !== 'item')
    .map((field) => `${ref}.${refName(field.name)}`)
    .filter((key) => isFieldColumn(key))
    .slice(0, AUTO_FIELDS)
  return { classRef: ref, auto, fixed, leftOut: { id: cls.id, name: cls.name } }
}

/** What was chosen of a class's automatic columns while it was filtered: those turned off, and the order. */
export interface ClassColumns {
  off: string[]
  order: string[]
}

/** `key` into `out` after the nearest key before it in `order` that `out` has; at the end if `order` lacks it. */
function insertByOrder(out: string[], key: string, order: readonly string[]) {
  const at = order.indexOf(key)
  if (at < 0) {
    out.push(key)
    return
  }
  for (let index = at - 1; index >= 0; index -= 1) {
    const anchor = out.indexOf(order[index] as string)
    if (anchor >= 0) {
      out.splice(anchor + 1, 0, key)
      return
    }
  }
  out.unshift(key)
}

/**
 * The table's columns as the query shows them: those chosen (`chosen`), less
 * each the query fixes unless turned on under it (`shownFixed`), with the
 * class's automatic ones not turned off, after the chosen or where they
 * were put (`choice`).
 */
export function shownColumns(
  chosen: readonly string[],
  context: QueryColumns,
  choice: ClassColumns | null,
  shownFixed: readonly string[],
): string[] {
  const out = chosen.filter((key) => !context.fixed.has(key) || shownFixed.includes(key))
  const order = choice?.order ?? []
  const auto = context.auto
    .filter((key) => !choice?.off.includes(key) && !out.includes(key))
    .sort((a, b) => rank(order, a) - rank(order, b))
  for (const key of auto) insertByOrder(out, key, order)
  return out.slice(0, MAX_COLUMNS)
}

function rank(order: readonly string[], key: string): number {
  const at = order.indexOf(key)
  return at < 0 ? Number.MAX_SAFE_INTEGER : at
}

/**
 * A new order from the Columns picker (`next`, as shown) told apart: the
 * class's automatic columns are the class's choice (`choice`, null without
 * a class), one the query fixes shown or not is `shownFixed`'s, the rest
 * are the chosen; a fixed one left out stays among the chosen where it was,
 * for when the query no longer fixes it.
 */
export function pickedColumns(
  next: readonly string[],
  chosen: readonly string[],
  context: QueryColumns,
  shownFixed: readonly string[],
): { chosen: string[]; choice: ClassColumns | null; shownFixed: string[] } {
  const isAuto = (key: string) => context.auto.includes(key) && !chosen.includes(key)
  // A chosen one the query kept out and Columns just added back goes where it was.
  const returned = (key: string) =>
    context.fixed.has(key) && chosen.includes(key) && !shownFixed.includes(key)
  const base = next.filter((key) => !isAuto(key) && !returned(key))
  for (const key of chosen) {
    if (context.fixed.has(key) && !base.includes(key)) insertByOrder(base, key, chosen)
  }
  return {
    chosen: base.slice(0, MAX_COLUMNS),
    choice: context.classRef
      ? { off: context.auto.filter((key) => isAuto(key) && !next.includes(key)), order: [...next] }
      : null,
    // A fixed column is shown under the query from now on exactly when it is in `next`.
    shownFixed: [
      ...shownFixed.filter((key) => !context.fixed.has(key)),
      ...[...context.fixed.keys()].filter((key) => next.includes(key)),
    ],
  }
}

/**
 * The picker's options under the query: the class's automatic columns
 * marked "auto", and each chosen one the query keeps out noted with why
 * ("Hidden: all Owned").
 */
export function contextOptions(
  options: readonly ColumnPickerOption[],
  chosen: readonly string[],
  shown: readonly string[],
  context: QueryColumns,
): ColumnPickerOption[] {
  return options.map((option) => {
    if (context.auto.includes(option.key) && !chosen.includes(option.key)) {
      return { ...option, badge: 'auto' }
    }
    const value = context.fixed.get(option.key)
    if (value && chosen.includes(option.key) && !shown.includes(option.key)) {
      return { ...option, note: `Hidden: ${value}` }
    }
    if (option.key === 'class' && context.leftOut) {
      return { ...option, note: `All ${context.leftOut.name} (dimmed)` }
    }
    return option
  })
}

/** What a cell shows; empty (null, '') for the table's dash. */
export function cellText(
  thing: ThingListItem,
  key: string,
  fields: ReadonlyMap<string, FieldInfo>,
): string | null {
  switch (key) {
    case 'name':
      return thing.name
    case 'class':
      return thing.classes.map((cls) => cls.name).join(', ')
    case 'place':
      return thing.path.map((step) => step.name).join(' › ')
    case 'status':
      return STATUS_LABELS[thing.status]
    case 'quantity':
      return String(thing.quantity)
    case 'maker':
      return thing.manufacturer
    case 'model':
      return thing.model
    case 'serial':
      return thing.serial_number
    case 'price':
      return thingTotal(thing)
    case 'bought':
      return formatDate(thing.purchased_at)
    case 'warranty':
      return formatDate(thing.warranty_until)
    case 'added':
      return formatDate(thing.created_at)
    case 'changed':
      return formatDate(thing.updated_at)
  }
  const value = thing.fields[key]
  if (value === null || value === undefined || value === '') return null
  // `107.00 EUR + 30.00 USD`: each currency's sum, never added together.
  if (totalOf(key) === 'price') return totalMoney(value)
  const info = columnField(key, fields)
  return fieldValueText(info?.type ?? 'text', value, info?.unit) || null
}

/** The server's `107.00 EUR + 30.00 USD` (a price total per currency) as money. */
function totalMoney(text: string): string {
  return text
    .split(' + ')
    .map((line) => {
      const [amount = '', currency = ''] = line.split(' ')
      return formatMoney(amount, currency)
    })
    .join(' + ')
}

// The sorts no column or line adds anything for: the name and the place show on every Thing.
const SEEN_SORTS: readonly string[] = ['name', 'place']

/**
 * The columns the list's sorts (`keys`, first one first) add to the table: a
 * built-in column the workspace shows (`hidden`, its fields left out) or a
 * field of its classes, each once. None for a sort by name or place, or by
 * a field no class of the workspace has.
 */
export function sortColumns(
  keys: readonly string[],
  fields: ReadonlyMap<string, FieldInfo>,
  hidden: readonly string[],
): string[] {
  const out: string[] = []
  for (const key of keys) {
    if (SEEN_SORTS.includes(key) || out.includes(key)) continue
    const builtin = builtinColumn(key)
    const known = builtin
      ? !builtin.hiddenWith || !hidden.includes(builtin.hiddenWith)
      : !!columnField(key, fields)
    if (known) {
      out.push(key)
    }
  }
  return out
}

/**
 * The table's columns in the order it shows them, and how many of them stay
 * at its left edge: Name first, then the `pins` it shows (in their order
 * there), then each sorted-by column the chosen lack (shown for the sort
 * only, never among the chosen), then the rest.
 */
export function pinnedColumns(
  columns: readonly string[],
  pins: readonly string[],
  sorted: readonly string[] = [],
): { keys: string[]; held: number } {
  const order = pinnedOrder(columns, pins, ['name'])
  const held = order.held + order.pinned.length
  const extra = sorted.filter((key) => !order.keys.includes(key))
  return { keys: [...order.keys.slice(0, held), ...extra, ...order.keys.slice(held)], held }
}

/**
 * What a Thing has of the field the list is sorted by, named (`Cores · 16`,
 * `RAM · 64 GB`): a line for a card or a row in place of where it lives. Empty
 * for a sort by its name or place, by a built-in field the workspace leaves out
 * of the Thing's pages, or when the Thing has no value.
 */
export function sortLine(
  thing: ThingListItem,
  key: string,
  fields: ReadonlyMap<string, FieldInfo>,
): string {
  if (SEEN_SORTS.includes(key)) return ''
  const builtin = builtinColumn(key)
  if (builtin?.hiddenWith && thing.hidden_fields.includes(builtin.hiddenWith)) return ''
  const label = columnLabel(key, fields)
  const text = label ? cellText(thing, key, fields) : null
  return text ? `${label} · ${text}` : ''
}

const STORE = 'thinginator.columns'

/**
 * Each workspace remembers its own columns: a class field picked in one
 * (`server.ram`) is no field of another, nor of another account's. A choice
 * kept from before, for the whole browser, still gives its built-in columns.
 */
function storeKey(): string {
  return `${STORE}:${workspaceStore.activeWorkspaceId ?? ''}`
}

function storedColumns(): string[] | null {
  try {
    const store = globalThis.localStorage
    const own = parseColumns(store?.getItem(storeKey()))
    if (own) return own
    return parseColumns(
      store
        ?.getItem(STORE)
        ?.split(',')
        .filter((key) => key.trim() in BUILTIN_COLUMNS)
        .join(','),
    )
  } catch {
    return null
  }
}

/** The columns last chosen here for the table, else its default: what a CSV of a place's contents
 * has, away from the Things page. */
export function chosenColumns(): string[] {
  return storedColumns() ?? [...DEFAULT_COLUMNS]
}

/**
 * The table's columns: `?cols=name,class,server.ram` in the address (a
 * shared link opens as it was sent), else the last ones chosen here, else
 * Name, Class, Place, Status, Qty. The address leaves the default out.
 *
 * While a saved search is open (`inSearch`) the columns are the search's: a
 * change of them is the address's and the search's, never remembered as the
 * page's own; `showOwn` puts the page's own back once it is left. `also`:
 * what else the address says at once (the pins), so a change of both in one
 * go is not undone by the second replace.
 */
export function useThingColumns(
  inSearch: () => boolean,
  also: () => LocationQueryRaw = () => ({}),
) {
  const route = useRoute()
  const router = useRouter()
  const columns = ref<string[]>(
    parseColumns(firstValue(route.query.cols)) ?? storedColumns() ?? [...DEFAULT_COLUMNS],
  )
  const query = computed(() =>
    columns.value.join(',') === DEFAULT_COLUMNS.join(',') ? undefined : columns.value.join(','),
  )
  // Columns taken from a new address (a bare one: the menu's Things, Back)
  // are shown, not chosen: only a choice made here is remembered and put in
  // the address, so following a link never overwrites what was chosen.
  let adopted: string | null = null
  watch(columns, (next) => {
    const taken = next.join(',') === adopted
    adopted = null
    if (taken) return
    if (!inSearch()) {
      try {
        globalThis.localStorage?.setItem(storeKey(), next.join(','))
      } catch {
        // A browser that stores nothing keeps the columns for this visit.
      }
    }
    if (route.query.cols !== query.value) {
      void router.replace({ query: { ...route.query, ...also(), cols: query.value } })
    }
  })
  watch(
    () => route.query.cols,
    (asked) => {
      const parsed = parseColumns(firstValue(asked)) ?? storedColumns() ?? [...DEFAULT_COLUMNS]
      if (parsed.join(',') === columns.value.join(',')) return
      adopted = parsed.join(',')
      columns.value = parsed
    },
  )
  // Once the search is left: the page's own again, in the address too.
  function showOwn() {
    const own = storedColumns() ?? [...DEFAULT_COLUMNS]
    if (own.join(',') !== columns.value.join(',')) columns.value = own
  }
  return { columns, query, showOwn }
}

const PINS_STORE = 'thinginator.pins'

function storedPins(): string[] | null {
  try {
    const text = globalThis.localStorage?.getItem(
      `${PINS_STORE}:${workspaceStore.activeWorkspaceId ?? ''}`,
    )
    return text === null || text === undefined ? null : parsePins(text)
  } catch {
    return null
  }
}

/**
 * The columns pinned after Name, held at the table's left edge (Columns'
 * pin toggles), kept as the columns are: `?pin=status,server.ram` in the
 * address, else the last ones pinned here, else none. While a saved search
 * is open (`inSearch`) they are the search's, never remembered as the
 * page's own; `showOwn` puts the page's own back once it is left.
 */
export function useThingPins(inSearch: () => boolean, also: () => LocationQueryRaw = () => ({})) {
  const route = useRoute()
  const router = useRouter()
  const asked = (value: unknown) => {
    const text = firstValue(value)
    return text === null ? null : parsePins(text)
  }
  const pins = ref<string[]>(asked(route.query.pin) ?? storedPins() ?? [])
  // None said as `pin=` while the page's own has some (a saved search without
  // pins), so the address is not read as the page's own again.
  const query = computed(() => {
    if (pins.value.length) return pins.value.join(',')
    return storedPins()?.length ? '' : undefined
  })
  // Pins taken from a new address are shown, not chosen (as the columns').
  let adopted: string | null = null
  watch(pins, (next) => {
    const taken = next.join(',') === adopted
    adopted = null
    if (taken) return
    if (!inSearch()) {
      try {
        globalThis.localStorage?.setItem(
          `${PINS_STORE}:${workspaceStore.activeWorkspaceId ?? ''}`,
          next.join(','),
        )
      } catch {
        // A browser that stores nothing keeps the pins for this visit.
      }
    }
    if (route.query.pin !== query.value) {
      void router.replace({ query: { ...route.query, ...also(), pin: query.value } })
    }
  })
  watch(
    () => route.query.pin,
    (value) => {
      const parsed = asked(value) ?? storedPins() ?? []
      if (parsed.join(',') === pins.value.join(',')) return
      adopted = parsed.join(',')
      pins.value = parsed
    },
  )
  function showOwn() {
    const own = storedPins() ?? []
    if (own.join(',') !== pins.value.join(',')) pins.value = own
  }
  return { pins, query, showOwn }
}

/** The key a workspace keeps a class's automatic columns under, and those it shows though the query fixes them. */
function classStoreKey(ref: string): string {
  return `${storeKey()}:class:${ref}`
}
const fixedStoreKey = () => `${storeKey()}:fixed`

function keyList(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((key): key is string => typeof key === 'string').slice(0, MAX_COLUMNS)
    : []
}

export function storedClassColumns(ref: string): ClassColumns | null {
  try {
    const text = globalThis.localStorage?.getItem(classStoreKey(ref))
    if (!text) return null
    const value = JSON.parse(text) as { off?: unknown; order?: unknown }
    return { off: keyList(value.off), order: keyList(value.order) }
  } catch {
    return null
  }
}

export function storeClassColumns(ref: string, choice: ClassColumns) {
  try {
    globalThis.localStorage?.setItem(classStoreKey(ref), JSON.stringify(choice))
  } catch {
    // A browser that stores nothing keeps the choice for this visit.
  }
}

export function storedShownFixed(): string[] {
  try {
    const text = globalThis.localStorage?.getItem(fixedStoreKey()) ?? ''
    return text.split(',').filter((key) => key !== 'name' && key in BUILTIN_COLUMNS)
  } catch {
    return []
  }
}

export function storeShownFixed(keys: readonly string[]) {
  try {
    globalThis.localStorage?.setItem(fixedStoreKey(), keys.join(','))
  } catch {
    // As above.
  }
}

function firstValue(value: unknown): string | null {
  if (Array.isArray(value)) return typeof value[0] === 'string' ? value[0] : null
  return typeof value === 'string' ? value : null
}
