import type { ImportAddition, ImportChoice, ThingImport } from '../api/contracts'

/** `9 places, 258 things` — the non-zero parts only, `nothing` when all are zero. */
export function countsText(counts: object, keys: string[]): string {
  const values = counts as Partial<Record<string, unknown>>
  const labels: Record<string, [string, string]> = {
    places: ['place', 'places'],
    things: ['thing', 'things'],
    photos: ['photo', 'photos'],
    documents: ['document', 'documents'],
    tags: ['tag', 'tags'],
    maintenance: ['maintenance entry', 'maintenance entries'],
    history: ['history entry', 'history entries'],
  }
  const parts = keys
    .map((key) => [key, typeof values[key] === 'number' ? (values[key] as number) : 0] as const)
    .filter(([, count]) => count > 0)
    .map(([key, count]) => `${count} ${labels[key][count === 1 ? 0 : 1]}`)
  return parts.length ? parts.join(', ') : 'nothing'
}

/** The file name a `Content-Disposition` header gives; its UTF-8 form first. */
export function attachmentName(header: string | null, fallback: string): string {
  const encoded = header?.match(/filename\*=UTF-8''([^;]+)/i)?.[1]
  if (encoded) {
    try {
      return decodeURIComponent(encoded)
    } catch {
      // A broken escape: the plain form below, or the fallback.
    }
  }
  return header?.match(/filename="([^"]+)"/i)?.[1] ?? fallback
}

export const COUNT_KEYS = [
  'places',
  'things',
  'photos',
  'documents',
  'tags',
  'maintenance',
  'history',
]

/** Whole percent of the Things handled; 0 before the total is known. */
export function progressPercent(job: Pick<ThingImport, 'done' | 'total'>): number {
  if (!job.total) return 0
  return Math.min(100, Math.floor((job.done / job.total) * 100))
}

/** Whether the worker still has it: the UI polls while this holds. */
export function isRunning(job: Pick<ThingImport, 'status'> | null | undefined): boolean {
  return job?.status === 'queued' || job?.status === 'running'
}

/** A warning as one line, with how many things it concerns when that is more than one. */
export function warningText(warning: { message: string; count: number }): string {
  return warning.count > 1 ? `${warning.message} (${warning.count})` : warning.message
}

/** `1 file`, `3 files`; `many` defaults to `one` + s. */
export function plural(count: number, one: string, many = `${one}s`): string {
  return `${count} ${count === 1 ? one : many}`
}

/** The key a row of what an import adds goes by: a class and a field may share an export id. */
export function additionKey(row: Pick<ImportAddition, 'kind' | 'ref'>): string {
  return `${row.kind}:${row.ref}`
}

/** Add, unless it cannot be: then it is kept apart in Imported extras. */
export function defaultChoice(row: Pick<ImportAddition, 'can_add'>): ImportChoice {
  return row.can_add ? 'add' : 'extras'
}

/**
 * What the choices leave out and move: `Left out: 2 fields, 3 values · To
 * Imported extras: 1 class, 5 values`; empty when everything is added.
 */
export function choicesSummary(
  rows: ImportAddition[],
  choiceOf: (row: ImportAddition) => ImportChoice,
  extrasName: string,
): string {
  const part = (choice: ImportChoice) => {
    const chosen = rows.filter((row) => choiceOf(row) === choice)
    if (!chosen.length) return ''
    const classes = chosen.filter((row) => row.kind === 'class').length
    const fields = chosen.length - classes
    const values = chosen.reduce((sum, row) => sum + row.values, 0)
    return [
      classes && plural(classes, 'class', 'classes'),
      fields && plural(fields, 'field'),
      plural(values, 'value'),
    ]
      .filter(Boolean)
      .join(', ')
  }
  const skipped = part('skip')
  const moved = part('extras')
  return [skipped && `Left out: ${skipped}`, moved && `To ${extrasName}: ${moved}`]
    .filter(Boolean)
    .join(' · ')
}

/** How many fields the choices send to Imported extras. */
export function extrasFieldCount(
  rows: ImportAddition[],
  choiceOf: (row: ImportAddition) => ImportChoice,
): number {
  return rows
    .filter((row) => choiceOf(row) === 'extras')
    .reduce((sum, row) => sum + (row.kind === 'class' ? (row.fields ?? 0) : 1), 0)
}
