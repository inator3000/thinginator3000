// The Thing form's blocks beyond the draft: the classes it shows, what Save
// sends of their values and of the built-in classes' custom fields, and what
// taking a block off clears. Pure, so each rule is tested on plain values.
import type {
  AppliedClass,
  BuiltinBlock,
  FieldValueInput,
  Thing,
  ThingClass,
} from '../api/contracts'
import { clearedValues } from './builtin'
import { orList } from './classes'
import { draftErrors, type ThingDraft } from './thingForm'

/** A field the form fills (not a slot): a class's or a built-in class's custom one. */
export type BlockField = {
  id: string
  name: string
  type: string
  unit?: string | null
  required: boolean
  /** The source it follows (a field, or a built-in `column`), named as the class editor names it. */
  follows?: { name: string; field_id?: string | null; column?: string | null } | null
  /** It follows, but was changed by hand on this thing: it no longer does there. */
  unfollowed?: boolean
  /** A choice field's options, in order. */
  options?: readonly string[]
}

/** What the form says under a field that follows another: that changing it
 * here stops following, or that it was changed by hand and no longer follows. */
export function followNote(field: Pick<BlockField, 'follows' | 'unfollowed'>): string {
  if (!field.follows) return ''
  const name = field.follows.name
  return field.unfollowed
    ? `Changed by hand: no longer follows ${name}.`
    : `Follows ${name}. Changing it here stops following on this thing.`
}

export type FormClass = {
  id: string
  name: string
  /** Its fields with a value (all but slots), filled in the form. */
  fields: BlockField[]
  /** Its item fields: slots, filled on the Thing's page. */
  slots: string[]
  /** The values it holds now; for a class this form adds, its fields' defaults. */
  stored: Record<string, string>
  /** Things in its slots, which leave them when it goes. */
  inSlots: number
  applied: boolean
}

/** One block per class: those the Thing carries, in their order, then those
 * picked in the form (`picked`, looked up in `catalog`). A picked class that
 * extends others starts with their fields, root first, as the server shows
 * the Thing's block once saved; one already shown (carried, or brought by a
 * block before) is not shown twice, and a picked class that another class
 * here extends gets no block of its own (the server shows it under that one). */
export function formClasses(
  applied: readonly AppliedClass[],
  picked: readonly string[],
  catalog: readonly ThingClass[],
): FormClass[] {
  const carried: FormClass[] = applied.map((block) => ({
    id: block.id,
    name: block.name,
    fields: block.fields.filter((field) => field.type !== 'item'),
    slots: block.fields.filter((field) => field.type === 'item').map((field) => field.name),
    stored: Object.fromEntries(
      block.fields.filter((field) => field.value !== null).map((field) => [field.id, field.value!]),
    ),
    inSlots: block.fields.reduce((sum, field) => sum + (field.slot?.count ?? 0), 0),
    applied: true,
  }))
  const shown = new Set(carried.map((block) => block.id))
  for (const block of applied)
    for (const field of block.fields) if (field.from_class) shown.add(field.from_class.id)
  const adding = picked
    .filter((id) => !carried.some((block) => block.id === id))
    .flatMap((id) => catalog.filter((item) => item.id === id))
  // What a picked class extends shows under it, not on its own.
  const folded = new Set(adding.flatMap((cls) => ancestors(cls, catalog)))
  const added = adding
    .filter((found) => !shown.has(found.id) && !folded.has(found.id))
    .map((found) => {
      const id = found.id
      const inherited = (found.inherited_fields ?? []).filter(
        (field) => !shown.has(field.from_class.id),
      )
      for (const field of inherited) shown.add(field.from_class.id)
      shown.add(id)
      const all = [...inherited, ...found.fields]
      return {
        id,
        name: found.name,
        fields: all.filter((field) => field.type !== 'item'),
        slots: all.filter((field) => field.type === 'item').map((field) => field.name),
        // What the server writes as it applies the class: the defaults,
        // the classes it extends included.
        stored: classDefaults({ fields: all }),
        inSlots: 0,
        applied: false,
      }
    })
  return [...carried, ...added]
}

/** The ids of the classes `cls` extends, nearest first (a class extends at most one). */
function ancestors(cls: ThingClass, catalog: readonly ThingClass[]): string[] {
  const out: string[] = []
  let parent = cls.parent
  while (parent && !out.includes(parent.id) && parent.id !== cls.id) {
    out.push(parent.id)
    const id: string = parent.id
    parent = catalog.find((item) => item.id === id)?.parent ?? null
  }
  return out
}

/** The values a class's fields start with once it is applied: their defaults. */
export function classDefaults(cls: {
  fields: readonly Pick<ThingClass['fields'][number], 'id' | 'type' | 'default'>[]
}): Record<string, string> {
  return Object.fromEntries(
    cls.fields
      .filter((field) => field.type !== 'item' && field.default)
      .map((field) => [field.id, field.default as string]),
  )
}

/** What a class's fields start with as the server applies it (`follow.fill_applied`):
 * a field that follows another takes the source's value (`source`, as it stands
 * before the save), else its default; any other field its default. */
export function appliedStart(
  fields: readonly BlockField[],
  defaults: Record<string, string>,
  source: (follows: NonNullable<BlockField['follows']>) => string,
): Record<string, string> {
  const start = { ...defaults }
  for (const field of fields) {
    const value = field.follows ? source(field.follows) : ''
    if (value) start[field.id] = value
  }
  return start
}

