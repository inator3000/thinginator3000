// What the Thing page's cards show of a Thing: the filled specs, the empty
// ones folded away, the purchase line, the warranty, what is inside and
// the page menu. Pure, so each rule is tested without mounting the page.
import type { ActionMenuOption } from '@inator/ui-kit/v2'
import type { Thing, ThingField, ThingStatus } from '../api/contracts'
import { isHidden } from './builtin'
import { valueText } from './classes'
import { formatMoney, lineTotal } from './currency'
import type { ThingFormFocus } from './thingForm'
import { formatDate, nestedText, STATUS_LABELS, warrantyState, type WarrantyState } from './things'

export type Spec = {
  label: string
  value: string | null
  focus: ThingFormFocus
  required?: boolean
  /** The value is a web address: the card links to it. */
  link?: boolean
}

/** What the workspace shows of a built-in field: hidden ones leave the page, their values stay. */
const columnShown = (thing: Thing, column: string) => !isHidden(thing, column)

const customSpecs = (fields: ThingField[]): Spec[] =>
  fields.map((field) => ({
    label: field.name,
    value: field.value === null ? null : valueText(field),
    focus: `field:${field.id}`,
    required: field.required,
    link: field.type === 'url',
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

/** A card's fields as the page shows them: in view mode the filled ones only;
 * in edit mode every one, the filled first, then the required empty, then the
 * rest. */
export function shownSpecs<T extends Spec>(specs: readonly T[], edit: boolean): T[] {
  const filled = specs.filter((spec) => spec.value)
  if (!edit) return filled
  const empty = specs.filter((spec) => !spec.value)
  return [
    ...filled,
    ...empty.filter((spec) => spec.required),
    ...empty.filter((spec) => !spec.required),
  ]
}

/** Where the Details card's pencil opens the form: its first field. */
export function firstFocus(specs: readonly Spec[]): ThingFormFocus {
  return specs[0]?.focus ?? 'quantity'
}

/** The Purchase & warranty card's custom fields. */
function purchaseSpecs(thing: Thing): Spec[] {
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

/** The Purchase & warranty card's fields, filled or not: the shown built-in ones, then the custom ones. */
export function purchaseFields(thing: Thing): Spec[] {
  const columns: Spec[] = [
    { label: 'Bought', value: formatDate(thing.purchased_at) || null, focus: 'purchased_at' },
    { label: 'Price', value: formatMoney(thing.price, thing.currency) || null, focus: 'price' },
    { label: 'Shop', value: thing.vendor, focus: 'vendor' },
    { label: 'Link', value: thing.link ?? null, focus: 'link', link: true },
    { label: 'Warranty', value: formatDate(thing.warranty_until) || null, focus: 'warranty_until' },
  ]
  return [...columns.filter((spec) => columnShown(thing, spec.focus)), ...purchaseSpecs(thing)]
}

/** Where the purchase card's pencil opens the form. */
export function purchaseFocusFor(thing: Thing): ThingFormFocus {
  return columnShown(thing, 'purchased_at') ? 'purchased_at' : 'price'
}

/** The warranty line, if the workspace shows warranties and this one has an end. */
export function thingWarranty(thing: Thing, today?: Date, soonDays?: number): WarrantyState | null {
  return columnShown(thing, 'warranty_until')
    ? warrantyState(thing.warranty_until, today, soonDays)
    : null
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

/** The page's ⋯ menu for an owner or editor (`canEdit`): the moves, Add
 * class in edit mode (`edit`) as the page's other class actions are, Add to
 * list, a "Mark as" submenu of the other statuses, Export, and for a Thing
 * holding others its contents as a CSV (off while one is being made,
 * `csvBusy`), its QR code and labels, a divider, then Delete. A viewer
 * changes nothing: only the QR code and labels. */
export function thingMenu(
  thing: Thing,
  canEdit = false,
  edit = false,
  csvBusy = false,
): ActionMenuOption[] {
  // Its QR code and labels are a viewer's too: reading them changes nothing.
  const labels: ActionMenuOption[] = [
    { key: 'qr', label: 'QR / label' },
    ...(thing.descendants_count > 0
      ? [{ key: 'labels', label: 'Labels for everything inside' }]
      : []),
  ]
  if (!canEdit) return labels
  // One "Mark as" row; the statuses other than the current one inside it.
  const status = (['owned', 'wanted', 'gone'] as ThingStatus[])
    .filter((value) => value !== thing.status)
    .map((value) => ({ key: `status:${value}`, label: STATUS_LABELS[value] }))
  return [
    { key: 'move', label: 'Move to' },
    { key: 'inside', label: 'Add inside' },
    ...(edit ? [{ key: 'class', label: 'Add class' }] : []),
    { key: 'duplicate', label: 'Duplicate' },
    { key: 'list', label: 'Add to list' },
    { key: 'status', label: 'Mark as', children: status },
    { key: 'export', label: 'Export' },
    ...(thing.descendants_count > 0
      ? [
          {
            key: 'export-csv',
            label: 'Export inside as CSV',
            disabled: csvBusy,
            reason: csvBusy ? 'Being made: the download starts when it is ready' : undefined,
          },
        ]
      : []),
    ...labels,
    { type: 'divider', key: 'before-delete' },
    { key: 'delete', label: 'Delete' },
  ]
}
