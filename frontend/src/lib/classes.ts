import type {
  ClassFieldInput,
  ClassInput,
  FieldType,
  SlotState,
  ThingClass,
  ThingField,
} from '../api/contracts'
import { refName, reservedSection } from './thingQuery'

/** What a class page asks before its unsaved changes are left behind. */
export const LEAVE_PROMPT = {
  title: 'Leave without saving?',
  content: 'The changes to this class are not saved yet.',
  confirmLabel: 'Leave',
  cancelLabel: 'Keep editing',
}

export const FIELD_TYPE_LABELS: Record<FieldType, string> = {
  text: 'Text',
  number: 'Number',
  url: 'Link',
  item: 'Item slot',
}

/** One field as the class editor holds it; `id` is empty for a field not saved yet. */
export type FieldDraft = {
  key: string
  id: string | null
  name: string
  type: FieldType
  unit: string
  required: boolean
  /** Null while the editor's Required count is cleared; saved as 0. */
  min: number | null
  max: number | null
  /** The ids of the classes an item slot accepts, in order; none = any thing. */
  accepts: string[]
  /** What a Thing gets in it when the class is applied ('' = nothing). */
  default: string
  /** Saved with a default: Things that have the class and leave it empty get it too. */
  fillEmpty: boolean
  /** The source the server copies each change of into this field, per Thing,
   * until it is changed by hand there. */
  follows: FieldSource | null
  /** The field whose values the save copies in where a thing leaves this
   * one empty: a duplicate's original, or the source picked for a saved field. */
  copyFrom: FieldSource | null
  /** Whether the save copies `copyFrom`'s values in (Duplicate's "Copy values",
   * a saved field's "Copy values from"). */
  copyValues: boolean
}

/** What a field's ⋮ does. */
export type FieldMenuKey = 'up' | 'down' | 'duplicate' | 'delete'

/** A field (or a built-in field, by `column`) another one follows; `name` as
 * "Box → Height". */
type FieldSource = { field_id: string | null; column: string | null; name: string }

export type ClassDraft = {
  name: string
  description: string
  fields: FieldDraft[]
}

let keys = 0
function nextKey(): string {
  keys += 1
  return `f${keys}`
}

export function emptyField(type: FieldType = 'text'): FieldDraft {
  return {
    key: nextKey(),
    id: null,
    name: '',
    type,
    unit: '',
    required: false,
    min: 0,
    max: null,
    accepts: [],
    default: '',
    fillEmpty: false,
    follows: null,
    copyFrom: null,
    copyValues: false,
  }
}

/** Saved fields as the editor holds them. */
export function fieldDrafts(fields: ThingClass['fields']): FieldDraft[] {
  return fields.map((field) => ({
    key: nextKey(),
    id: field.id,
    name: field.name,
    type: field.type,
    unit: field.unit ?? '',
    required: field.required,
    min: field.min,
    max: field.max,
    accepts: field.accepts_classes.map((cls) => cls.id),
    default: field.default ?? '',
    fillEmpty: false,
    follows: field.follows ?? null,
    copyFrom: null,
    copyValues: false,
  }))
}

/** "Height (copy)", or "Height (copy 2)" when that one is taken. */
function copyName(name: string, taken: readonly string[]): string {
  const names = new Set(taken.map((item) => item.trim().toLocaleLowerCase()))
  const base = name.trim() || 'Field'
  for (let count = 1; ; count += 1) {
    const candidate = count === 1 ? `${base} (copy)` : `${base} (copy ${count})`
    if (!names.has(candidate.toLocaleLowerCase())) return candidate
  }
}

/** The editor's Duplicate field: the same settings under a new name. A saved
 * value field's copy follows it (or what it follows: a follower follows no
 * follower) and starts with its values; a slot, or a field not saved yet,
 * is copied alone. */
export function duplicateField(
  field: FieldDraft,
  className: string,
  taken: readonly string[],
): FieldDraft {
  const source: FieldSource | null =
    field.type === 'item' || !field.id
      ? null
      : {
          field_id: field.id,
          column: null,
          name: `${className.trim() || 'This class'} → ${field.name.trim()}`,
        }
  return {
    ...field,
    key: nextKey(),
    id: null,
    name: copyName(field.name, taken),
    accepts: [...field.accepts],
    fillEmpty: false,
    follows: source ? (field.follows ?? source) : null,
    copyFrom: source,
    copyValues: source !== null,
  }
}

