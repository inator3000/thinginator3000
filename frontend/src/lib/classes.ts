import type {
  ClassFieldInput,
  ClassInput,
  FieldType,
  SlotState,
  ThingClass,
  ThingField,
} from '../api/contracts'
import { BUILTIN_SPEC } from './builtinFields'
import { reservedSection } from './thingQuery'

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
  date: 'Date',
  choice: 'Choice',
  boolean: 'Yes/No',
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
   * one empty: a duplicate's original, or the source picked in Copy or follow. */
  copyFrom: FieldSource | null
  /** Whether the save copies `copyFrom`'s values in (a duplicate's, or Copy
   * or follow's "Copy values now"). */
  copyValues: boolean
}

/** What a field's ⋮ does; `source` opens Copy or follow. */
export type FieldMenuKey = 'up' | 'down' | 'duplicate' | 'delete' | 'source'

/** A field (or a built-in field, by `column`) another one follows; `name` as
 * "Box → Height". */
export type FieldSource = { field_id: string | null; column: string | null; name: string }

/** Whether two sources are the same field (or built-in field). */
export function sameSource(a: FieldSource | null, b: FieldSource | null): boolean {
  return !!a && !!b && a.field_id === b.field_id && a.column === b.column
}

/** A field another may copy values from or follow, as Copy or follow offers it. */
export type SourceChoice = {
  /** The picker's value: `field:<id>` or `column:<column>`. */
  value: string
  source: FieldSource
  /** Its class, or its built-in block ("Purchase & warranty"): its heading in the picker. */
  group: string
  /** Of another class: only the Things that have that class have a value there. */
  otherClass: boolean
  /** It follows nothing itself: a field may follow it (no chains). */
  followable: boolean
}

/** A saved field (of the class or another) as a source of `className`'s. */
export function fieldChoice(
  field: { id: string; name: string; follows?: unknown },
  className: string,
  otherClass: boolean,
): SourceChoice {
  const group = className.trim() || 'This class'
  return {
    value: `field:${field.id}`,
    source: {
      field_id: field.id,
      column: null,
      name: `${group} → ${field.name.trim() || 'Unnamed field'}`,
    },
    group,
    otherClass,
    followable: !field.follows,
  }
}

// The type a built-in field's values take in a field that copies or follows
// it; a date is no source (`follow.COLUMN_FIELD_TYPES` on the server).
const COLUMN_FIELD_TYPES: Record<string, FieldType> = {
  text: 'text',
  url: 'url',
  number: 'number',
  money: 'number',
}

/** A built-in class's custom fields as saved, by its block's key: sources too. */
export type BlockFields = {
  key: string
  fields: readonly {
    id: string
    name: string
    type: FieldType
    follows?: { field_id: string | null } | null
  }[]
}

/** The built-in classes' fields a field of `type` may copy values from or
 * follow, each block under its name: its own fields (named as the server
 * names them, "Purchase & warranty → Price"), then its custom ones (`custom`,
 * by block key; a block's own editor leaves its own out: they are its class's). */
export function builtinChoices(
  type: FieldType,
  custom: readonly BlockFields[] = [],
  ownId: string | null = null,
): SourceChoice[] {
  return BUILTIN_SPEC.flatMap((block) => [
    ...block.fields
      .filter((field) => COLUMN_FIELD_TYPES[field.type] === type)
      .map((field) => ({
        value: `column:${field.column}`,
        source: { field_id: null, column: field.column, name: `${block.name} → ${field.name}` },
        group: block.name,
        otherClass: false,
        followable: true,
      })),
    ...(custom.find((item) => item.key === block.key)?.fields ?? [])
      .filter((field) => field.type === type && field.id !== ownId)
      .map((field) => fieldChoice(field, block.name, true)),
  ])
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

/** A slot's Max as the save keeps it: never under its Required count, at
 * least 1; no Max (`null`) is no limit. The editor's caption says the same. */
export function slotMax(min: number | null, max: number | null): number | null {
  return max == null ? null : Math.max(max, min ?? 0, 1)
}

/** The settings a field keeps for its type: an item has no unit, a text no slot limits. */
function fieldPayload(field: FieldDraft): ClassFieldInput {
  const base = { ...(field.id ? { id: field.id } : {}), name: field.name.trim(), type: field.type }
  if (field.type === 'item') {
    return {
      ...base,
      min: field.min ?? 0,
      max: slotMax(field.min, field.max),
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
