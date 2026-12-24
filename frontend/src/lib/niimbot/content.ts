import { isBlank } from '../blankLabels'
import type { CustomLabel } from '../customLabels'
import { formatDate } from '../things'
import type { LabelContent } from './label'

// What a Thing's label is filled with: its link for the QR code, and the
// values its template's text names ({code}, {name}, {place}, {path},
// {class}, {bought}, {field:Field name}), each empty where the Thing has none.

/** A Thing as the label pages and the Thing page hold it: a list's row has no class fields. */
export interface LabelThing {
  id: string
  name: string
  asset_label?: string | null
  path?: readonly { name: string }[]
  classes?: readonly { name: string }[]
  purchased_at?: string | null
  /** A custom label: its own text, in place of a Thing and a template (lib/customLabels). */
  custom?: CustomLabel
  applied_classes?: readonly { fields: readonly { name: string; value: string | null }[] }[]
  builtin_fields?: {
    details: readonly { name: string; value: string | null }[]
    purchase: readonly { name: string; value: string | null }[]
  }
}

/** Its class fields by name, or null where the Thing came without them (a list's row). */
export function fieldValuesOf(thing: LabelThing): Record<string, string> | null {
  if (!thing.applied_classes) return null
  const values: Record<string, string> = {}
  const fields = [
    ...thing.applied_classes.flatMap((one) => one.fields),
    ...(thing.builtin_fields?.details ?? []),
    ...(thing.builtin_fields?.purchase ?? []),
  ]
  // The first class's value where two classes have a field of one name.
  for (const field of fields) {
    const key = field.name.trim().toLowerCase()
    if (field.value && !(key in values)) values[key] = field.value
  }
  return values
}

export function labelContent(
  thing: LabelThing,
  url: string,
  fields: Record<string, string> | null = fieldValuesOf(thing),
): LabelContent {
  return {
    url,
    code: thing.asset_label ?? null,
    name: thing.name,
    place: thing.path?.at(-1)?.name ?? '',
    path: (thing.path ?? []).map((step) => step.name).join(' › '),
    class: (thing.classes ?? []).map((one) => one.name).join(', '),
    bought: formatDate(thing.purchased_at),
    fields: fields ?? {},
    // A blank label's name prints as a line to write it on.
    writeIn: isBlank(thing.id),
  }
}

/**
 * The class fields of each Thing, those that came without them read whole
 * (`read`, a few at a time), for a template that names fields.
 */
export async function readFieldValues(
  things: readonly LabelThing[],
  read: (id: string) => Promise<LabelThing>,
): Promise<Map<string, Record<string, string>>> {
  const found = new Map<string, Record<string, string>>()
  const missing: string[] = []
  for (const thing of things) {
    const values = fieldValuesOf(thing)
    if (values) found.set(thing.id, values)
    else missing.push(thing.id)
  }
  for (let at = 0; at < missing.length; at += 6) {
    const batch = await Promise.all(missing.slice(at, at + 6).map((id) => read(id)))
    for (const thing of batch) found.set(thing.id, fieldValuesOf(thing) ?? {})
  }
  return found
}

/**
 * How a print that did not finish ended: what stopped it, and the labels
 * that did not print (all of a label's copies came out, or it counts as not
 * printed: printing it again is the safe side).
 */
export interface UnfinishedPrint {
  reason: string
  printed: number
  total: number
  missing: readonly LabelThing[]
}

/**
 * The labels a print comes out as, for a template that holds `repeat`
 * Things a label: each Thing `copies` times in a slot of its own, in order,
 * `repeat` slots a label, the last label's slots past the end blank (null).
 * A custom label is a whole label, its own copies each: the Things before it
 * end their label there (its spare slots blank), those after it start one.
 */
export function slotsOnLabels<T extends Pick<LabelThing, 'custom'>>(
  items: readonly T[],
  copies: number,
  repeat: number,
): (T | null)[][] {
  const each = Math.max(1, copies)
  const labels: (T | null)[][] = []
  let open: T[] = []
  const close = () => {
    if (open.length) labels.push(Array.from({ length: repeat }, (_, slot) => open[slot] ?? null))
    open = []
  }
  for (const item of items) {
    if (item.custom) {
      close()
      for (let copy = 0; copy < each * item.custom.copies; copy++) labels.push([item])
      continue
    }
    for (let copy = 0; copy < each; copy++) {
      open.push(item)
      if (open.length === repeat) close()
    }
  }
  close()
  return labels
}

/**
 * How many of `items`, in order, are printed whole once the first `out` of
 * their `labels` came out: one counts once its last copy is out, else it is
 * not printed (printing it again is the safe side).
 */
export function thingsPrinted<T>(
  items: readonly T[],
  labels: readonly (readonly (T | null)[])[],
  out: number,
): number {
  const missing = new Set(labels.slice(out).flat())
  const first = items.findIndex((one) => missing.has(one))
  return first < 0 ? items.length : first
}