/** A value field's default, source and copy as the API takes them. */
export function valueFieldPayload(field: FieldDraft) {
  const fallback = field.default.trim()
  return {
    default: fallback || null,
    ...(fallback && field.fillEmpty && field.id ? { fill_empty: true } : {}),
    follows: field.follows
      ? { field_id: field.follows.field_id, column: field.follows.column }
      : null,
    ...(field.copyValues && field.copyFrom
      ? { copy_values_from: { field_id: field.copyFrom.field_id, column: field.copyFrom.column } }
      : {}),
  }
}

export function draftFromClass(cls: ThingClass): ClassDraft {
  return { name: cls.name, description: cls.description ?? '', fields: fieldDrafts(cls.fields) }
}

/** The settings a field keeps for its type: an item has no unit, a text no slot limits. */
function fieldPayload(field: FieldDraft): ClassFieldInput {
  const base = { ...(field.id ? { id: field.id } : {}), name: field.name.trim(), type: field.type }
  if (field.type === 'item') {
    return {
      ...base,
      min: field.min ?? 0,
      max: field.max === null ? null : Math.max(field.max, field.min ?? 0, 1),
      accepts_class_ids: [...field.accepts],
    }
  }
  return {
    ...base,
    required: field.required,
    unit: field.type === 'number' ? field.unit.trim() || null : null,
    ...valueFieldPayload(field),
  }
}

export function classPayload(draft: ClassDraft): ClassInput {
  return {
    name: draft.name.trim(),
    description: draft.description.trim() || null,
    fields: draft.fields.map(fieldPayload),
  }
}

/** What stops the fields from saving, by field key; `taken` names they cannot have. */
export function fieldErrors(
  fields: readonly FieldDraft[],
  taken: readonly string[] = [],
): Record<string, string> {
  const errors: Record<string, string> = {}
  const builtIn = new Set(taken.map((name) => name.toLocaleLowerCase()))
  const seen = new Set<string>()
  for (const field of fields) {
    const name = field.name.trim().toLocaleLowerCase()
    if (!name) errors[field.key] = 'Name the field'
    else if (builtIn.has(name)) errors[field.key] = 'A built-in field has this name'
    else if (seen.has(name)) errors[field.key] = 'Another field has this name'
    seen.add(name)
  }
  return errors
}

/** What stops the draft from saving, by field key (`name` for the class's own name). */
export function classDraftErrors(draft: ClassDraft): Record<string, string> {
  const errors = fieldErrors(draft.fields)
  if (!draft.name.trim()) errors.name = 'Give the class a name'
  const section = reservedSection(draft.name)
  if (section) errors.name = `Reserved for the built-in ${section} section`
  return errors
}

function plural(count: number, one: string, many = `${one}s`): string {
  return `${count} ${count === 1 ? one : many}`
}

/** "1 required slot, unlimited", "optional, up to 2": what a Thing sees of an item field. */
export function slotPreview(min: number, max: number | null): string {
  const need = min > 0 ? plural(min, 'required slot') : 'optional'
  if (max === null) return `${need}, unlimited`
  if (max === min) return min > 0 ? `${need}, no more` : `up to ${max}`
  return `${need}, up to ${max}`
}

/** The line under a class's name: how many fields, how many required slots. */
export function classSummary(cls: Pick<ThingClass, 'fields'>): string {
  const slots = cls.fields.filter((field) => field.type === 'item')
  const required = slots.filter((field) => field.min > 0).length
  const parts = [plural(cls.fields.length, 'field')]
  if (slots.length) parts.push(plural(slots.length, 'slot'))
  if (required) parts.push(`${required} required`)
  return parts.join(' · ')
}

/** "2 of 4", "1 of 1"; with no limit just how many: "3". */
export function slotCount(slot: SlotState): string {
  return slot.max !== null ? `${slot.count} of ${slot.max}` : String(slot.count)
}

/** Item fields of a class block, sorted into what the Thing page draws. */
export function slotGroups(fields: ThingField[]) {
  const shown: (ThingField & { slot: SlotState })[] = []
  const quiet: (ThingField & { slot: SlotState })[] = []
  for (const field of fields) {
    if (field.type !== 'item' || !field.slot) continue
    const withSlot = field as ThingField & { slot: SlotState }
    if (field.slot.count > 0 || field.slot.missing > 0) shown.push(withSlot)
    else quiet.push(withSlot)
  }
  return { shown, quiet }
}

