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
  purchase: ['purchased_at', 'price', 'currency', 'vendor', 'warranty_until'],
} as const satisfies Record<BuiltinBlock, readonly string[]>

/** `count values cleared`, or nothing for none. */
export function clearedValues(count: number): string {
  return count ? `${count} ${count === 1 ? 'value' : 'values'} cleared` : ''
}

/** What removing the block in the form clears, as the folded block says it: the values in
 * it now, the price and its currency one; quantity is said on its own. */
export function clearedText(draft: ThingDraft, block: BuiltinBlock): string {
  const values =
    block === 'details'
      ? [draft.manufacturer, draft.model, draft.serial_number]
      : [draft.purchased_at, draft.price, draft.vendor, draft.warranty_until]
  const parts = [clearedValues(values.filter((value) => value?.trim()).length)]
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
  draft: Pick<ThingDraft, 'is_place' | 'purchased_at' | 'price' | 'vendor' | 'warranty_until'>,
): boolean {
  return (
    !draft.is_place ||
    !!(draft.purchased_at || draft.price.trim() || draft.vendor.trim() || draft.warranty_until)
  )
}
