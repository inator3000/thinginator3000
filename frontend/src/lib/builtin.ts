import type {
  BuiltinBlock,
  BuiltinClass,
  BuiltinClassInput,
  BuiltinFieldInput,
  Thing,
} from '../api/contracts'
import { type FieldDraft, fieldDrafts, fieldErrors } from './classes'
import type { ThingDraft } from './thingForm'

/** The built-in classes: columns of every Thing, each shown on a Thing or not. */
const BUILTIN_BLOCKS: readonly BuiltinBlock[] = ['details', 'purchase']

export const BUILTIN_NAMES: Record<BuiltinBlock, string> = {
  details: 'Details',
  purchase: 'Purchase & warranty',
}

/** Each one's own fields, as the Add class picker names them. */
const BUILTIN_PARTS: Record<BuiltinBlock, readonly (readonly [string, string])[]> = {
  details: [
    ['manufacturer', 'manufacturer'],
    ['model', 'model'],
    ['serial_number', 'serial number'],
    ['quantity', 'quantity'],
  ],
  purchase: [
    ['purchased_at', 'bought on'],
    ['price', 'price'],
    ['vendor', 'shop'],
    ['link', 'link'],
    ['warranty_until', 'warranty'],
  ],
}

/** What the Add class picker says one holds: the fields the workspace shows, its custom ones after. */
export function builtinSummary(
  thing: Pick<Thing, 'hidden_fields' | 'builtin_fields'>,
  block: BuiltinBlock,
): string {
  const names = [
    ...BUILTIN_PARTS[block]
      .filter(([column]) => !thing.hidden_fields.includes(column))
      .map(([, name]) => name),
    ...thing.builtin_fields[block].map((field) => field.name),
  ].join(', ')
  return names.charAt(0).toUpperCase() + names.slice(1)
}

type Shown = Pick<Thing, 'details_shown' | 'purchase_shown'>

/** The built-in classes the Thing hides, to offer back first. */
export function hiddenBuiltins(thing: Shown): BuiltinBlock[] {
  return BUILTIN_BLOCKS.filter((block) =>
    block === 'details' ? !thing.details_shown : !thing.purchase_shown,
  )
}

/** The columns each one holds; the currency goes with the price. */
const BLOCK_COLUMNS = {
  details: ['manufacturer', 'model', 'serial_number', 'quantity'],
  purchase: ['purchased_at', 'price', 'currency', 'vendor', 'link', 'warranty_until'],
} as const satisfies Record<BuiltinBlock, readonly string[]>

/** `count values cleared`, or nothing for none. */
export function clearedValues(count: number): string {
  return count ? `${count} ${count === 1 ? 'value' : 'values'} cleared` : ''
}

/** What removing the block in the form clears, as the folded block says it: the values in
 * it now (hidden fields' too, and `custom` values of its custom fields), the price and its
 * currency one; quantity is said on its own. */
export function clearedText(draft: ThingDraft, block: BuiltinBlock, custom = 0): string {
  const values =
    block === 'details'
      ? [draft.manufacturer, draft.model, draft.serial_number]
      : [draft.purchased_at, draft.price, draft.vendor, draft.link, draft.warranty_until]
  const parts = [clearedValues(values.filter((value) => value?.trim()).length + custom)]
  if (block === 'details' && draft.quantity !== 1) parts.push('quantity → 1')
  return parts.filter(Boolean).join(' · ')
}

/** `payload` without the removed blocks' fields, asking the server to remove them. */
export function withoutBlocks<T extends object>(
  payload: T,
  removed: Record<BuiltinBlock, boolean>,
): T & Partial<Shown> {
  const out = { ...payload } as Record<string, unknown>
  for (const block of BUILTIN_BLOCKS) {
    if (!removed[block]) continue
    for (const column of BLOCK_COLUMNS[block]) delete out[column]
    out[`${block}_shown`] = false
  }
  return out as T & Partial<Shown>
}

/** A new Thing's form shows Purchase & warranty; a new place's only with something already in it. */
export function purchaseShownOnCreate(
  draft: Pick<
    ThingDraft,
    'is_place' | 'purchased_at' | 'price' | 'vendor' | 'link' | 'warranty_until'
  >,
): boolean {
  return (
    !draft.is_place ||
    !!(
      draft.purchased_at ||
      draft.price.trim() ||
      draft.vendor.trim() ||
      draft.link.trim() ||
      draft.warranty_until
    )
  )
}

/** A built-in class as its page edits it: the fields the workspace hides, and its custom fields. */
export type BuiltinDraft = { hidden: string[]; fields: FieldDraft[] }

export function builtinDraft(cls: BuiltinClass): BuiltinDraft {
  return {
    hidden: cls.fields.filter((field) => field.hidden).map((field) => field.key),
    fields: fieldDrafts(cls.custom_fields),
  }
}

/** The built-in fields first, as the class lists them; custom fields have no slots. */
export function builtinPayload(cls: BuiltinClass, draft: BuiltinDraft): BuiltinClassInput {
  return {
    // The block as the form read it: one changed meanwhile is not saved over.
    updated_at: cls.updated_at,
    hidden_fields: cls.fields
      .filter((field) => draft.hidden.includes(field.key))
      .map((field) => field.key),
    fields: draft.fields.map(
      (field): BuiltinFieldInput => ({
        ...(field.id ? { id: field.id } : {}),
        name: field.name.trim(),
        type: field.type === 'item' ? 'text' : field.type,
        unit: field.type === 'number' ? field.unit.trim() || null : null,
        required: field.required,
      }),
    ),
  }
}

/** What stops the draft from saving: custom fields need names of their own, the
 * built-in fields' (and the currency's) included. */
export function builtinDraftErrors(cls: BuiltinClass, draft: BuiltinDraft): Record<string, string> {
  return fieldErrors(draft.fields, [...cls.fields.map((field) => field.name), 'Currency'])
}

/** The built-in columns the workspace's pages leave out, from its built-in classes. */
export function hiddenColumns(classes: readonly Pick<BuiltinClass, 'fields'>[]): string[] {
  return classes.flatMap((cls) =>
    cls.fields.filter((field) => field.hidden).map((field) => field.key),
  )
}

/** Whether the workspace's pages leave the Thing's built-in `column` out. */
export function isHidden(thing: Pick<Thing, 'hidden_fields'>, column: string): boolean {
  return thing.hidden_fields.includes(column)
}