/** A field value as the spec grid shows it: `32 GB`. */
export function valueText(field: Pick<ThingField, 'value' | 'unit'>): string {
  if (field.value === null) return ''
  return field.unit ? `${field.value} ${field.unit}` : field.value
}

type TemplateField = {
  name: string
  type: FieldType
  unit?: string
  required?: boolean
  min?: number
  max?: number | null
  /** The names of the classes the slot is for, matched to those that exist. */
  accepts?: string[]
}

export type ClassTemplate = { name: string; description: string; fields: TemplateField[] }

// What a RAM or a storage slot accepts: the template's own Memory module and
// Drive, and the drive classes people make instead (only those that exist).
const RAM = ['Memory module']
const DRIVES = ['Drive', 'SSD', 'HDD', 'NVMe']

// The example classes: built in, read only, each duplicated into a class of
// the user's own (Classes → Examples → Duplicate); the user edits that freely.
// A new workspace gets seven of them as classes (backend
// app/application/classes/starter.py, a copy): a change to Desktop PC, Laptop,
// Server, Phone, Display, Memory module or Drive goes there too.
export const CLASS_TEMPLATES: ClassTemplate[] = [
  {
    name: 'Server',
    description: 'Rack or tower machines',
    fields: [
      { name: 'Motherboard', type: 'item', min: 1, max: 1 },
      { name: 'CPU', type: 'item', min: 1, max: 2 },
      // One per CPU.
      { name: 'CPU cooler', type: 'item', max: 2 },
      { name: 'RAM', type: 'item', min: 1, accepts: RAM },
      { name: 'PSU', type: 'item', min: 1 },
      { name: 'Storage', type: 'item', min: 1, accepts: DRIVES },
      { name: 'GPU', type: 'item' },
      { name: 'Network cards', type: 'item' },
      { name: 'Fans', type: 'item' },
      { name: 'Case', type: 'item', max: 1 },
      { name: 'Form factor', type: 'text' },
      { name: 'Rack units', type: 'number', unit: 'U' },
      { name: 'Hostname', type: 'text' },
    ],
  },
  {
    name: 'Desktop PC',
    description: 'A computer at a desk',
    fields: [
      { name: 'Motherboard', type: 'item', min: 1, max: 1 },
      { name: 'CPU', type: 'item', min: 1, max: 1 },
      { name: 'CPU cooler', type: 'item', max: 1 },
      { name: 'RAM', type: 'item', min: 1, accepts: RAM },
      { name: 'Storage', type: 'item', min: 1, accepts: DRIVES },
      { name: 'GPU', type: 'item' },
      // A NIC, a capture card, a Wi-Fi card: no limit.
      { name: 'PCIe cards', type: 'item' },
      { name: 'PSU', type: 'item', min: 1, max: 1 },
      { name: 'Case', type: 'item', max: 1 },
      { name: 'Case fans', type: 'item' },
      { name: 'Hostname', type: 'text' },
    ],
  },
  {
    name: 'Laptop',
    description: 'Notebooks and their kit',
    fields: [
      { name: 'RAM', type: 'item', accepts: RAM },
      { name: 'Storage', type: 'item', min: 1, accepts: DRIVES },
      { name: 'Charger', type: 'item', max: 1 },
      { name: 'Screen size', type: 'number', unit: '″' },
      { name: 'Hostname', type: 'text' },
    ],
  },
  {
    name: 'NAS',
    description: 'Network storage boxes',
    fields: [
      { name: 'Drives', type: 'item', min: 1, accepts: DRIVES },
      { name: 'RAM', type: 'item', accepts: RAM },
      { name: 'Network cards', type: 'item' },
      { name: 'Fans', type: 'item' },
      { name: 'PSU', type: 'item', max: 1 },
      { name: 'Bays', type: 'number' },
      { name: 'Hostname', type: 'text' },
    ],
  },
  {
    name: 'Display',
    description: 'Monitors and TVs',
    fields: [
      { name: 'Size', type: 'number', unit: '″', required: true },
      { name: 'Resolution', type: 'text', required: true },
      { name: 'Refresh rate', type: 'number', unit: 'Hz' },
      { name: 'Panel', type: 'text' },
      { name: 'Stand', type: 'item', max: 1 },
    ],
  },
  {
    name: 'Phone',
    description: 'Phones and tablets',
    fields: [
      { name: 'Storage', type: 'number', unit: 'GB', required: true },
      { name: 'IMEI', type: 'text' },
      { name: 'Case', type: 'item', max: 1 },
      { name: 'Screen protector', type: 'item', max: 1 },
      { name: 'Memory card', type: 'item', max: 1 },
      { name: 'Charger', type: 'item', max: 1 },
    ],
  },
  {
    name: 'Camera',
    description: 'Cameras and their kit',
    fields: [
      { name: 'Mount', type: 'text', required: true },
      { name: 'Sensor', type: 'text' },
      { name: 'Lens', type: 'item', min: 1, accepts: ['Lens'] },
      { name: 'Battery', type: 'item', min: 1 },
      { name: 'Memory card', type: 'item' },
      { name: 'Charger', type: 'item', max: 1 },
    ],
  },
  {
    name: 'Memory module',
    description: 'RAM sticks',
    fields: [
      { name: 'Capacity', type: 'number', unit: 'GB', required: true },
      { name: 'Speed', type: 'number', unit: 'MT/s' },
      { name: 'Type', type: 'text' },
    ],
  },
  {
    name: 'Drive',
    description: 'SSDs and hard drives',
    fields: [
      { name: 'Capacity', type: 'number', unit: 'TB', required: true },
      { name: 'Interface', type: 'text' },
      { name: 'Form factor', type: 'text' },
    ],
  },
  {
    name: 'Lens',
    description: 'Camera lenses',
    fields: [
      { name: 'Mount', type: 'text', required: true },
      { name: 'Focal length', type: 'text' },
      { name: 'Aperture', type: 'text' },
    ],
  },
]

