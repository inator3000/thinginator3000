import type { ThingEvent, ThingStatus } from '../api/contracts'
import { assetLabel } from './assetIds'
import { formatMoney } from './currency'
import { fieldValueText } from './fieldValues'
import { type RepeatUnit, repeatText } from './recurrence'
import { DOCUMENT_KIND_LABELS, formatDate, STATUS_LABELS } from './things'

// What a Thing's History says about each entry. Only its History reads it,
// so it loads with the Thing page, not with the app.

/** How History names a purchase. */
type PurchaseRef = {
  purchased_at?: string | null
  vendor?: string | null
  quantity?: number
  total?: string | null
  currency?: string | null
}

/** `15 Oct 2026 · AliExpress · €30`: what of a purchase there is. */
function purchaseMeta(purchase: PurchaseRef): string {
  return [
    purchase.purchased_at && formatDate(purchase.purchased_at),
    purchase.vendor,
    formatMoney(purchase.total, purchase.currency),
  ]
    .filter(Boolean)
    .join(' · ')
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
  /** A done maintenance entry, standing in History for itself. */
  | 'done'

/** A piece of an entry's title or detail line; one with `to` is a link to that page. */
export type TitlePart = { text: string; to?: string }

/** `note`: what the user wrote about it ("Sold on OLX"), on a line of its own.
 * `parts` and `metaParts`: the title and the detail line in pieces, when one
 * of them links somewhere. */
export type EventView = {
  kind: EventKind
  title: string
  meta: string
  note?: string
  parts?: TitlePart[]
  metaParts?: TitlePart[]
}

/** A piece of a line being written: plain text, or a part that may link. */
type Piece = string | TitlePart

/** The pieces as parts, the plain text between links in one part. */
function pieceParts(pieces: readonly Piece[]): TitlePart[] {
  const parts: TitlePart[] = []
  for (const piece of pieces) {
    const part = typeof piece === 'string' ? { text: piece } : piece
    const last = parts.at(-1)
    if (!part.text) continue
    if (last && !last.to && !part.to) last.text += part.text
    else parts.push({ ...part })
  }
  return parts
}

/** The pieces of a detail line, the empty ones left out, between dots. */
function dotted(groups: readonly (readonly Piece[])[]): Piece[] {
  return groups
    .filter((group) => pieceParts(group).length)
    .flatMap((group, index) => (index ? [' · ', ...group] : [...group]))
}

/** An entry's view from the pieces of its title and its detail line: the
 * parts only when one of them links. */
function pieced(
  kind: EventKind,
  title: readonly Piece[],
  meta: readonly Piece[] = [],
  rest: Pick<EventView, 'note'> = {},
): EventView {
  const titleParts = pieceParts(title)
  const metaParts = pieceParts(meta)
  const text = (parts: TitlePart[]) => parts.map((part) => part.text).join('')
  return {
    kind,
    title: text(titleParts),
    meta: text(metaParts),
    ...rest,
    ...(titleParts.some((part) => part.to) ? { parts: titleParts } : {}),
    ...(metaParts.some((part) => part.to) ? { metaParts } : {}),
  }
}

/** One field's line of a field edit, with the field it is about. */
export type FieldLine = EventView & { field: string }

const FIELD_LABELS: Record<string, string> = {
  name: 'name',
  asset_id: 'asset ID',
  notes: 'notes',
  tags: 'tags',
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

function value(field: string, raw: unknown): string {
  if (raw === null || raw === undefined || raw === '') return 'none'
  if (field === 'purchased_at' || field === 'warranty_until') return formatDate(String(raw))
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
  shownFrom: (raw: unknown) => string = shown,
): FieldLine {
  const line = { kind: 'edited' as const, field: label }
  if (blank(to)) {
    const title = blank(from) ? `Cleared ${label}` : `Cleared ${label} (was ${shownFrom(from)})`
    return { ...line, title, meta: '' }
  }
  if (blank(from)) return { ...line, title: `Set ${label}: ${shown(to)}`, meta: '' }
  return { ...line, title: `Changed ${label}`, meta: `${shownFrom(from)} → ${shown(to)}` }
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

// What classes the Thing is in: a class or built-in class added or taken off,
// a class's fields removed from it.
const CLASS_EVENTS: ReadonlySet<string> = new Set([
  'class_applied',
  'class_removed',
  'builtin_added',
  'builtin_removed',
  'class_fields_removed',
  'values_archived',
  'values_restored',
  'archived_values_deleted',
])

// Why values were archived, as the Archived fields section says it.
const ARCHIVED_BECAUSE: Record<string, string> = {
  class_removed: 'class removed',
  class_deleted: 'class deleted',
  field_deleted: 'field deleted',
  type_changed: 'type changed',
  option_removed: 'option removed',
}

type ArchivedEntryValue = { field?: string; value?: string; type?: string }

/** `Capacity: 500, Interface: SATA`: the values an archive entry names. */
function archivedValues(raw: unknown): string {
  const items = Array.isArray(raw) ? (raw as ArchivedEntryValue[]) : []
  return items
    .map((item) => {
      const shown =
        item.type === 'boolean'
          ? item.value === 'true'
            ? 'Yes'
            : 'No'
          : item.type === 'date' && item.value
            ? formatDate(item.value)
            : (item.value ?? '')
      return `${item.field ?? 'a field'}: ${shown}`
    })
    .join(', ')
}

/** Whether a history entry is an edit: a field edit, a photo's or document's
 * entry, or a change of the Thing's classes and the fields they give it (a
 * class or built-in class added or taken off, a class's fields removed, which
 * drops their values here). A class deleted from the workspace is no edit: the
 * entry says the class itself is gone, and stays in view. History's first tab
 * ("Important" outside edit mode) counts edits instead of showing them; in
 * edit mode ("All") and under Changes they show. */
export function isEdit(event: Pick<ThingEvent, 'event_type' | 'payload'>): boolean {
  if (isFieldEdit(event) || FILE_EVENTS.has(event.event_type)) return true
  if (!CLASS_EVENTS.has(event.event_type)) return false
  return (event.payload as { reason?: unknown } | null)?.reason !== 'class_deleted'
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
    const changes =
      (payload.changes as {
        field: string
        type?: string
        from_type?: string
        from: unknown
        to: unknown
      }[]) ?? []
    // A date as the account writes dates, a yes/no as Yes or No (an entry
    // from before the type was written down reads as it was stored); the old
    // value of a field whose type changed, as its old type.
    return changes.map((change) =>
      changeLine(
        change.field,
        change.from,
        change.to,
        (raw) => fieldValueText(change.type ?? 'text', String(raw)),
        (raw) => fieldValueText(change.from_type ?? change.type ?? 'text', String(raw)),
      ),
    )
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

// A class field's values written by the server, not typed: a class applied
// or a block shown (their defaults, what their fields follow), the class
// editor's "Fill empty things too", and the values a field copies from
// another (a duplicate's, Copy or follow's "Copy values now").
const FILLED_BECAUSE: Record<string, string> = {
  class_applied: 'defaults of the class',
  builtin_added: 'defaults of the block',
  default: 'the field’s default',
  copied: 'copied from another field',
  type_changed: 'the field’s type changed',
  option_renamed: 'an option was renamed',
  caught_up: 'it was behind what it follows',
}

/** Why a class's values changed without being typed (a default, a copy, a
 * class save that renamed an option), or '' for an edit by hand. */
export function filledBecause(event: Pick<ThingEvent, 'event_type' | 'payload'>): string {
  if (event.event_type !== 'fields_changed') return ''
  const reason = (event.payload as { reason?: unknown } | null)?.reason
  return FILLED_BECAUSE[String(reason ?? '')] ?? ''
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
  Partial<Pick<ThingEvent, 'id' | 'linkable_thing_ids' | 'linkable_class_ids' | 'maintenance'>>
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
  // The Things and classes the entry names link to their pages while they
  // are still there; one deleted since stays plain text.
  const linkable = new Set(event.linkable_thing_ids ?? [])
  const thing = (ref: Ref, fallback: string): Piece =>
    ref && linkable.has(ref.id) ? { text: ref.name, to: `/things/${ref.id}` } : name(ref, fallback)
  const linkableClasses = new Set(event.linkable_class_ids ?? [])
  const thingClass = (ref: Ref, fallback: string): Piece =>
    ref && linkableClasses.has(ref.id)
      ? { text: ref.name, to: `/classes/${ref.id}` }
      : name(ref, fallback)
  // «RAM of Gaming PC», the Thing a link; «RAM» in an entry from before the
  // parent was recorded.
  const slotPieces = (slot: NonNullable<SlotRef>): Piece[] =>
    slot.parent ? [`${slot.name} of `, thing(slot.parent, '')] : [slot.name]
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
      const where: Piece[] = parent ? ['in ', thing(parent, '')] : []
      const asset = typeof payload.asset_id === 'number' ? assetLabel(payload.asset_id) : ''
      if (payload.source === 'homebox') {
        // The entry stands on the day Homebox made the item; the day it came
        // here is in the payload. An import made before the payload had it
        // wrote the entry that day, so the id holds it, unless an import of
        // an export has written the history again since.
        const imported =
          dayOf(payload.imported_at) ?? (idsAreWriteTimes && event.id ? writtenAt(event.id) : null)
        return pieced(
          'created',
          [asset ? `Created in Homebox as ${asset}` : 'Created in Homebox'],
          dotted([[imported ? `Imported ${formatDate(imported.toISOString())}` : ''], where]),
        )
      }
      return pieced(
        'created',
        [asset ? `Added as ${asset}` : 'Added'],
        dotted([where, [slot ? `into ${slot.name}` : '']]),
      )
    }
    case 'duplicated': {
      const from = payload.from as Ref
      const parent = payload.parent as Ref
      const asset = typeof payload.asset_id === 'number' ? assetLabel(payload.asset_id) : ''
      return pieced(
        'created',
        ['Duplicated from ', thing(from, 'another thing')],
        dotted([[asset && `as ${asset}`], parent ? ['in ', thing(parent, '')] : []]),
      )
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
      let meta: Piece[][]
      if (event.event_type === 'split_into') {
        const to = payload.to as Ref
        const quantity = payload.quantity as { from?: number; to?: number } | undefined
        meta = [
          [asset],
          to ? ['to ', thing(to, '')] : ['to the top level'],
          [slot ? `into ${slot.name}` : ''],
          [quantity ? `${quantity.to} left of ${quantity.from}` : ''],
        ]
      } else {
        const parent = payload.parent as Ref
        meta = [
          [asset && `as ${asset}`],
          parent ? ['in ', thing(parent, '')] : [],
          [slot ? `into ${slot.name}` : ''],
        ]
      }
      return pieced('moved', [lead, thing(other, 'another thing')], dotted(meta))
    }
    case 'moved': {
      const from = payload.from as Ref
      const to = payload.to as Ref
      const slot = payload.slot as { from?: Ref; to?: Ref } | undefined
      const meta = [
        payload.reason === 'parent_deleted'
          ? [thing(from, 'its place'), ' was deleted']
          : from
            ? ['from ', thing(from, '')]
            : ['from the top level'],
        [slot?.to ? `into ${slot.to.name}` : slot?.from ? `out of ${slot.from.name}` : ''],
      ]
      return pieced(
        'moved',
        to ? ['Moved to ', thing(to, '')] : ['Moved to the top level'],
        dotted(meta),
      )
    }
    case 'status_changed': {
      const to = String(payload.to) as ThingStatus
      const from = String(payload.from) as ThingStatus
      const note = typeof payload.note === 'string' ? payload.note.trim() : ''
      // Marked with the Thing it is inside ("Also mark the things inside").
      const container = payload.container as Ref | undefined
      const meta = [
        [`was ${(STATUS_LABELS[from] ?? from).toLowerCase()}`],
        container ? ['with ', thing(container, 'another thing')] : [],
      ]
      return pieced(
        'status',
        [`Marked ${(STATUS_LABELS[to] ?? to).toLowerCase()}`],
        dotted(meta),
        note ? { note } : {},
      )
    }
    case 'updated':
      return editView(fieldEditLines(event) ?? [])
    case 'fields_changed': {
      // Values the Thing got without typing: why, beside what changed.
      const view = editView(fieldEditLines(event) ?? [])
      const why = filledBecause(event)
      return why ? { ...view, meta: [view.meta, why].filter(Boolean).join(' · ') } : view
    }
    case 'child_deleted':
      return pieced(
        'removed',
        ['Deleted ', thing(payload.child as Ref, 'a thing')],
        [childrenDecision(payload)],
      )
    case 'deleted':
      return { kind: 'removed', title: 'Deleted', meta: childrenDecision(payload) }
    case 'class_applied':
      return pieced('edited', ['Is now a ', thingClass(payload.class as Ref, 'class')])
    case 'class_removed': {
      const dropped = Number(payload.dropped_values ?? 0)
      const archived = Number(payload.archived_values ?? 0)
      const cleared = Number(payload.cleared_slots ?? 0)
      const parts = [
        payload.reason === 'class_deleted' ? 'the class was deleted' : '',
        archived ? `${archived} ${archived === 1 ? 'value' : 'values'} archived` : '',
        dropped ? `${dropped} ${dropped === 1 ? 'value' : 'values'} dropped` : '',
        cleared ? `${cleared} out of its slots` : '',
      ]
      return pieced(
        'removed',
        ['No longer a ', thingClass(payload.class as Ref, 'class')],
        [parts.filter(Boolean).join(' · ')],
      )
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
      // Gone for good; those kept are under archived_values.
      const lost = (payload.dropped_values as string[] | undefined) ?? []
      const archived = (payload.archived_values as string[] | undefined) ?? []
      const meta = [
        archived.length ? `archived ${archived.join(', ')}` : '',
        lost.length ? `dropped ${lost.join(', ')}` : '',
      ]
      return pieced(
        'removed',
        [thingClass(payload.class as Ref, 'Class'), ' fields removed'],
        [meta.filter(Boolean).join(' · ')],
      )
    }
    case 'values_archived':
      return pieced(
        'removed',
        ['Archived ', archivedValues(payload.values)],
        [
          thingClass(payload.class as Ref, 'class'),
          ` · ${ARCHIVED_BECAUSE[String(payload.reason)] ?? 'archived'}`,
        ],
      )
    case 'values_restored': {
      const replaced = (payload.values as { replaced?: string }[] | undefined)?.[0]?.replaced
      const how =
        payload.reason === 'by_hand' ? 'restored by hand' : 'brought back from the archive'
      return pieced(
        'edited',
        ['Restored ', archivedValues(payload.values)],
        [
          thingClass(payload.class as Ref, 'class'),
          ` · ${how}`,
          replaced ? ` · was ${replaced}` : '',
        ],
      )
    }
    case 'archived_values_deleted':
      return pieced(
        'removed',
        ['Deleted archived ', archivedValues(payload.values)],
        [(payload.class as Ref)?.name ?? ''],
      )
    case 'slot_filled':
    case 'slot_cleared': {
      const lead = event.event_type === 'slot_filled' ? 'Installed ' : 'Took out '
      const field = payload.field as Ref
      return pieced(
        'slot',
        [lead, thing(payload.child as Ref, 'a thing')],
        [event.event_type === 'slot_filled' ? name(field, '') : `from ${name(field, 'a slot')}`],
      )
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
        to &&
        from &&
        (from.parent && from.parent.id !== to.parent?.id ? slotPieces(from) : [from.name])
      const slot = to ?? from
      const lead = to ? 'Fills ' : 'Out of '
      const reason = why[String(payload.reason)]
      return pieced(
        'slot',
        slot ? [lead, ...slotPieces(slot)] : ['Out of its slot'],
        reason ? [reason] : was ? ['was ', ...was] : [],
      )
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
    case 'maintenance_record': {
      // A done maintenance entry ("Broke", "Repaired"): its title, its cost
      // and its whole notes. Its day is the row's time.
      const entry = event.maintenance
      if (!entry) return { kind: 'done', title: 'Maintenance', meta: '' }
      const notes = entry.notes?.trim() ?? ''
      return {
        kind: 'done',
        title: entry.title,
        meta: formatMoney(entry.cost, entry.currency),
        ...(notes ? { note: notes } : {}),
      }
    }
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
    case 'purchase_added': {
      const purchase = (payload.purchase ?? {}) as PurchaseRef
      const stock = payload.quantity as { from: number; to: number } | undefined
      return {
        kind: 'edited',
        title: `Bought ${purchase.quantity ?? 1}`,
        meta: [purchaseMeta(purchase), stock && `quantity ${stock.from} → ${stock.to}`]
          .filter(Boolean)
          .join(' · '),
      }
    }
    case 'purchase_updated':
      return {
        kind: 'edited',
        title: 'Purchase changed',
        meta: [
          purchaseMeta((payload.purchase ?? {}) as PurchaseRef),
          payload.reason === 'split_repair' && 'without the pieces split off before',
        ]
          .filter(Boolean)
          .join(' · '),
      }
    case 'purchase_removed':
      return {
        kind: 'removed',
        title: 'Purchase removed',
        meta: purchaseMeta((payload.purchase ?? {}) as PurchaseRef),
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
