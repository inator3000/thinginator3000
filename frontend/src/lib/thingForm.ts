import type { Thing, ThingInput, ThingPatch, ThingStatus } from '../api/contracts'
import { assetLabel, parseAssetId } from './assetIds'
import { linkError } from './links'

export type ThingDraft = {
  /** Empty: the first class's name template names it (`name_is_auto`). */
  name: string
  /** The label's number as typed (`000-042`, `42`); empty on a new Thing = the next free one. */
  asset: string
  is_place: boolean
  status: ThingStatus
  /** Why the status changes: sent only with a change of status. */
  status_note: string
  /** "Also mark the N things inside": sent only with a change of status, as `status_inside`. */
  status_inside: boolean
  /** Empty while the field is cleared; Save wants at least 1. */
  quantity: number | null
  manufacturer: string
  model: string
  serial_number: string
  purchased_at: string | null
  price: string
  currency: string
  vendor: string
  /** Where it was bought online: an http(s) address. */
  link: string
  warranty_until: string | null
  tags: string[]
  notes: string
}

/** The field a card's pencil opens the Thing form at: its section comes into view, the field
 * gets focus. `field:<id>` is a field of a class or a custom field of a built-in class;
 * `class:<id>` is a class's block, its first field focused. */
export type ThingFormFocus =
  | keyof Pick<
      ThingDraft,
      | 'name'
      | 'manufacturer'
      | 'model'
      | 'serial_number'
      | 'quantity'
      | 'purchased_at'
      | 'price'
      | 'vendor'
      | 'link'
      | 'warranty_until'
      | 'tags'
      | 'notes'
    >
  | `field:${string}`
  | `class:${string}`

/** A new Thing's draft, priced in the workspace's default currency unless `overrides` names one. */
export function emptyDraft(
  defaultCurrency: string,
  overrides: Partial<ThingDraft> = {},
): ThingDraft {
  return {
    name: '',
    asset: '',
    is_place: false,
    status: 'owned',
    status_note: '',
    status_inside: false,
    quantity: 1,
    manufacturer: '',
    model: '',
    serial_number: '',
    purchased_at: null,
    price: '',
    currency: defaultCurrency,
    vendor: '',
    link: '',
    warranty_until: null,
    tags: [],
    notes: '',
    ...overrides,
  }
}

/** An existing Thing's draft; an unpriced one offers `defaultCurrency` for a price added now. */
export function draftFrom(thing: Thing, defaultCurrency: string): ThingDraft {
  return {
    // Named by its template: the field stays empty, the name its placeholder.
    name: thing.name_is_auto ? '' : thing.name,
    asset: assetLabel(thing.asset_id),
    is_place: thing.is_place,
    status: thing.status,
    status_note: '',
    status_inside: false,
    quantity: thing.quantity,
    manufacturer: thing.manufacturer ?? '',
    model: thing.model ?? '',
    serial_number: thing.serial_number ?? '',
    purchased_at: thing.purchased_at ?? null,
    price: thing.price ?? '',
    currency: thing.currency ?? defaultCurrency,
    vendor: thing.vendor ?? '',
    link: thing.link ?? '',
    warranty_until: thing.warranty_until ?? null,
    tags: [...thing.tags],
    notes: thing.notes ?? '',
  }
}

const PRICE = /^\d{1,12}([.,]\d{1,2})?$/

/** The draft's problems, by field; empty when it can be saved. */
export function draftErrors(draft: ThingDraft): Partial<Record<keyof ThingDraft, string>> {
  const errors: Partial<Record<keyof ThingDraft, string>> = {}
  if (draft.asset.trim() && parseAssetId(draft.asset) === null)
    errors.asset = 'A number like 000-042'
  if (draft.quantity === null || !Number.isInteger(draft.quantity) || draft.quantity < 1)
    errors.quantity = 'At least 1'
  const price = draft.price.trim()
  if (price && !PRICE.test(price)) errors.price = 'A price like 149.99'
  if (price && !/^[A-Za-z]{3}$/.test(draft.currency.trim())) errors.currency = 'Pick a currency'
  const link = linkError(draft.link)
  if (link) errors.link = link
  return errors
}

const text = (value: string) => value.trim() || null

function fields(draft: ThingDraft) {
  const price = draft.price.trim()
  return {
    // Left empty: named by its class's template.
    name: draft.name.trim() || null,
    asset_id: parseAssetId(draft.asset),
    is_place: draft.is_place,
    status: draft.status,
    // Validated as at least 1 before anything is sent.
    quantity: draft.quantity ?? 1,
    manufacturer: text(draft.manufacturer),
    model: text(draft.model),
    serial_number: text(draft.serial_number),
    purchased_at: draft.purchased_at || null,
    price: price ? price.replace(',', '.') : null,
    currency: price ? draft.currency.trim().toUpperCase() : null,
    vendor: text(draft.vendor),
    link: text(draft.link),
    warranty_until: draft.warranty_until || null,
    notes: text(draft.notes),
    tags: draft.tags.map((tag) => tag.trim()).filter(Boolean),
  }
}

export function createPayload(draft: ThingDraft, parentId: string | null): ThingInput {
  const { asset_id, ...rest } = fields(draft)
  // Left out, the server hands out the next free number.
  return { ...rest, ...(asset_id === null ? {} : { asset_id }), parent_id: parentId }
}

function same(key: string, a: unknown, b: unknown): boolean {
  if (Array.isArray(a) && Array.isArray(b)) {
    return a.length === b.length && a.every((item, index) => item === b[index])
  }
  // 1899.5 is the stored 1899.50.
  if (key === 'price' && typeof a === 'string' && typeof b === 'string') {
    return Number(a) === Number(b)
  }
  return a === b
}

/** Only what the edit changed: an untouched field is not sent, so it cannot overwrite. */
export function patchPayload(draft: ThingDraft, thing: Thing): ThingPatch {
  const next = fields(draft)
  const before = fields(draftFrom(thing, next.currency ?? ''))
  const patch: Record<string, unknown> = {}
  for (const key of Object.keys(next) as (keyof typeof next)[]) {
    if (!same(key, next[key], before[key])) patch[key] = next[key]
  }
  if ('price' in patch && next.price !== null) patch.currency = next.currency
  const note = draft.status_note.trim()
  if ('status' in patch && note) patch.status_note = note
  if ('status' in patch && draft.status_inside) patch.status_inside = true
  return patch as ThingPatch
}
