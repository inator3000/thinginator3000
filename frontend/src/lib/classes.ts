import type {
  ClassFieldInput,
  ClassInput,
  FieldType,
  SlotState,
  Thing,
  ThingClass,
  ThingField,
} from '../api/contracts'
import { BUILTIN_SPEC } from './builtinFields'
import { fieldValueText } from './fieldValues'
import { reservedSection } from './thingQuery'
import { renderName, unknownTokens } from './nameTemplates'

/** What a class page asks before its unsaved changes are left behind. */
export const LEAVE_PROMPT = {
  title: 'Leave without saving?',
  content: 'The changes to this class are not saved yet.',
  confirmLabel: 'Leave',
  cancelLabel: 'Keep editing',
}

/** Every type a class field may have, in the order the editor offers them. */
export const FIELD_TYPES: readonly FieldType[] = [
  'text',
  'number',
  'url',
  'date',
  'choice',
  'boolean',
  'item',
]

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
  /** A choice field's options, in order. */
  options: OptionDraft[]
}

/** One option of a choice field as the editor holds it; `was` is its saved
 * name (null for one added here): a changed name is a rename, and the Things
 * holding the old one get the new. */
export type OptionDraft = { key: string; text: string; was: string | null }

/** The most options a choice field takes, and the longest one (the server's bounds). */
export const OPTIONS_MAX = 100
export const OPTION_LENGTH = 64

/** The types a default typed for another type is no value of (nor theirs of
 * another type): a type change to or from one clears the field's default. */
export const CONVERTING_TYPES: readonly FieldType[] = ['date', 'choice', 'boolean']

/** The types a field of `type` may take while things have values in it: any
 * but a slot (a slot stays one). The server reads the values as the new type
 * and asks, with how many, to archive those that do not fit. */
export function typesInUse(type: FieldType, offered: readonly FieldType[]): FieldType[] {
  if (type === 'item') return ['item']
  return offered.filter((other) => other !== 'item')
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
// it (`follow.COLUMN_FIELD_TYPES` on the server): Bought on is a date field's.
const COLUMN_FIELD_TYPES: Record<string, FieldType> = {
  text: 'text',
  url: 'url',
  number: 'number',
  money: 'number',
  date: 'date',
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
  /** How it names its things nobody named; empty: the default (`{class} {maker} {model}`). */
  name_template: string
  fields: FieldDraft[]
  /** The class it extends (its things get that one's fields too); `null`: none. */
  parent_id?: string | null
  /** Its things are counted: − and + beside their quantity on their page and in lists. */
  counted?: boolean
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
    options: [],
  }
}

/** A new option of a choice field. */
export function emptyOption(text = ''): OptionDraft {
  return { key: nextKey(), text, was: null }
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
    options: (field.options ?? []).map((text) => ({ key: nextKey(), text, was: text })),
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
    // A new field: its options are its own, none renamed.
    options: field.options.map((option) => emptyOption(option.text)),
    fillEmpty: false,
    // A choice copies another's values but follows none (two lists may part).
    follows: source && field.type !== 'choice' ? (field.follows ?? source) : null,
    copyFrom: source,
    copyValues: source !== null,
  }
}

/** A choice field's options and renames as the API takes them (nothing for another type). */
function optionsPayload(field: FieldDraft) {
  if (field.type !== 'choice') return {}
  const options = field.options.map((option) => option.text.trim()).filter(Boolean)
  const renames = Object.fromEntries(
    field.options
      .filter(
        (option) => option.was !== null && option.text.trim() && option.was !== option.text.trim(),
      )
      .map((option) => [option.was as string, option.text.trim()]),
  )
  return {
    options,
    ...(field.id && Object.keys(renames).length ? { option_renames: renames } : {}),
  }
}

/** A value field's default, source, copy and options as the API takes them. */
export function valueFieldPayload(field: FieldDraft) {
  const fallback = field.default.trim()
  return {
    ...optionsPayload(field),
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
  return {
    name: cls.name,
    description: cls.description ?? '',
    name_template: cls.name_template ?? '',
    fields: fieldDrafts(cls.fields),
    parent_id: cls.parent?.id ?? null,
    counted: cls.counted,
  }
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
    name_template: draft.name_template?.trim() || null,
    fields: draft.fields.map(fieldPayload),
    ...(draft.parent_id !== undefined ? { parent_id: draft.parent_id } : {}),
    ...(draft.counted !== undefined ? { counted: draft.counted } : {}),
  }
}

type Lineage = Pick<ThingClass, 'id' | 'parent'>

/** The classes that extend `id`, at any depth. */
export function descendantIds(classes: readonly Lineage[], id: string): Set<string> {
  const out = new Set<string>()
  let grew = true
  while (grew) {
    grew = false
    for (const cls of classes) {
      const parent = cls.parent?.id
      if (parent && (parent === id || out.has(parent)) && cls.id !== id && !out.has(cls.id)) {
        out.add(cls.id)
        grew = true
      }
    }
  }
  return out
}

/** The classes as a tree: each one followed by those that extend it, in the
 * order given, with how deep it sits (0: it extends none of these). */
export function classTree<T extends Lineage>(classes: readonly T[]): { cls: T; depth: number }[] {
  const ids = new Set(classes.map((cls) => cls.id))
  const below = new Map<string | null, T[]>()
  for (const cls of classes) {
    const parent = cls.parent && ids.has(cls.parent.id) ? cls.parent.id : null
    below.set(parent, [...(below.get(parent) ?? []), cls])
  }
  const out: { cls: T; depth: number }[] = []
  const seen = new Set<string>()
  const walk = (parent: string | null, depth: number) => {
    for (const cls of below.get(parent) ?? []) {
      if (seen.has(cls.id)) continue
      seen.add(cls.id)
      out.push({ cls, depth })
      walk(cls.id, depth + 1)
    }
  }
  walk(null, 0)
  return out
}

