import { localDateKey, parseLocalDate } from '@inator/ui-kit/v2'
import type { PlaceNode, ThingEvent, ThingRef, ThingStatus, ThingSummary } from '../api/contracts'
import { assetLabel } from './assetIds'
import { formatMoney, lineTotal } from './currency'
import { type RepeatUnit, repeatText } from './recurrence'

const DAY_MS = 86_400_000

export const STATUS_LABELS: Record<ThingStatus, string> = {
  owned: 'Owned',
  wanted: 'Wanted',
  gone: 'Gone',
}

export const STATUS_TONES: Record<ThingStatus, 'success' | 'warning' | 'neutral'> = {
  owned: 'success',
  wanted: 'warning',
  gone: 'neutral',
}

const FIELD_LABELS: Record<string, string> = {
  name: 'name',
  asset_id: 'asset ID',
  notes: 'notes',
  tags: 'tags',
  is_place: 'place',
  quantity: 'quantity',
  manufacturer: 'manufacturer',
  model: 'model',
  serial_number: 'serial number',
  purchased_at: 'purchase date',
  price: 'price',
  currency: 'currency',
  vendor: 'shop',
  link: 'link',
  warranty_until: 'warranty',
}

/**
 * The local calendar day an ISO value names. A pure date (`2026-02-03`) is
 * that day; a timestamp (`2026-02-02T22:30:00Z`) is the reader's day of that
 * moment, which east of UTC is often the day after its first ten characters.
 */
function localDay(value: string): Date | null {
  if (value.length > 10) {
    const at = new Date(value)
    if (!Number.isNaN(at.getTime())) {
      return new Date(at.getFullYear(), at.getMonth(), at.getDate())
    }
  }
  return parseLocalDate(value.slice(0, 10))
}

