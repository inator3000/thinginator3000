// What the Thing page's cards show of a Thing: the filled specs, the empty
// ones offered for a tap, the purchase line, the warranty, what is inside and
// the page menu. Pure, so each rule is tested without mounting the page.
import type { Thing, ThingField, ThingStatus } from '../api/contracts'
import { isHidden } from './builtin'
import { valueText } from './classes'
import { formatMoney, lineTotal } from './currency'
import type { ThingFormFocus } from './thingForm'
import { nestedText, STATUS_LABELS, warrantyState, type WarrantyState } from './things'

export type Spec = {
  label: string
  value: string | null
  focus: ThingFormFocus
  required?: boolean
}

/** What the workspace shows of a built-in field: hidden ones leave the page, their values stay. */
export const columnShown = (thing: Thing, column: string) => !isHidden(thing, column)

const customSpecs = (fields: ThingField[]): Spec[] =>
  fields.map((field) => ({
    label: field.name,
    value: field.value === null ? null : valueText(field),
    focus: `field:${field.id}`,
    required: field.required,
  }))

/** The Details card's fields, filled or not: the shown built-in ones, then the custom ones. */
export function detailSpecs(thing: Thing): Spec[] {
  const columns: Spec[] = [
    { label: 'Manufacturer', value: thing.manufacturer, focus: 'manufacturer' },
    { label: 'Model', value: thing.model, focus: 'model' },
    { label: 'Serial number', value: thing.serial_number, focus: 'serial_number' },
    {
      label: 'Quantity',
      value: thing.quantity > 1 ? `×${thing.quantity}` : '1',
      focus: 'quantity',
    },
  ]
  return [
    ...columns.filter((spec) => columnShown(thing, spec.focus)),
    ...customSpecs(thing.builtin_fields.details),
  ]
}

/** Empty fields offered for a tap: every required one, at least two in all. */
export function offeredSpecs(specs: readonly Spec[]): Spec[] {
  const empty = specs.filter((spec) => !spec.value)
  const required = empty.filter((spec) => spec.required)
  return [...required, ...empty.filter((spec) => !spec.required)].slice(
    0,
    Math.max(2, required.length),
  )
}

/** Where the Details card's pencil opens the form: its first field. */
export function firstFocus(specs: readonly Spec[]): ThingFormFocus {
  return specs[0]?.focus ?? 'quantity'
}

/** The Purchase & warranty card's custom fields. */
export function purchaseSpecs(thing: Thing): Spec[] {
  return customSpecs(thing.builtin_fields.purchase)
}

/** A price is what one piece cost: with more than one, the line total follows
 * it ("₴4,199 × 3 = ₴12,597"), as every total counts it. */
export function lineTotalParts(thing: Thing): { times: string; total: string } | null {
  if (!thing.price || thing.quantity <= 1) return null
  const total = lineTotal(thing.price, thing.quantity)
  if (!total) return null
  return {
    times: `× ${new Intl.NumberFormat('en-GB').format(thing.quantity)} =`,
    total: formatMoney(total, thing.currency),
  }
}

/** Whether the purchase card has anything recorded that the workspace shows. */
export function purchaseRecorded(thing: Thing): boolean {
  const columns = [
    ['purchased_at', thing.purchased_at],
    ['price', thing.price],
    ['vendor', thing.vendor],
    ['warranty_until', thing.warranty_until],
  ] as const
  return (
    columns.some(([column, value]) => value && columnShown(thing, column)) ||
    purchaseSpecs(thing).some((spec) => spec.value)
  )
}

/** The empty purchase card's offer, naming what the workspace shows. */
export function purchaseOfferText(thing: Thing): string {
  const names = (
    [
      ['purchased_at', 'purchase date'],
      ['price', 'price'],
      ['warranty_until', 'warranty'],
    ] as const
  )
    .filter(([column]) => columnShown(thing, column))
    .map(([, name]) => name)
  const last = names.pop()
  return `Add ${names.length ? `${names.join(', ')} or ${last}` : last}`
}

/** Where the purchase card's pencil opens the form. */
export function purchaseFocusFor(thing: Thing): ThingFormFocus {
  return columnShown(thing, 'purchased_at') ? 'purchased_at' : 'price'
}

/** The warranty line, if the workspace shows warranties and this one has an end. */
export function thingWarranty(thing: Thing, today?: Date): WarrantyState | null {
  return columnShown(thing, 'warranty_until') ? warrantyState(thing.warranty_until, today) : null
}

/** Things installed in the Thing's slots. */
export function installedCount(thing: Thing): number {
  return thing.applied_classes
    .flatMap((block) => block.fields)
    .reduce((sum, field) => sum + (field.slot?.count ?? 0), 0)
}

/** Things directly inside that are not in a slot: what "Inside" lists. */
function looseCount(thing: Thing): number {
  return thing.children_count - installedCount(thing)
}

/** The "Inside" heading's count. */
export function insideCountText(thing: Thing): string {
  const loose = looseCount(thing)
  if (!loose) return ''
  // With slots, the nested count would count the parts too.
  return thing.descendants_count > loose && !installedCount(thing)
    ? `${loose} · ${nestedText(thing.descendants_count)}`
    : String(loose)
}

/** A place always has an "Inside" card; anything else only with loose Things in it. */
export function showsInside(thing: Thing): boolean {
  return thing.is_place || looseCount(thing) > 0
}

/** The page's ⋯ menu: the moves, then every status but the current one, then Delete. */
export function thingMenu(thing: Thing, canExport = false): { key: string; label: string }[] {
  const status = (['owned', 'wanted', 'gone'] as ThingStatus[])
    .filter((value) => value !== thing.status)
    .map((value) => ({
      key: `status:${value}`,
      label: `Mark as ${STATUS_LABELS[value].toLowerCase()}`,
    }))
  return [
    { key: 'move', label: 'Move to…' },
    { key: 'inside', label: 'Add inside' },
    { key: 'class', label: 'Add class' },
    { key: 'duplicate', label: 'Duplicate' },
    ...status,
    ...(canExport ? [{ key: 'export', label: 'Export…' }] : []),
    { key: 'delete', label: 'Delete' },
  ]
}
