import type { Photo } from '../api/contracts'

// The Thing form's photos as one list (Misaka 2026-11-26): the Thing's saved
// photos and the files picked in the form, in the order the user put them,
// the first the cover. `order` holds the keys (a saved photo's id, a picked
// file's `fileKey`) once the user moved one; empty, the order is the
// server's: the saved photos, then the picked files as picked (where an
// upload puts them).

export type PhotoEntry =
  | { key: string; kind: 'saved'; photo: Photo }
  | { key: string; kind: 'new'; file: File }

const keys = new WeakMap<File, string>()
let lastKey = 0
/** A picked file's key in the order: the same file keeps it. */
export function fileKey(file: File): string {
  let key = keys.get(file)
  if (!key) {
    key = `new-${++lastKey}`
    keys.set(file, key)
  }
  return key
}

function defaultEntries(saved: readonly Photo[], files: readonly File[]): PhotoEntry[] {
  return [
    ...saved.map((photo) => ({ key: photo.id, kind: 'saved' as const, photo })),
    ...files.map((file) => ({ key: fileKey(file), kind: 'new' as const, file })),
  ]
}

/** The photos in the field's order: those in `order` first as it has them, the rest after as they come. */
export function photoEntries(
  saved: readonly Photo[],
  files: readonly File[],
  order: readonly string[],
): PhotoEntry[] {
  const all = defaultEntries(saved, files)
  const byKey = new Map(all.map((entry) => [entry.key, entry]))
  const placed = order.flatMap((key) => byKey.get(key) ?? [])
  const shown = new Set(placed.map((entry) => entry.key))
  return [...placed, ...all.filter((entry) => !shown.has(entry.key))]
}

/** The `order` to keep for `entries`: empty when it is the server's own. */
export function keptOrder(
  entries: readonly PhotoEntry[],
  saved: readonly Photo[],
  files: readonly File[],
): string[] {
  const keys = entries.map((entry) => entry.key)
  const plain = defaultEntries(saved, files).map((entry) => entry.key)
  return keys.length === plain.length && keys.every((key, index) => key === plain[index])
    ? []
    : keys
}

/** The entries with the one at `from` put at `to`. */
export function movedEntries(
  entries: readonly PhotoEntry[],
  from: number,
  to: number,
): PhotoEntry[] {
  const next = [...entries]
  const [moved] = next.splice(from, 1)
  if (!moved) return next
  next.splice(Math.max(0, Math.min(to, next.length)), 0, moved)
  return next
}

/** The cover: the first photo not taken off. */
export function coverKey(
  entries: readonly PhotoEntry[],
  removed: readonly string[],
): string | null {
  return entries.find((entry) => !removed.includes(entry.key))?.key ?? null
}

/** The entries with the one at `index` made the cover: first, the others keeping their order. */
export function withCover(entries: readonly PhotoEntry[], index: number): PhotoEntry[] {
  return movedEntries(entries, index, 0)
}

/** The picked files in the field's order: they go up in it. */
export function orderedFiles(files: readonly File[], order: readonly string[]): File[] {
  if (!order.length) return [...files]
  return photoEntries([], files, order).flatMap((entry) =>
    entry.kind === 'new' ? [entry.file] : [],
  )
}

/**
 * The photo ids to send as the Thing's order once the picked files are
 * uploaded (`uploaded`: a file's key → its photo id), or null when the
 * server's order is that already. Photos taken off and files that did not
 * go in are left out; a photo the server has that the form never saw (added
 * elsewhere meanwhile) keeps its place after the others.
 */
export function savedOrder(
  order: readonly string[],
  uploaded: ReadonlyMap<string, string>,
  removed: readonly string[],
  current: readonly string[],
): string[] | null {
  const have = new Set(current)
  const wanted = order
    .map((key) => uploaded.get(key) ?? key)
    .filter((id) => have.has(id) && !removed.includes(id))
  const unique = [...new Set(wanted)]
  const placed = new Set(unique)
  const next = [...unique, ...current.filter((id) => !placed.has(id))]
  return next.every((id, index) => id === current[index]) ? null : next
}
