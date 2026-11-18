import { isApiError } from '@inator/ui-kit/api'
import type { DashboardsDefinition } from '../api/contracts'

// A page as JSON, or all of them (`{ version, pages: [{ id?, name, scope,
// cards }] }`): read from the editor, the problems the server names, the
// pages a Save of all of them deletes, the name of an exported file.

export type Problem = { at: string; message: string }

/** The text as JSON, or where it stops being JSON ("Line 4: …"); `problem: ''` while empty. */
export function parseJson(text: string): { value: unknown } | { problem: string } {
  if (!text.trim()) return { problem: '' }
  try {
    return { value: JSON.parse(text) }
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error)
    const at = /position (\d+)/.exec(message)
    const line = at ? text.slice(0, Number(at[1])).split('\n').length : null
    // "… in JSON at position 37 (line 3 column 5)": the line says where.
    const plain = message.replace(/ in JSON at position \d+.*$|\s*\(line \d+ column \d+\)$/, '')
    return { problem: line ? `Line ${line}: ${plain}` : plain }
  }
}

type Json = Record<string, unknown>
const record = (value: unknown): Json | null =>
  value && typeof value === 'object' && !Array.isArray(value) ? (value as Json) : null

/** A file of all pages (`pages`), rather than one page's (`cards`). */
export function isAllPages(value: unknown): boolean {
  return Array.isArray(record(value)?.pages)
}

const named = (head: string, name: unknown) =>
  typeof name === 'string' && name ? `${head} “${name}”` : head

/** "Card 3 “RAM” · tile 2 · query": where a problem is in one page's cards. */
function inCards(path: unknown[], page: Json | null): string {
  if (path[0] !== 'cards' || typeof path[1] !== 'number') return path.join(' · ')
  const cards = page?.cards
  const card = record(Array.isArray(cards) ? cards[path[1]] : null)
  const head = named(`Card ${path[1] + 1}`, card?.title)
  // A card's shape is checked by its kind, which comes first ("query ·
  // aggregate"); the card's own search, "query", stays.
  const inside = path.length > 3 && path[2] === card?.kind ? path.slice(3) : path.slice(2)
  // ["tiles", 1, "field"] → "tile 2 · field"
  const rest: string[] = []
  for (const part of inside) {
    if (typeof part === 'number' && rest.at(-1) === 'tiles')
      rest[rest.length - 1] = `tile ${part + 1}`
    else rest.push(String(part))
  }
  return [head, ...rest].join(' · ')
}

/**
 * Where a problem is, said as the editor has it: "Card 3 “RAM” · tile 2 ·
 * query" in a page, "Page 2 “Garage” · Card 3 “RAM” · query" in all of them.
 */
function where(loc: unknown[], value: unknown): string {
  const path = loc.filter((part) => part !== 'body' && part !== 'definition')
  if (path[0] === 'delete') return 'Deleted pages'
  if (path[0] !== 'pages') return inCards(path, record(value)) || 'The page'
  if (typeof path[1] !== 'number') return 'The pages'
  const pages = record(value)?.pages
  const page = record(Array.isArray(pages) ? pages[path[1]] : null)
  const head = named(`Page ${path[1] + 1}`, page?.name)
  return path.length > 2 ? `${head} · ${inCards(path.slice(2), page)}` : head
}

/** The server's 422 for `value` as problems with their places; null for any other failure. */
export function refused(error: unknown, value: unknown): Problem[] | null {
  if (!isApiError(error) || error.status !== 422) return null
  const detail = (error.body as { detail?: unknown } | null)?.detail
  if (!Array.isArray(detail)) return null
  return detail.map((item: { loc?: unknown[]; msg?: string }) => ({
    at: where(item.loc ?? [], value),
    message: item.msg ?? '',
  }))
}

/** The pages of `read` that `value` leaves out: a Save of it deletes them. */
export function leftOut(read: DashboardsDefinition, value: unknown): DashboardsDefinition['pages'] {
  const pages = record(value)?.pages
  if (!Array.isArray(pages)) return []
  const kept = new Set(pages.map((page) => record(page)?.id).filter(Boolean))
  return read.pages.filter((page) => !kept.has(page.id))
}

/** All pages for a file: without ids, which say nothing in another workspace. */
export function exported(definition: DashboardsDefinition) {
  return {
    version: definition.version,
    pages: definition.pages.map(({ id: _id, ...page }) => page),
  }
}

/** "Garage & tools" → "Garage & tools.dashboard.json"; what a file name may not hold, a dash. */
export function fileName(name: string) {
  // biome-ignore lint/suspicious/noControlCharactersInRegex: control characters are what it removes
  const safe = name.replace(/[\u0000-\u001f/\\:*?"<>|]+/g, '-').trim()
  return `${safe || 'dashboard'}.dashboard.json`
}

/** JSON as Edit JSON shows it: two spaces, a final newline. */
export function pretty(value: unknown): string {
  return `${JSON.stringify(value, null, 2)}\n`
}