/** How many of these fields hold a value. */
export function filledCount(fields: readonly BlockField[], values: Record<string, string>): number {
  return fields.filter((field) => values[field.id]?.trim()).length
}

/** What taking a class block off clears, as its folded block says it. */
export function classCleared(block: FormClass, values: Record<string, string>): string {
  const parts = [clearedValues(filledCount(block.fields, values))]
  if (block.inSlots)
    parts.push(
      `${block.inSlots} ${block.inSlots === 1 ? 'thing leaves' : 'things leave'} its slots`,
    )
  return parts.filter(Boolean).join(' · ')
}

/** Only the classes taken off or added: one applied elsewhere meanwhile stays. */
export function classChanges(applied: readonly string[], kept: readonly string[]) {
  const remove = applied.filter((id) => !kept.includes(id))
  const add = kept.filter((id) => !applied.includes(id))
  return {
    ...(remove.length ? { remove_class_ids: remove } : {}),
    ...(add.length ? { add_class_ids: add } : {}),
  }
}

/** The values Save sends of these field groups: those changed from what each
 * group holds now, an emptied one as null. */
export function changedValues(
  values: Record<string, string>,
  groups: readonly { fields: readonly BlockField[]; stored: Record<string, string> }[],
): FieldValueInput[] {
  return groups.flatMap(({ fields, stored }) =>
    fields
      .filter((field) => (values[field.id] ?? '').trim() !== (stored[field.id] ?? ''))
      .map((field) => ({ field_id: field.id, value: values[field.id]?.trim() || null })),
  )
}

/** The problems of what Save sends: a folded block's fields are cleared, not checked. */
export function formErrors(
  draft: ThingDraft,
  removed: Record<BuiltinBlock, boolean>,
): ReturnType<typeof draftErrors> {
  const found = draftErrors(draft)
  if (removed.details) delete found.quantity
  if (removed.purchase) {
    delete found.price
    delete found.currency
    delete found.link
  }
  return found
}

/** The values a Thing's built-in classes' custom fields hold now. */
export function storedBuiltinValues(thing: Thing | null): Record<string, string> {
  return Object.fromEntries(
    [...(thing?.builtin_fields.details ?? []), ...(thing?.builtin_fields.purchase ?? [])]
      .filter((field) => field.value !== null)
      .map((field) => [field.id, field.value as string]),
  )
}

/** The form's field values as it opens: the built-in custom fields', then every class field's. */
export function openingValues(thing: Thing | null): Record<string, string> {
  return Object.fromEntries([
    ...Object.entries(storedBuiltinValues(thing)),
    ...(thing?.applied_classes ?? []).flatMap((block) =>
      block.fields
        .filter((field) => field.type !== 'item')
        .map((field) => [field.id, field.value ?? '']),
    ),
  ])
}

/** Field values as Save sees them: a field typed into and emptied again is no change. */
export function savedValues(values: Record<string, string>): Record<string, string> {
  return Object.fromEntries(
    Object.entries(values)
      .map(([id, value]) => [id, value.trim()])
      .filter(([, value]) => value),
  )
}

/** A field's name as its label shows it, with its unit: "Capacity (GB)". */
export function fieldLabel(field: BlockField): string {
  return field.unit ? `${field.name} (${field.unit})` : field.name
}

// What the server reads as a number (a decimal, with a point or a comma,
// digits grouped by _, an exponent); its own bounds it checks itself.
const NUMBER = /^[+-]?(?:\d[\d_]*(?:[.,][\d_]*)?|[.,]\d[\d_]*)(?:e[+-]?\d+)?$/i

/** The number fields among `fields` whose text is no number, by id: "Capacity (GB) must be a number". */
export function numberErrors(
  fields: readonly BlockField[],
  values: Record<string, string | undefined>,
): Record<string, string> {
  return Object.fromEntries(
    fields
      .filter((field) => field.type === 'number')
      .filter((field) => {
        const text = values[field.id]?.trim() ?? ''
        return text !== '' && !NUMBER.test(text)
      })
      .map((field) => [field.id, `${fieldLabel(field)} must be a number`]),
  )
}

/** The field a Save the server refused names (`params.field_id` of a
 * number's, a link's, a date's, a choice's or a yes/no's 422), with the
 * words for it there, or null. */
export function refusedField(
  fields: readonly BlockField[],
  detail: unknown,
): { id: string; message: string } | null {
  const { code, params } = (detail ?? {}) as {
    code?: unknown
    params?: { field_id?: unknown; decimals?: unknown }
  }
  const field = fields.find((item) => item.id === params?.field_id)
  if (!field) return null
  if (code === 'thing.invalid_number' && typeof params?.decimals === 'number')
    return {
      id: field.id,
      message: `${fieldLabel(field)} keeps at most ${params.decimals} decimals`,
    }
  if (code === 'thing.invalid_number')
    return { id: field.id, message: `${fieldLabel(field)} must be a number` }
  if (code === 'thing.invalid_url') {
    return {
      id: field.id,
      message: `${fieldLabel(field)} must be an address starting with http:// or https://`,
    }
  }
  if (code === 'thing.invalid_field_value') {
    const what =
      field.type === 'date'
        ? 'a date'
        : field.type === 'boolean'
          ? 'Yes or No'
          : `one of ${orList(field.options ?? [])}`
    return { id: field.id, message: `${fieldLabel(field)} must be ${what}` }
  }
  return null
}