/** The fields a class has from `parentId` and the classes that one extends,
 * root first, as the server gives them to a class extending it. */
export function inheritedFrom(
  classes: readonly ThingClass[],
  parentId: string | null | undefined,
): ThingClass['inherited_fields'] {
  const parent = parentId ? classes.find((cls) => cls.id === parentId) : undefined
  if (!parent) return []
  const ref = { id: parent.id, name: parent.name }
  return [
    ...(parent.inherited_fields ?? []),
    ...parent.fields.map((field) => ({ ...field, from_class: ref })),
  ]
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
    else if (field.type === 'choice') {
      const problem = optionsError(field.options)
      if (problem) errors[field.key] = problem
    }
    seen.add(name)
  }
  return errors
}

/** What stops a choice field's options from saving, or ''. */
function optionsError(options: readonly OptionDraft[]): string {
  const texts = options.map((option) => option.text.trim()).filter(Boolean)
  if (!texts.length) return 'Add at least one option'
  if (texts.length > OPTIONS_MAX) return `A choice takes at most ${OPTIONS_MAX} options`
  const seen = new Set<string>()
  for (const text of texts) {
    const key = text.toLocaleLowerCase()
    if (seen.has(key)) return `${text} is in the list twice`
    seen.add(key)
  }
  return ''
}

/** What stops the draft from saving, by field key (`name` for the class's own name).
 * `inherited`: the fields it gets from the class it extends, which its template may name. */
export function classDraftErrors(
  draft: ClassDraft,
  inherited: readonly FieldDraft[] = [],
): Record<string, string> {
  const errors = fieldErrors(draft.fields)
  if (!draft.name.trim()) errors.name = 'Give the class a name'
  const section = reservedSection(draft.name)
  if (section) errors.name = `Reserved for the built-in ${section} section`
  const template = templateError({ ...draft, fields: [...inherited, ...draft.fields] })
  if (template) errors.name_template = template
  return errors
}

/** What a refused Save says where the user is: how many things stop it, and the
 * first of them as the page shows it, so a Save that does nothing never happens. */
export function refusalText(
  errors: Readonly<Record<string, string>>,
  fields: readonly Pick<FieldDraft, 'key' | 'name'>[],
): string {
  const places: [string, string][] = [
    ['name', 'Name'],
    ['name_template', 'Name template'],
    // A field by its name, or by where it is, as its name input is labelled.
    ...fields.map((field, index): [string, string] => [
      field.key,
      `Field ${field.name.trim() || index + 1}`,
    ]),
  ]
  const found = places.filter(([key]) => errors[key])
  const count = Object.keys(errors).length
  const [key, where] = found[0] ?? [Object.keys(errors)[0] ?? '', 'This form']
  const head = count > 1 ? `Not saved: ${count} things to fix.` : 'Not saved.'
  return `${head} ${where}: ${errors[key] ?? 'something needs fixing'}`
}

/** What is wrong with the draft's name template: the tokens that name nothing it has. */
export function templateError(draft: Pick<ClassDraft, 'name_template' | 'fields'>): string {
  const unknown = unknownTokens(
    draft.name_template ?? '',
    draft.fields.map((field) => ({ name: field.name.trim(), type: field.type })),
  )
  if (!unknown.length) return ''
  const named = unknown.map((token) => `{${token}}`).join(', ')
  return unknown.length === 1
    ? `${named} is not a field of this class`
    : `${named} are not fields of this class`
}

// What the preview fills a template with when the class has no thing yet.
const SAMPLE_COLUMNS = { manufacturer: 'Acme', model: 'X100', serial_number: 'SN123' }
const SAMPLE_VALUES: Record<string, (field: FieldDraft) => string> = {
  number: () => '2',
  boolean: () => 'true',
  date: () => '2026-01-31',
  // A value it can take: its first option.
  choice: (field) => field.options.map((option) => option.text.trim()).find(Boolean) ?? field.name,
}

/** The name the draft's template gives `thing` (one of the class's, as saved), or sample values.
 * The draft's fields may come from the classes it extends: each keeps its values in that
 * class's own block on the thing, so the values are read from every block it has. */
export function templatePreview(
  draft: Pick<ClassDraft, 'name' | 'name_template' | 'fields'>,
  thing: Thing | null,
): { label: string; name: string } {
  const fields = draft.fields.map((field) => ({
    name: field.name.trim(),
    type: field.type,
    unit: field.type === 'number' ? field.unit.trim() || null : null,
  }))
  const className = draft.name.trim() || 'New class'
  if (thing) {
    const stored = new Map(
      thing.applied_classes.flatMap((block) =>
        block.fields.map((field) => [field.id, field.value] as const),
      ),
    )
    const values = Object.fromEntries(
      draft.fields.map((field) => [field.name.trim(), field.id ? stored.get(field.id) : null]),
    )
    return {
      label: `Example, ${thing.name}:`,
      name: renderName(draft.name_template, className, thing, fields, values),
    }
  }
  const values = Object.fromEntries(
    draft.fields.map((field) => [
      field.name.trim(),
      (SAMPLE_VALUES[field.type] ?? ((own) => own.name.trim()))(field),
    ]),
  )
  return {
    label: 'Example:',
    name: renderName(draft.name_template, className, SAMPLE_COLUMNS, fields, values),
  }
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

/** A field value as the spec grid shows it: `32 GB`, `3 Feb 2026`, `Yes`. */
export function valueText(field: Pick<ThingField, 'value' | 'unit' | 'type'>): string {
  return fieldValueText(field.type, field.value, field.unit)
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
