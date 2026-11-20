import type { ColumnPickerOption, DataTableColumn } from '@inator/ui-kit/v2'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { workspaceStore } from '../api/client'
import type { BuiltinClass, ThingClass, ThingListItem } from '../api/contracts'
import { refName } from './thingQuery'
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

const BUILTIN_COLUMNS: Record<string, BuiltinColumn> = {
  name: { label: 'Name' },
  class: { label: 'Class' },
  place: { label: 'Place' },
  status: { label: 'Status' },
  quantity: { label: 'Qty', align: 'end', hiddenWith: 'quantity' },
  maker: { label: 'Maker', hiddenWith: 'manufacturer' },
  model: { label: 'Model', hiddenWith: 'model' },
  serial: { label: 'Serial', hiddenWith: 'serial_number' },
  price: { label: 'Price', align: 'end', first: 'desc' },
  bought: { label: 'Bought', hiddenWith: 'purchased_at' },
  warranty: { label: 'Warranty', hiddenWith: 'warranty_until' },
  added: { label: 'Added', first: 'desc' },
}
export const DEFAULT_COLUMNS: readonly string[] = ['name', 'class', 'place', 'status', 'quantity']
/** At most this many columns, and class fields a list asks values of (the server's own limit). */
export const MAX_COLUMNS = 40
const FIELD_PATH = /^[\p{L}\p{N}_-]{1,200}\.[\p{L}\p{N}_-]{1,200}$/u

function isFieldColumn(key: string): boolean {
  return FIELD_PATH.test(key)
}

/** The columns `text` names (`name,class,server.ram`): known shapes only, each once, Name always. */
function parseColumns(text: string | null | undefined): string[] | null {
  if (!text) return null
  const keys = [
    ...new Set(
      text
        .split(',')
        .map((key) => key.trim())
        .filter((key) => key in BUILTIN_COLUMNS || isFieldColumn(key)),
    ),
  ].slice(0, MAX_COLUMNS)
  if (!keys.length) return null
  return keys.includes('name') ? keys : ['name', ...keys.slice(0, MAX_COLUMNS - 1)]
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
  const builtin = Object.entries(BUILTIN_COLUMNS)
    .filter(([, column]) => !column.hiddenWith || !hidden.includes(column.hiddenWith))
    .map(([key, column]) => ({ key, label: column.label, locked: key === 'name' }))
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
  const labels = columns.map((key) => BUILTIN_COLUMNS[key]?.label ?? fields.get(key)?.label ?? key)
  return columns.map((key, index) => {
    const builtin = BUILTIN_COLUMNS[key]
    const label = labels[index] ?? key
    const twice = labels.filter((one) => one === label).length > 1
    const info = fields.get(key)
    return {
      key,
      label: twice && info ? `${info.className} ${label}` : label,
      sortable: true,
      align: builtin?.align ?? (info?.number ? 'end' : undefined),
      firstDirection: builtin?.first ?? 'asc',
      minWidth: key === 'name' ? '12rem' : undefined,
    }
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
  }
  const value = thing.fields[key]
  if (value === null || value === undefined || value === '') return null
  const unit = fields.get(key)?.unit
  return unit ? `${value} ${unit}` : value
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
    const builtin = BUILTIN_COLUMNS[key]
    if (builtin ? !builtin.hiddenWith || !hidden.includes(builtin.hiddenWith) : fields.has(key)) {
      out.push(key)
    }
  }
  return out
}

/**
 * The table's columns as shown: those chosen, with each sorted-by one they
 * lack right after Name. Shown for the sort only, never among the chosen.
 */
export function withSortColumns(columns: readonly string[], sorted: readonly string[]): string[] {
  const extra = sorted.filter((key) => !columns.includes(key))
  if (!extra.length) return [...columns]
  const at = columns.indexOf('name') + 1
  return [...columns.slice(0, at), ...extra, ...columns.slice(at)]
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
  const builtin = BUILTIN_COLUMNS[key]
  if (builtin?.hiddenWith && thing.hidden_fields.includes(builtin.hiddenWith)) return ''
  const label = builtin?.label ?? fields.get(key)?.label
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

/**
 * The table's columns: `?cols=name,class,server.ram` in the address (a
 * shared link opens as it was sent), else the last ones chosen here, else
 * Name, Class, Place, Status, Qty. The address leaves the default out.
 */
export function useThingColumns() {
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
    try {
      globalThis.localStorage?.setItem(storeKey(), next.join(','))
    } catch {
      // A browser that stores nothing keeps the columns for this visit.
    }
    if (route.query.cols !== query.value) {
      void router.replace({ query: { ...route.query, cols: query.value } })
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
  return { columns, query }
}

function firstValue(value: unknown): string | null {
  if (Array.isArray(value)) return typeof value[0] === 'string' ? value[0] : null
  return typeof value === 'string' ? value : null
}
