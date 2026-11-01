import type { ThingImport } from '../api/contracts'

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
