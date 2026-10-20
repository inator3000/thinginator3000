import type { BuiltinBlock, Thing } from '../api/contracts'
import type { ThingDraft } from './thingForm'

/** The built-in classes: columns of every Thing, each shown on a Thing or not. */
const BUILTIN_BLOCKS: readonly BuiltinBlock[] = ['details', 'purchase']

export const BUILTIN_NAMES: Record<BuiltinBlock, string> = {
  details: 'Details',
  purchase: 'Purchase & warranty',
}

/** What the Add class picker says each one holds. */
export const BUILTIN_SUMMARY: Record<BuiltinBlock, string> = {
  details: 'Manufacturer, model, serial number, quantity',
  purchase: 'Bought on, price, shop, warranty',
}

type Values = Pick<
  Thing,
  | 'manufacturer'
  | 'model'
  | 'serial_number'
  | 'quantity'
  | 'purchased_at'
  | 'price'
  | 'vendor'
  | 'warranty_until'
  | 'details_shown'
  | 'purchase_shown'
>

function builtinShown(thing: Values, block: BuiltinBlock): boolean {
  return block === 'details' ? thing.details_shown : thing.purchase_shown
}

/** The built-in classes the Thing hides, to offer back first. */
export function hiddenBuiltins(thing: Values): BuiltinBlock[] {
  return BUILTIN_BLOCKS.filter((block) => !builtinShown(thing, block))
}

/** How many values removing the block clears; the price and its currency are one. */
function recordedValues(thing: Values, block: BuiltinBlock): number {
  const values =
    block === 'details'
      ? [thing.manufacturer, thing.model, thing.serial_number, thing.quantity !== 1 || null]
      : [thing.purchased_at, thing.price, thing.vendor, thing.warranty_until]
  return values.filter((value) => value !== null && value !== '').length
}

/** The removal confirm's text, said the way a class's removal says it. */
export function removeBuiltinText(thing: Values, block: BuiltinBlock): string {
  const count = recordedValues(thing, block)
  if (!count) return 'Nothing is recorded in it yet.'
  const cleared = `${count} ${count === 1 ? 'value' : 'values'} will be cleared`
  return block === 'details' && thing.quantity !== 1
    ? `${cleared}; quantity goes back to 1.`
    : `${cleared}.`
}

/** A new Thing's form shows Purchase & warranty; a new place's only with something already in it. */
export function purchaseShownOnCreate(
  draft: Pick<ThingDraft, 'is_place' | 'purchased_at' | 'price' | 'vendor' | 'warranty_until'>,
): boolean {
  return (
    !draft.is_place ||
    !!(draft.purchased_at || draft.price.trim() || draft.vendor.trim() || draft.warranty_until)
  )
}
