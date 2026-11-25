// The built-in classes' own fields, Details and Purchase & warranty, as the
// server declares them (`backend/app/application/builtin_fields.py`, written to
// `api/generated/builtin-fields.json` by `scripts/export_builtin_fields.py`):
// each field's name, type, the key the search, `sort:` and the table name it by,
// its aliases, and its place in the block's default order and two-column grid.
// The search, the suggestions, the form, the Thing page and the table read it
// from here, never from lists of their own.
import type { BuiltinBlock } from '../api/contracts'
import spec from '../api/generated/builtin-fields.json'

export type BuiltinFieldSpec = {
  /** The Thing's column: `manufacturer`, `purchased_at`. */
  column: string
  /** Its name on the page. */
  name: string
  /** `text`, `number`, `url`, `date` or `money` (a price with its currency). */
  type: string
  /** How the search, `sort:` and the table name it: `maker`. */
  key: string
  /** Other names the search reads as `key`: `manufacturer`. */
  aliases: string[]
  sortable: boolean
  hideable: boolean
  /** Columns of the block's two-column grid it takes: the price with its currency, 2. */
  span: number
}

export type BuiltinBlockSpec = { key: BuiltinBlock; name: string; fields: BuiltinFieldSpec[] }

export const BUILTIN_SPEC = spec.blocks as BuiltinBlockSpec[]

/** The block's own fields in the default order. */
export function blockFields(block: BuiltinBlock): BuiltinFieldSpec[] {
  return BUILTIN_SPEC.find((item) => item.key === block)?.fields ?? []
}

/** Every built-in field, Details' then Purchase & warranty's. */
export function everyBuiltinField(): BuiltinFieldSpec[] {
  return BUILTIN_SPEC.flatMap((block) => block.fields)
}

/** Each alias with the key it stands for: `{ manufacturer: 'maker', qty: 'quantity' }`. */
export function aliasKeys(): Record<string, string> {
  return Object.fromEntries(
    everyBuiltinField().flatMap((field) => field.aliases.map((alias) => [alias, field.key])),
  )
}

/** One place in a block: a built-in field by its spec, or a custom field. */
export type BlockEntry<C> =
  | { kind: 'builtin'; field: BuiltinFieldSpec }
  | { kind: 'custom'; field: C }

/** The block's fields in the workspace's `order` (built-in by column, custom by
 * id, as the server sends it), built-in and custom mixed. A field the order
 * leaves out stands where the default puts it (a custom one at the end), so an
 * order from before a field existed still lists every field. */
export function orderedBlock<C extends { id: string }>(
  block: BuiltinBlock,
  custom: readonly C[],
  order: readonly string[] | undefined,
): BlockEntry<C>[] {
  const columns = blockFields(block)
  const byId = new Map(custom.map((field) => [field.id, field]))
  const known = new Set([...columns.map((field) => field.column), ...byId.keys()])
  const entries = [...new Set(order ?? [])].filter((entry) => known.has(entry))
  columns.forEach((field, index) => {
    if (!entries.includes(field.column))
      entries.splice(Math.min(index, entries.length), 0, field.column)
  })
  for (const field of custom) if (!entries.includes(field.id)) entries.push(field.id)
  return entries.map((entry) => {
    const custom = byId.get(entry)
    if (custom) return { kind: 'custom', field: custom }
    return {
      kind: 'builtin',
      field: columns.find((field) => field.column === entry) as BuiltinFieldSpec,
    }
  })
}
