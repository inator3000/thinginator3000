import type {
  ClassFieldInput,
  ClassInput,
  FieldType,
  SlotState,
  ThingClass,
  ThingField,
} from '../api/contracts'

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
  accepts: string | null
}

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
    accepts: null,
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
    accepts: field.accepts_class?.id ?? null,
  }))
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
      accepts_class_id: field.accepts,
    }
  }
  return {
    ...base,
    required: field.required,
    unit: field.type === 'number' ? field.unit.trim() || null : null,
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
  /** The name of the class the slot is for, matched to one that exists. */
  accepts?: string
}

export type ClassTemplate = { name: string; description: string; fields: TemplateField[] }

// Starting points offered when a class is created; the user edits them freely.
export const CLASS_TEMPLATES: ClassTemplate[] = [
  {
    name: 'Server',
    description: 'Rack or tower machines',
    fields: [
      { name: 'Motherboard', type: 'item', min: 1, max: 1 },
      { name: 'CPU', type: 'item', min: 1, max: 2 },
      { name: 'RAM', type: 'item', min: 1, accepts: 'Memory module' },
      { name: 'PSU', type: 'item', min: 1 },
      { name: 'Storage', type: 'item', min: 1, accepts: 'Drive' },
      { name: 'GPU', type: 'item' },
      { name: 'Network cards', type: 'item' },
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
      { name: 'RAM', type: 'item', min: 1, accepts: 'Memory module' },
      { name: 'Storage', type: 'item', min: 1, accepts: 'Drive' },
      { name: 'GPU', type: 'item' },
      { name: 'PSU', type: 'item', min: 1, max: 1 },
      { name: 'Case', type: 'item', max: 1 },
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
    ],
  },
  {
    name: 'Camera',
    description: 'Cameras and their kit',
    fields: [
      { name: 'Mount', type: 'text', required: true },
      { name: 'Sensor', type: 'text' },
      { name: 'Lens', type: 'item', min: 1, accepts: 'Lens' },
      { name: 'Battery', type: 'item', min: 1 },
      { name: 'Memory card', type: 'item' },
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

/** A template as a new class: its accepted classes are the existing ones of that name. */
export function draftFromTemplate(
  template: ClassTemplate,
  existing: readonly Pick<ThingClass, 'id' | 'name'>[],
): ClassDraft {
  const byName = new Map(existing.map((cls) => [cls.name.toLocaleLowerCase(), cls.id]))
  return {
    name: template.name,
    description: template.description,
    fields: template.fields.map((field) => ({
      ...emptyField(field.type),
      name: field.name,
      unit: field.unit ?? '',
      required: field.required ?? false,
      min: field.min ?? 0,
      max: field.max ?? null,
      accepts: field.accepts ? (byName.get(field.accepts.toLocaleLowerCase()) ?? null) : null,
    })),
  }
}

/** "Memory modules", "Lenses": a class name for a group of things. */
export function pluralName(name: string): string {
  if (/(s|x|ch|sh)$/i.test(name)) return `${name}es`
  return `${name}s`
}