/** `3 Feb 2026` for an ISO date or timestamp, read as a local calendar day. */
export function formatDate(value: string | null | undefined): string {
  if (!value) return ''
  const day = localDay(value)
  if (!day) return value
  return day.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

/** How long ago an ISO day or moment was, short: "today", "3d ago", "5mo ago", "2y ago";
 * whole days, then whole calendar months, then whole years. Nothing for a day
 * still to come or one that cannot be read. */
export function agoText(value: string | null | undefined, today: Date = new Date()): string {
  if (!value) return ''
  const day = localDay(value)
  if (!day) return ''
  const days = -daysUntil(value, today)
  if (days < 0) return ''
  if (days === 0) return 'today'
  let months = (today.getFullYear() - day.getFullYear()) * 12 + today.getMonth() - day.getMonth()
  if (today.getDate() < day.getDate()) months -= 1
  if (months < 1) return `${days}d ago`
  if (months < 12) return `${months}mo ago`
  return `${Math.floor(months / 12)}y ago`
}

/** Whole local days from `today` to the ISO date or timestamp; negative once it has passed. */
export function daysUntil(value: string, today: Date = new Date()): number {
  const day = localDay(value)
  if (!day) return Number.NaN
  const start = new Date(today.getFullYear(), today.getMonth(), today.getDate())
  return Math.round((day.getTime() - start.getTime()) / DAY_MS)
}

export type WarrantyState = { days: number; text: string; tone: 'success' | 'warning' | 'neutral' }

/** A new workspace's "ends soon" window; each workspace may set its own in Settings. */
export const WARRANTY_SOON_DAYS = 30

/**
 * How a warranty end reads: green with time left, amber within `soonDays`
 * (the workspace's "ends soon"), grey once over.
 */
export function warrantyState(
  until: string | null | undefined,
  today?: Date,
  soonDays: number = WARRANTY_SOON_DAYS,
): WarrantyState | null {
  if (!until) return null
  const days = daysUntil(until, today)
  if (Number.isNaN(days)) return null
  if (days < 0) {
    const ago = -days
    return { days, text: `ended ${ago} ${ago === 1 ? 'day' : 'days'} ago`, tone: 'neutral' }
  }
  if (days === 0) return { days, text: 'ends today', tone: 'warning' }
  return {
    days,
    text: `${days} ${days === 1 ? 'day' : 'days'} left`,
    tone: days <= soonDays ? 'warning' : 'success',
  }
}

export function pathText(path: readonly ThingRef[]): string {
  return path.map((step) => step.name).join(' › ')
}

/** Where a Thing lives below `within`, the Thing whose own page lists it:
    nothing for one directly in it, the whole path for one not in it at all. */
export function pathBelow(path: readonly ThingRef[], within?: string): readonly ThingRef[] {
  const at = within ? path.findIndex((step) => step.id === within) : -1
  return at < 0 ? path : path.slice(at + 1)
}

type PlaceTreeNode = Pick<PlaceNode, 'id' | 'name' | 'parent_id'>

/** A place picker's options, in the tree's order, each labelled with its path (`Garage › Rack`). */
export function placePathOptions(
  nodes: readonly PlaceTreeNode[],
): { label: string; value: string }[] {
  const byId = new Map(nodes.map((node) => [node.id, node]))
  const label = (id: string) => {
    const parts: string[] = []
    for (
      let node = byId.get(id);
      node;
      node = node.parent_id ? byId.get(node.parent_id) : undefined
    ) {
      parts.unshift(node.name)
    }
    return parts.join(' › ')
  }
  return nodes.map((node) => ({ label: label(node.id), value: node.id }))
}

type MakerModel = {
  manufacturer?: string | null
  model?: string | null
  /** The workspace's built-in fields its pages leave out. */
  hidden_fields?: readonly string[]
}

/** What a Thing is: maker and model, those the workspace shows. */
function makerModelText(thing: MakerModel): string {
  const hidden = thing.hidden_fields ?? []
  return (['manufacturer', 'model'] as const)
    .filter((column) => !hidden.includes(column))
    .map((column) => thing[column])
    .filter((part): part is string => !!part)
    .join(' · ')
}

/** The one line under a Thing's name in lists: what it is, or how many. */
export function thingSubtitle(thing: MakerModel & { quantity: number }): string {
  const what = makerModelText(thing)
  if (thing.quantity <= 1) return what
  return what ? `${what} · ×${thing.quantity}` : `×${thing.quantity}`
}

/** "N incl. nested": every Thing below, at any depth, not just the direct ones. */
export function nestedText(count: number): string {
  return `${count} incl. nested`
}

export function insideText(count: number): string {
  return count ? `${count} inside` : ''
}

export type EventKind =
  | 'created'
  | 'edited'
  | 'moved'
  | 'status'
  | 'removed'
  | 'slot'
  | 'photo'
  | 'document'
  | 'maintenance'

/** A piece of an entry's title; one with `to` is a link to that page. */
export type TitlePart = { text: string; to?: string }

/** `note`: what the user wrote about it ("Sold on OLX"), on a line of its own.
 * `parts`: the title in pieces, when one of them links somewhere. */
export type EventView = {
  kind: EventKind
  title: string
  meta: string
  note?: string
  parts?: TitlePart[]
}

/** One field's line of a field edit, with the field it is about. */
export type FieldLine = EventView & { field: string }

export const STATUS_NOTE_MAX = 500

/** What the "Why?" of a change of status suggests, by the status it changes to. */
export function statusNotePlaceholder(status: ThingStatus): string {
  if (status === 'gone') return 'Sold, given away, broke…'
  if (status === 'wanted') return 'Lost it, want a new one…'
  return 'Bought it, found it…'
}

export const DOCUMENT_KIND_LABELS: Record<string, string> = {
  manual: 'Manual',
  receipt: 'Receipt',
  warranty: 'Warranty',
  other: 'Other',
}

type Ref = { id: string; name: string } | null | undefined

const MAINTENANCE_FIELDS: Record<string, string> = {
  title: 'name',
  cost: 'cost',
  currency: 'currency',
  scheduled_on: 'planned day',
  done_on: 'done day',
  notes: 'notes',
}

function entryTitle(payload: Record<string, unknown>): string {
  return (payload.maintenance as { title?: string } | null)?.title ?? 'an entry'
}

// A series' rule as Edit repeat names it.
const SERIES_FIELDS: Record<string, string> = {
  every: 'how often',
  unit: 'how often',
  anchor: 'counted from',
  next: 'next one',
}

function seriesTitle(payload: Record<string, unknown>): string {
  return (payload.series as { title?: string } | null)?.title ?? 'an entry'
}

/** `next 17 Feb 2027`: the entry a Mark done or a Skip planned. */
function nextText(payload: Record<string, unknown>): string {
  const next = payload.next as { scheduled_on?: string } | null | undefined
  return next?.scheduled_on ? `next ${formatDate(next.scheduled_on)}` : ''
}

function name(ref: Ref, fallback: string): string {
  return ref?.name ?? fallback
}

/** A slot as the Thing in it sees it; `parent` only in entries written since it was recorded. */
type SlotRef = { id: string; name: string; class?: Ref; parent?: Ref } | null | undefined

/** «RAM of Gaming PC»; «RAM» in an entry from before the parent was recorded. */
function slotText(slot: NonNullable<SlotRef>): string {
  return slot.parent ? `${slot.name} of ${slot.parent.name}` : slot.name
}

function value(field: string, raw: unknown): string {
  if (raw === null || raw === undefined || raw === '') return 'none'
  if (field === 'purchased_at' || field === 'warranty_until') return formatDate(String(raw))
  if (field === 'is_place') return raw ? 'yes' : 'no'
  if (field === 'asset_id') return assetLabel(Number(raw))
  return String(raw)
}

function childrenDecision(payload: Record<string, unknown>): string {
  const moved = Number(payload.moved_children ?? 0)
  const deleted = Number(payload.deleted_descendants ?? 0)
  if (payload.children === 'move_to_parent') return `${moved} inside moved up`
  if (payload.children === 'delete_subtree') return `${deleted} inside deleted with it`
  return ''
}

/** Empty for a history entry: nothing, or only spaces. */
function blank(raw: unknown): boolean {
  return raw === null || raw === undefined || (typeof raw === 'string' && raw.trim() === '')
}

/**
 * One field's change: «Set manufacturer: DELONGHI» from nothing, «Cleared
 * manufacturer (was DELONGHI)» to nothing, else «Changed manufacturer» with
 * the old and the new value.
 */
function changeLine(
  label: string,
  from: unknown,
  to: unknown,
  shown: (raw: unknown) => string,
): FieldLine {
  const line = { kind: 'edited' as const, field: label }
  if (blank(to)) {
    const title = blank(from) ? `Cleared ${label}` : `Cleared ${label} (was ${shown(from)})`
    return { ...line, title, meta: '' }
  }
  if (blank(from)) return { ...line, title: `Set ${label}: ${shown(to)}`, meta: '' }
  return { ...line, title: `Changed ${label}`, meta: `${shown(from)} → ${shown(to)}` }
}

/** Whether a history entry is a field edit, which History groups by save. */
export function isFieldEdit(event: Pick<ThingEvent, 'event_type'>): boolean {
  return event.event_type === 'updated' || event.event_type === 'fields_changed'
}

// The photos' and documents' bookkeeping: what the Photos and Documents cards
// show already, an edit of the Thing like a field's.
const FILE_EVENTS: ReadonlySet<string> = new Set([
  'photo_added',
  'photo_removed',
  'cover_changed',
  'document_added',
  'document_updated',
  'document_removed',
])

/** Whether a history entry is an edit: a field edit or a photo's or document's
 * entry. History shows edits only in edit mode, and counts them outside it. */
export function isEdit(event: Pick<ThingEvent, 'event_type'>): boolean {
  return isFieldEdit(event) || FILE_EVENTS.has(event.event_type)
}

/**
 * A field edit's line per field it changed, the Thing's own (`updated`) or a
 * class's (`fields_changed`); null for any other entry.
 */
export function fieldEditLines(
  event: Pick<ThingEvent, 'event_type' | 'payload'>,
): FieldLine[] | null {
  const payload = event.payload as Record<string, unknown>
  if (event.event_type === 'fields_changed') {
    const changes = (payload.changes as { field: string; from: unknown; to: unknown }[]) ?? []
    return changes.map((change) => changeLine(change.field, change.from, change.to, String))
  }
  if (event.event_type !== 'updated') return null
  const fields = (payload.fields as string[] | undefined) ?? []
  const changes = (payload.changes as Record<string, { from: unknown; to: unknown }>) ?? {}
  const tags = payload.tags as { added?: string[]; removed?: string[] } | undefined
  return fields.map((field) => {
    const label = FIELD_LABELS[field] ?? field
    const change = changes[field]
    if (change) return changeLine(label, change.from, change.to, (raw) => value(field, raw))
    if (field === 'tags' && tags) {
      const parts = [
        ...(tags.added ?? []).map((tag) => `+${tag}`),
        ...(tags.removed ?? []).map((tag) => `−${tag}`),
      ]
      return { kind: 'edited', field: label, title: 'Changed tags', meta: parts.join(' ') }
    }
    return { kind: 'edited', field: label, title: `Changed ${label}`, meta: '' }
  })
}

/** Field edits as one row: the field's own line when it is one, else how many and which. */
export function editView(lines: FieldLine[]): EventView {
  const [only] = lines
  if (lines.length === 1 && only) return { kind: only.kind, title: only.title, meta: only.meta }
  if (!lines.length) return { kind: 'edited', title: 'Edited', meta: '' }
  return {
    kind: 'edited',
    title: `Edited ${lines.length} fields`,
    meta: lines.map((line) => line.field).join(', '),
  }
}

/** When a row with a UUIDv7 id was written: the id's first 48 bits are its
 * Unix time in milliseconds, set by the server as it writes the row. A
 * history replayed by an import of a Thinginator export was written again
 * then, so there it is not the day of anything the row says. */
function writtenAt(id: string): Date | null {
  const hex = id.replace(/-/g, '')
  if (!/^[0-9a-f]{32}$/i.test(hex) || hex[12] !== '7') return null
  return new Date(Number.parseInt(hex.slice(0, 12), 16))
}

function dayOf(value: unknown): Date | null {
  if (typeof value !== 'string') return null
  const at = new Date(value)
  return Number.isNaN(at.getTime()) ? null : at
}

type DescribedEvent = Pick<ThingEvent, 'event_type' | 'payload'> &
  Partial<Pick<ThingEvent, 'id' | 'linkable_thing_ids'>>
type DescribeOptions = {
  /** The entries' ids hold the time each was first written: no import of an
   * export has replayed this history. Without that, an id says nothing. */
  idsAreWriteTimes?: boolean
}

/** A history row: what happened, in a title and one detail line. */
export function describeEvent(event: DescribedEvent, options: DescribeOptions = {}): EventView {
  try {
    return describeKnownEvent(event, options)
  } catch {
    // An imported history entry may hold anything: the rest of the page still reads.
    return { kind: 'edited', title: 'Changed', meta: '' }
  }
}

function describeKnownEvent(
  event: DescribedEvent,
  { idsAreWriteTimes = false }: DescribeOptions,
): EventView {
  const payload = event.payload as Record<string, unknown>
  const linkable = new Set(event.linkable_thing_ids ?? [])
  switch (event.event_type) {
    case 'imported': {
      const was = typeof payload.from_asset_id === 'number' ? assetLabel(payload.from_asset_id) : ''
      return {
        kind: 'created',
        title: 'Imported from an export',
        meta: was ? `was ${was} there` : '',
      }
    }
    case 'created': {
      const parent = payload.parent as Ref
      const slot = payload.slot as Ref
      const where = parent ? `in ${parent.name}` : ''
      const asset = typeof payload.asset_id === 'number' ? assetLabel(payload.asset_id) : ''
      if (payload.source === 'homebox') {
        // The entry stands on the day Homebox made the item; the day it came
        // here is in the payload. An import made before the payload had it
        // wrote the entry that day, so the id holds it, unless an import of
        // an export has written the history again since.
        const imported =
          dayOf(payload.imported_at) ?? (idsAreWriteTimes && event.id ? writtenAt(event.id) : null)
        return {
          kind: 'created',
          title: asset ? `Created in Homebox as ${asset}` : 'Created in Homebox',
          meta: [imported && `Imported ${formatDate(localDateKey(imported))}`, where]
            .filter(Boolean)
            .join(' · '),
        }
      }
      return {
        kind: 'created',
        title: asset ? `Added as ${asset}` : 'Added',
        meta: slot ? `${where} · into ${slot.name}` : where,
      }
    }
    case 'duplicated': {
      const from = payload.from as Ref
      const parent = payload.parent as Ref
      const asset = typeof payload.asset_id === 'number' ? assetLabel(payload.asset_id) : ''
      return {
        kind: 'created',
        title: `Duplicated from ${name(from, 'another thing')}`,
        meta: [asset && `as ${asset}`, parent && `in ${parent.name}`].filter(Boolean).join(' · '),
      }
    }
    case 'split_into':
    case 'split_from': {
      // Some of it moved, split off into a new Thing: each names the other,
      // a link to its page while it is still there.
      const other = payload.thing as Ref
      const count = Number(payload.count)
      const lead = `Split ${count} ${event.event_type === 'split_into' ? 'into' : 'from'} `
      const asset = typeof payload.asset_id === 'number' ? assetLabel(payload.asset_id) : ''
      const slot = payload.slot as Ref
      let meta: string[]
      if (event.event_type === 'split_into') {
        const to = payload.to as Ref
        const quantity = payload.quantity as { from?: number; to?: number } | undefined
        meta = [
          asset,
          to ? `to ${to.name}` : 'to the top level',
          slot ? `into ${slot.name}` : '',
          quantity ? `${quantity.to} left of ${quantity.from}` : '',
        ]
      } else {
        const parent = payload.parent as Ref
        meta = [
          asset && `as ${asset}`,
          parent ? `in ${parent.name}` : '',
          slot ? `into ${slot.name}` : '',
        ]
      }
      const otherName = name(other, 'another thing')
      return {
        kind: 'moved',
        title: `${lead}${otherName}`,
        meta: meta.filter(Boolean).join(' · '),
        ...(other && linkable.has(other.id)
          ? { parts: [{ text: lead }, { text: otherName, to: `/things/${other.id}` }] }
          : {}),
      }
    }
    case 'moved': {
      const from = payload.from as Ref
      const to = payload.to as Ref
      const title = to ? `Moved to ${to.name}` : 'Moved to the top level'
      const slot = payload.slot as { from?: Ref; to?: Ref } | undefined
      const meta = [
        payload.reason === 'parent_deleted'
          ? `${name(from, 'its place')} was deleted`
          : from
            ? `from ${from.name}`
            : 'from the top level',
        slot?.to ? `into ${slot.to.name}` : slot?.from ? `out of ${slot.from.name}` : '',
      ]
      return { kind: 'moved', title, meta: meta.filter(Boolean).join(' · ') }
    }
    case 'status_changed': {
      const to = String(payload.to) as ThingStatus
      const from = String(payload.from) as ThingStatus
      const note = typeof payload.note === 'string' ? payload.note.trim() : ''
      return {
        kind: 'status',
        title: `Marked ${(STATUS_LABELS[to] ?? to).toLowerCase()}`,
        meta: `was ${(STATUS_LABELS[from] ?? from).toLowerCase()}`,
        ...(note ? { note } : {}),
      }
    }
    case 'updated':
    case 'fields_changed':
      return editView(fieldEditLines(event) ?? [])
    case 'child_deleted':
      return {
        kind: 'removed',
        title: `Deleted ${name(payload.child as Ref, 'a thing')}`,
        meta: childrenDecision(payload),
      }
    case 'deleted':
      return { kind: 'removed', title: 'Deleted', meta: childrenDecision(payload) }
    case 'class_applied':
      return { kind: 'edited', title: `Is now a ${name(payload.class as Ref, 'class')}`, meta: '' }
    case 'class_removed': {
      const dropped = Number(payload.dropped_values ?? 0)
      const cleared = Number(payload.cleared_slots ?? 0)
      const parts = [
        payload.reason === 'class_deleted' ? 'the class was deleted' : '',
        dropped ? `${dropped} ${dropped === 1 ? 'value' : 'values'} dropped` : '',
        cleared ? `${cleared} out of its slots` : '',
      ]
      return {
        kind: 'removed',
        title: `No longer a ${name(payload.class as Ref, 'class')}`,
        meta: parts.filter(Boolean).join(' · '),
      }
    }
    case 'builtin_added':
      return {
        kind: 'edited',
        title: `Added ${payload.name ?? 'a built-in class'}`,
        meta: payload.reason === 'values_set' ? 'a value was set in it' : '',
      }
    case 'builtin_removed': {
      const dropped = Number(payload.dropped_values ?? 0)
      const changes = (payload.changes as Record<string, unknown> | undefined) ?? {}
      const parts = [
        dropped ? `${dropped} ${dropped === 1 ? 'value' : 'values'} cleared` : '',
        'quantity' in changes ? 'quantity back to 1' : '',
      ]
      return {
        kind: 'removed',
        title: `Removed ${payload.name ?? 'a built-in class'}`,
        meta: parts.filter(Boolean).join(' · '),
      }
    }
    case 'class_fields_removed': {
      const dropped = (payload.dropped_values as string[] | undefined) ?? []
      return {
        kind: 'removed',
        title: `${name(payload.class as Ref, 'Class')} fields removed`,
        meta: dropped.length ? `dropped ${dropped.join(', ')}` : '',
      }
    }
    case 'slot_filled':
      return {
        kind: 'slot',
        title: `Installed ${name(payload.child as Ref, 'a thing')}`,
        meta: name(payload.field as Ref, ''),
      }
    case 'slot_cleared':
      return {
        kind: 'slot',
        title: `Took out ${name(payload.child as Ref, 'a thing')}`,
        meta: `from ${name(payload.field as Ref, 'a slot')}`,
      }
    case 'slot_changed': {
      const to = payload.to as SlotRef
      const from = payload.from as SlotRef
      const why: Record<string, string> = {
        class_removed: 'its class was removed',
        field_removed: 'the slot was deleted',
      }
      // «was GPU» unless the old slot is of another Thing than the new one.
      const was =
        to && from && (from.parent && from.parent.id !== to.parent?.id ? slotText(from) : from.name)
      const slot = to ?? from
      const lead = to ? 'Fills' : 'Out of'
      // The Thing the slot is of links to its page while it is still there.
      const parent = slot?.parent && linkable.has(slot.parent.id) ? slot.parent : null
      return {
        kind: 'slot',
        title: slot ? `${lead} ${slotText(slot)}` : 'Out of its slot',
        meta: why[String(payload.reason)] ?? (was ? `was ${was}` : ''),
        ...(slot && parent
          ? {
              parts: [
                { text: `${lead} ${slot.name} of ` },
                { text: parent.name, to: `/things/${parent.id}` },
              ],
            }
          : {}),
      }
    }
    case 'slots_overridden': {
      const to = payload.to as { min: number; max: number | null } | null
      const field = name(payload.field as Ref, 'slot')
      return {
        kind: 'edited',
        title: to ? `Set ${field} slots for this thing` : `${field} slots back to the class`,
        meta: to ? `${to.min} required · ${to.max === null ? 'no limit' : `max ${to.max}`}` : '',
      }
    }
    case 'photo_added':
      return {
        kind: 'photo',
        title: payload.cover ? 'Photo added as the cover' : 'Photo added',
        meta: name(payload.photo as Ref, ''),
      }
    case 'photo_removed':
      return { kind: 'removed', title: 'Photo removed', meta: name(payload.photo as Ref, '') }
    case 'cover_changed':
      return { kind: 'photo', title: 'Cover changed', meta: name(payload.to as Ref, '') }
    case 'document_added': {
      const kind = payload.kind ? DOCUMENT_KIND_LABELS[String(payload.kind)] : ''
      return {
        kind: 'document',
        title: kind ? `${kind} added` : 'Document added',
        meta: name(payload.document as Ref, ''),
      }
    }
    case 'document_updated':
      return {
        kind: 'document',
        title: 'Document changed',
        meta: name(payload.document as Ref, ''),
      }
    case 'document_removed':
      return { kind: 'removed', title: 'Document removed', meta: name(payload.document as Ref, '') }
    case 'maintenance': {
      // Imported from Homebox, on the day it was done (or planned for).
      const cost = formatMoney(payload.cost as string | null, payload.currency as string | null)
      const parts = [payload.description as string | null, cost && `cost ${cost}`]
      return {
        kind: 'maintenance',
        title: `${payload.scheduled ? 'Planned maintenance' : 'Maintenance'}: ${payload.name}`,
        meta: parts.filter(Boolean).join(', '),
      }
    }
    case 'maintenance_added': {
      const done = payload.done_on as string | null
      const day = done ?? (payload.scheduled_on as string | null)
      const cost = formatMoney(payload.cost as string | null, payload.currency as string | null)
      return {
        kind: 'maintenance',
        title: `${done ? 'Maintenance logged' : 'Maintenance planned'}: ${entryTitle(payload)}`,
        meta: [day && (done ? `done ${formatDate(day)}` : `for ${formatDate(day)}`), cost]
          .filter(Boolean)
          .join(' · '),
      }
    }
    case 'maintenance_done': {
      const changes = (payload.changes ?? {}) as Record<string, { to: unknown }>
      const done = changes.done_on?.to as string | undefined
      return {
        kind: 'maintenance',
        title: `Maintenance done: ${entryTitle(payload)}`,
        meta: [done && formatDate(done), nextText(payload)].filter(Boolean).join(' · '),
      }
    }
    case 'maintenance_skipped':
      return {
        kind: 'maintenance',
        title: `Maintenance skipped: ${entryTitle(payload)}`,
        meta: [payload.skipped_on && formatDate(payload.skipped_on as string), nextText(payload)]
          .filter(Boolean)
          .join(' · '),
      }
    case 'maintenance_series_added':
      return {
        kind: 'maintenance',
        title: `Maintenance repeats: ${seriesTitle(payload)}`,
        meta: repeatText({
          every: Number(payload.every),
          unit: payload.unit as RepeatUnit,
        }),
      }
    case 'maintenance_series_updated':
      return {
        kind: 'maintenance',
        title: `Repeat changed: ${seriesTitle(payload)}`,
        meta: [
          ...new Set(
            ((payload.fields ?? []) as string[]).map(
              (field) => SERIES_FIELDS[field] ?? MAINTENANCE_FIELDS[field] ?? field,
            ),
          ),
        ].join(', '),
      }
    case 'maintenance_series_removed':
      return { kind: 'removed', title: 'Stopped repeating', meta: seriesTitle(payload) }
    case 'maintenance_updated':
      return {
        kind: 'maintenance',
        title: `Maintenance changed: ${entryTitle(payload)}`,
        meta: ((payload.fields ?? []) as string[])
          .map((field) => MAINTENANCE_FIELDS[field] ?? field)
          .join(', '),
      }
    case 'maintenance_removed':
      return { kind: 'removed', title: 'Maintenance removed', meta: entryTitle(payload) }
    default:
      return { kind: 'edited', title: event.event_type, meta: '' }
  }
}

/** `14:05` today, `Yesterday`, else the date. */
export function whenText(iso: string, now: Date = new Date()): string {
  const at = new Date(iso)
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  if (at.getTime() >= startOfToday) {
    return at.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
  }
  if (at.getTime() >= startOfToday - DAY_MS) return 'Yesterday'
  return at.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

/** What the Thing cost in all, as the totals count it: its price times its quantity. */
export function thingTotal(thing: Pick<ThingSummary, 'price' | 'currency' | 'quantity'>): string {
  if (thing.price === null) return ''
  return formatMoney(lineTotal(thing.price, thing.quantity), thing.currency)
}