/** An example's address: `/classes/examples/desktop_pc`. */
export function exampleSlug(template: Pick<ClassTemplate, 'name'>): string {
  return refName(template.name)
}

/** The example at `slug`, or null. */
export function findExample(slug: string): ClassTemplate | null {
  return CLASS_TEMPLATES.find((item) => exampleSlug(item) === slug) ?? null
}

/** An example as a new class: its accepted classes are the existing ones of
 * that name, and its name, when the workspace has a class of it, a copy's. */
export function draftFromTemplate(
  template: ClassTemplate,
  existing: readonly Pick<ThingClass, 'id' | 'name'>[],
): ClassDraft {
  const byName = new Map(existing.map((cls) => [cls.name.toLocaleLowerCase(), cls.id]))
  const taken = existing.map((cls) => cls.name)
  const free = !taken.some(
    (name) => name.trim().toLocaleLowerCase() === template.name.toLocaleLowerCase(),
  )
  return {
    name: free ? template.name : copyName(template.name, taken),
    description: template.description,
    fields: template.fields.map((field) => ({
      ...emptyField(field.type),
      name: field.name,
      unit: field.unit ?? '',
      required: field.required ?? false,
      min: field.min ?? 0,
      max: field.max ?? null,
      accepts: [
        ...new Set(
          (field.accepts ?? []).flatMap((name) => byName.get(name.toLocaleLowerCase()) ?? []),
        ),
      ],
    })),
  }
}

/** "SSD", "SSD or HDD", "SSD, HDD or NVMe": names as a choice (or, with `and`, a group). */
export function orList(names: readonly string[], word: 'or' | 'and' = 'or'): string {
  if (names.length < 2) return names[0] ?? ''
  return `${names.slice(0, -1).join(', ')} ${word} ${names.at(-1)}`
}

/** "Memory modules", "Lenses": a class name for a group of things. */
export function pluralName(name: string): string {
  if (/(s|x|ch|sh)$/i.test(name)) return `${name}es`
  return `${name}s`
}

/** A search's words, lower case and without accents: what `matchesWords` looks for. */
export function searchWords(query: string): string[] {
  return foldText(query).split(/\s+/).filter(Boolean)
}

function foldText(text: string): string {
  return text.normalize('NFD').replace(/\p{M}/gu, '').toLocaleLowerCase()
}

/** Whether every word is somewhere in `texts` (any case, accents ignored); no words match all. */
export function matchesWords(words: readonly string[], texts: readonly string[]): boolean {
  if (!words.length) return true
  const haystack = foldText(texts.join('\n'))
  return words.every((word) => haystack.includes(word))
}
