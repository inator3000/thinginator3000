import type { BulkEdit, BulkEditSummary, ThingStatus } from '../api/contracts'

/**
 * Edit N things: the form's state, field by field. A field left on `keep`
 * is not sent, so each Thing keeps its own value; `set` sends the value
 * typed, `clear` empties it (the quantity goes back to 1, the currency
 * with the price).
 */
type FieldMode = 'keep' | 'set' | 'clear'

export interface FieldEdit {
  mode: FieldMode
  value: string
}

/** The Thing's own fields the form edits, as the server names them. */
export const EDIT_COLUMNS = [
  'manufacturer',
  'model',
  'serial_number',
  'quantity',
  'purchased_at',
  'price',
  'vendor',
  'link',
  'warranty_until',
  'notes',
] as const
export type EditColumn = (typeof EDIT_COLUMNS)[number]

/** How each column is typed in. */
export const COLUMN_INPUT: Record<
  EditColumn,
  'text' | 'notes' | 'number' | 'date' | 'money' | 'url'
> = {
  manufacturer: 'text',
  model: 'text',
  serial_number: 'text',
  quantity: 'number',
  purchased_at: 'date',
  price: 'money',
  vendor: 'text',
  link: 'url',
  warranty_until: 'date',
  notes: 'notes',
}

export interface BulkEditForm {
  name: FieldEdit
  status: { mode: 'keep' | 'set'; value: ThingStatus }
  columns: Record<EditColumn, FieldEdit>
  /** With a price set: its currency; empty, each Thing's own, else the workspace's. */
  currency: string
  addTags: string
  removeTags: string[]
  /** A class field's edit, by its id. */
  fields: Record<string, FieldEdit>
}

const keep = (): FieldEdit => ({ mode: 'keep', value: '' })

export function emptyForm(summary: BulkEditSummary | null): BulkEditForm {
  const status = summary?.fields.find((one) => one.key === 'status')?.value
  return {
    name: keep(),
    status: { mode: 'keep', value: (status as ThingStatus | null) ?? 'owned' },
    columns: Object.fromEntries(EDIT_COLUMNS.map((column) => [column, keep()])) as Record<
      EditColumn,
      FieldEdit
    >,
    currency: '',
    addTags: '',
    removeTags: [],
    fields: Object.fromEntries(
      (summary?.classes ?? []).flatMap((cls) => cls.fields.map((one) => [one.id, keep()])),
    ),
  }
}

/** The tags typed in "Add tags": comma-separated, each once whatever its case. */
function typedTags(text: string): string[] {
  const seen = new Set<string>()
  const tags: string[] = []
  for (const part of text.split(',')) {
    const tag = part.trim()
    if (!tag || seen.has(tag.toLocaleLowerCase())) continue
    seen.add(tag.toLocaleLowerCase())
    tags.push(tag)
  }
  return tags
}

/**
 * The edit the form says, as the server takes it: only what it names. A
 * field set to nothing is not sent (Set with an empty box is not a Clear).
 */
export function editOf(form: BulkEditForm): BulkEdit {
  const edit: BulkEdit = {}
  if (form.name.mode === 'set' && form.name.value.trim()) edit.name = form.name.value.trim()
  if (form.status.mode === 'set') edit.status = form.status.value
  const set: Record<string, string | number> = {}
  const clear: EditColumn[] = []
  for (const column of EDIT_COLUMNS) {
    const one = form.columns[column]
    if (one.mode === 'clear') clear.push(column)
    if (one.mode !== 'set' || !one.value.trim()) continue
    if (column === 'quantity') {
      // Only a whole number from 0 (out of stock) to 1,000,000: anything else is not sent (see quantityProblem).
      if (!quantityProblem(one.value)) set.quantity = Number(one.value.trim())
      continue
    }
    const typed = one.value.trim()
    // A decimal comma is a point, as the Thing form sends it.
    set[column] = column === 'price' ? typed.replace(',', '.') : typed
  }
  if ('price' in set && form.currency.trim()) set.currency = form.currency.trim().toUpperCase()
  if (Object.keys(set).length) edit.set = set as BulkEdit['set']
  if (clear.length) edit.clear = clear
  const adding = typedTags(form.addTags)
  if (adding.length) edit.add_tags = adding
  if (form.removeTags.length) edit.remove_tags = [...form.removeTags]
  type Value = { field_id: string; value: string | null }
  const values = Object.entries(form.fields).flatMap(([fieldId, one]): Value[] => {
    if (one.mode === 'clear') return [{ field_id: fieldId, value: null }]
    if (one.mode === 'set' && one.value.trim())
      return [{ field_id: fieldId, value: one.value.trim() }]
    return []
  })
  if (values.length) edit.field_values = values
  return edit
}

/** The most a Thing's quantity may be (the server's `QUANTITY_MAX`). */
const QUANTITY_MAX = 1_000_000

/** Why a quantity typed cannot be set (a whole number from 0 to 1,000,000), or null. */
export function quantityProblem(value: string): string | null {
  const typed = value.trim()
  if (!typed) return null
  const ok = /^[0-9]+$/.test(typed) && Number(typed) <= QUANTITY_MAX
  return ok ? null : 'A whole number from 0 to 1,000,000'
}

/** What holds the form back from Preview: a value it cannot send, or null. */
export function formProblem(form: BulkEditForm): string | null {
  const quantity = form.columns.quantity
  return quantity.mode === 'set' ? quantityProblem(quantity.value) : null
}

export function isEmptyEdit(edit: BulkEdit): boolean {
  return Object.keys(edit).length === 0
}

/** What a field says while it is kept: the value all of them share, or Mixed. */
export function keptState(value: string | null, mixed: boolean): string {
  if (mixed) return 'Mixed · keep'
  return `${value ?? 'Empty'} · keep`
}

/** A change in the preview: `X1 → empty`. */
export function changeText(was: string | null, willBe: string | null): string {
  return `${was ?? 'empty'} → ${willBe ?? 'empty'}`
}

export function thingsCount(count: number): string {
  return `${count} ${count === 1 ? 'thing' : 'things'}`
}
